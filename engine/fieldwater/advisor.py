"""Use cases: check a setup, recommend today's irrigation, compare scenarios."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np

from . import ensemble
from .balance import curve_number, step
from .domain import (DEFAULT_EFFICIENCY, SUPPORTED_SYSTEMS, DayWeather, FieldConfig, NeedsInput, Options,
                     Refused, SoilProfile)
from .evapotranspiration import CROPS, crop_coefficient
from .planner import allowed_net_depths, plan
from .soils import soil_class

log = logging.getLogger(__name__)


@dataclass
class Prepared:
    config: FieldConfig
    today: date
    taw: float
    raw: float
    depletion: float
    efficiency: float
    rate: float | None
    cn: float
    past: list[dict]
    dates: list[date]
    rain: np.ndarray
    pop: np.ndarray
    etc: np.ndarray
    blocked: list[bool]
    depths: np.ndarray
    assumptions: list[str]


def check_scope(config: FieldConfig) -> None:
    if config.irrigation.system not in SUPPORTED_SYSTEMS:
        raise Refused(f"Irrigation system '{config.irrigation.system}' is not supported.")
    if config.soil.shallowWaterTable:
        raise Refused("Fields with a shallow water table in season are not supported.")


def is_blocked(day: date, weekdays: list[int]) -> bool:
    return (day.weekday() + 1) % 7 in weekdays  # 0 = Sunday


def prepare(config: FieldConfig, events: list, soil: SoilProfile, history: list[DayWeather],
            forecast: list[DayWeather], today: date, options: Options) -> Prepared:
    check_scope(config)
    irr, notes = config.irrigation, []
    efficiency = (irr.efficiencyPct or DEFAULT_EFFICIENCY[irr.system]) / 100
    if irr.efficiencyPct is None:
        notes.append(f"Efficiency not given; used {efficiency:.0%} for {irr.system}.")
    if irr.applicationRate is None:
        notes.append("No application rate given, so run time is not calculated.")
    crop = CROPS[config.crop]
    if config.soil.soilClass:
        # The grower's soil test class beats the mapped soil, which describes the field only roughly.
        sc = soil_class(config.soil.soilClass)
        soil = SoilProfile(awc_mm_per_mm=sc.awc_mm_per_mm, root_depth_mm=sc.max_root_mm,
                           field_capacity_pct=sc.fc_pct, hydrologic_group=sc.hydrologic_group)
        notes.append(f"Soil water from texture class {sc.label} ({sc.code_fi}): "
                     f"{sc.awc_mm_per_mm * 1000:.0f} mm per metre.")
    awc = config.soil.availableWater.value if config.soil.availableWater else soil.awc_mm_per_mm
    if config.soil.rootDepth:
        depth = config.soil.rootDepth.mm
    else:
        depth = min(crop.root_depth_mm, soil.root_depth_mm)
        notes.append(f"Root zone {depth / 10:.0f} cm, the smaller of the crop's rooting depth and the soil's limit.")
    taw = awc * depth
    raw = crop.p * taw
    cn = curve_number(soil.hydrologic_group)
    rate = irr.applicationRate.mm_h if irr.applicationRate else None

    if today < config.plantingDate:
        raise NeedsInput([{"field": "plantingDate", "message": "The planting date is in the future."}])
    anchors = sorted((e for e in events if e.kind in ("wetted", "soil_moisture") and e.date < today),
                     key=lambda e: e.date)
    if not anchors:
        raise NeedsInput([{"field": "events", "message":
                           "Add a soil-moisture reading or a day the root zone was thoroughly wet."}])
    anchor = anchors[-1]
    if anchor.kind == "wetted":
        dep = 0.0
    elif soil.field_capacity_pct is None:
        raise NeedsInput([{"field": "soil", "message":
                           "Field capacity is unknown, so a soil-moisture reading cannot be used."}])
    else:
        dep = float(np.clip((soil.field_capacity_pct - anchor.vwcPct) / 100 * depth, 0, taw))

    def net_irrigation(day: date) -> float:
        total = 0.0
        for e in events:
            if e.kind != "irrigation" or e.date != day:
                continue
            if e.depth is not None:
                total += e.depth.mm
            elif e.durationHours and rate:
                total += e.durationHours * rate
            else:
                raise NeedsInput([{"field": "applicationRate", "message":
                                   f"The irrigation on {day} needs a depth, or a run time and system rate."}])
        return total * efficiency

    gauge: dict[date, float] = {}
    for e in events:
        if e.kind == "rain":
            gauge[e.date] = gauge.get(e.date, 0.0) + e.depth.mm
    season = (config.expectedEndDate - config.plantingDate).days if config.expectedEndDate else None

    def crop_demand(w: DayWeather) -> float:
        kc = crop_coefficient(crop, (w.date - config.plantingDate).days, season, mulch=irr.mulch == "plastic")
        return kc * w.et0_mm

    by_day = {w.date: w for w in history}
    past, day = [], anchor.date + timedelta(days=1)
    while day < today:
        if day not in by_day:
            raise NeedsInput([{"field": "weather", "message": f"Weather is missing for {day}."}])
        w, net = by_day[day], net_irrigation(day)
        rain = gauge.get(day, w.rain_mm)
        r = step(dep, taw, raw, rain, net, crop_demand(w), cn)
        dep = float(r["depletion"])
        past.append({"date": day, "kind": "modeled", "depletionMm": dep, "rainMm": rain,
                     "irrigationMm": net, "etcMm": float(r["etc"]), "ks": float(r["ks"])})
        day += timedelta(days=1)

    # Irrigation already applied today lowers today's starting depletion, so it is not advised twice.
    already = net_irrigation(today)
    if already:
        dep = max(0.0, dep - already)
        notes.append(f"Counted {already:.1f} mm (net) of irrigation already applied today.")

    ahead = sorted((w for w in forecast if w.date >= today), key=lambda w: w.date)[: options.horizonDays]
    if len(ahead) < 3:
        raise NeedsInput([{"field": "forecast", "message": "At least 3 forecast days are needed."}])
    depths = allowed_net_depths(taw, rate, efficiency, irr.maxHoursPerDay, irr.minEventMinutes)
    log.debug("prepared taw=%.1f raw=%.1f depletion=%.1f anchor=%s", taw, raw, dep, anchor.date)
    return Prepared(config, today, taw, raw, dep, efficiency, rate, cn, past, [w.date for w in ahead],
                    np.array([w.rain_mm for w in ahead]),
                    np.array([w.pop_pct if w.pop_pct is not None else (100 if w.rain_mm else 0) for w in ahead]),
                    np.array([crop_demand(w) for w in ahead]),
                    [is_blocked(w.date, irr.blockedWeekdays) for w in ahead], depths, notes)


def _hours(p: Prepared, net: float, efficiency: float | None = None) -> float | None:
    return None if not p.rate else net / (efficiency or p.efficiency) / p.rate


def recommend(p: Prepared, options: Options) -> dict:
    net = plan(p.depletion, p.taw, p.raw, p.rain, p.etc, p.blocked, p.depths, p.cn)
    draws = ensemble.draw(options.members, len(p.dates), options.seed)
    rain = ensemble.rain_members(draws, p.rain, p.pop)
    sim = ensemble.run(draws, start=p.depletion, taw=p.taw, raw=p.raw, rain=rain, etc=p.etc,
                       irrigation_net=net, cn=p.cn)
    q10, q50, q90 = np.percentile(sim["depletion"], [10, 50, 90], axis=0)
    later = [d for d, v in zip(p.dates, net) if v > 0]
    action = "irrigate" if net[0] > 0 else ("monitor" if p.depletion > 0.8 * p.raw else "skip")
    days = [{**d, "date": d["date"].isoformat()} for d in p.past[-7:]]
    for i, d in enumerate(p.dates):
        days.append({"date": d.isoformat(), "kind": "forecast", "depletionMm": float(q50[i]),
                     "p10": float(q10[i]), "p90": float(q90[i]), "rainMm": float(p.rain[i]),
                     "irrigationMm": float(net[i]), "etcMm": float(p.etc[i])})
    return {
        "status": "ok",
        "decision": {"action": action, "netMm": float(net[0]), "grossMm": float(net[0] / p.efficiency),
                     "durationHours": _hours(p, float(net[0])),
                     "nextIrrigationDate": later[0].isoformat() if later else None},
        "rootZone": {"date": p.today.isoformat(), "depletionMm": p.depletion, "tawMm": p.taw, "rawMm": p.raw,
                     "percentAvailable": 100 * (1 - p.depletion / p.taw)},
        "plan": [{"date": d.isoformat(), "blocked": b, "netMm": float(v), "grossMm": float(v / p.efficiency),
                  "durationHours": _hours(p, float(v))} for d, b, v in zip(p.dates, p.blocked, net)],
        "days": days,
        "uncertainty": {"members": options.members, "calibrated": False,
                        "label": "Scenario-based range, not a calibrated probability",
                        "stressByDay": [{"date": d.isoformat(), "share": float(s)}
                                        for d, s in zip(p.dates, sim["stressed"].mean(axis=0))],
                        "drivers": ensemble.drivers(draws, rain, sim["depletion"][:, -1])},
        "assumptions": p.assumptions,
    }


def compare(p: Prepared, scenarios: list[dict], options: Options) -> list[dict]:
    """Run each scenario on the same draws as the baseline."""
    n = len(p.dates)
    draws = ensemble.draw(options.members, n, options.seed)
    base_net = plan(p.depletion, p.taw, p.raw, p.rain, p.etc, p.blocked, p.depths, p.cn)
    base_rain = ensemble.rain_members(draws, p.rain, p.pop)
    results = []
    for s in [{"kind": "baseline", "label": "Today's plan"}, *scenarios]:
        net, rain, eff, kind = base_net.copy(), base_rain.copy(), p.efficiency, s["kind"]
        if kind == "baseline":
            pass
        elif kind == "delay":
            k = int(s.get("days", 0))
            if not 1 <= k <= 6:
                raise ValueError("delay needs days from 1 to 6")
            net = np.concatenate([np.zeros(k), base_net])[:n]
        elif kind == "scale_irrigation":
            factor = float(s.get("factor", -1))
            if not 0 <= factor <= 2:
                raise ValueError("scale_irrigation needs a factor from 0 to 2")
            net = base_net * factor
        elif kind == "rain_event":
            offset = int(s.get("dayOffset", -1))
            if not 0 <= offset < n:
                raise ValueError(f"rain_event needs dayOffset from 0 to {n - 1}")
            depth = s["depth"]
            rain[:, offset] += depth["value"] * (25.4 if depth["unit"] == "in" else 1)
        elif kind == "no_forecast_rain":
            rain[:] = 0
        elif kind == "change_system":
            if s.get("system") not in SUPPORTED_SYSTEMS:
                raise ValueError("change_system needs a supported system")
            eff = (s.get("efficiencyPct") or DEFAULT_EFFICIENCY[s["system"]]) / 100
        else:
            raise ValueError(f"Unknown scenario kind: {kind}")
        sim = ensemble.run(draws, start=p.depletion, taw=p.taw, raw=p.raw, rain=rain, etc=p.etc,
                           irrigation_net=net, cn=p.cn)
        results.append({"kind": kind, "label": s.get("label", kind),
                        "waterAppliedMm": float(net.sum() / eff),
                        "stressDaysMean": float(sim["stressed"].sum(axis=1).mean()),
                        "stressDaysMedian": float(np.median(sim["stressed"].sum(axis=1))),
                        "lowestKsMedian": float(np.median(sim["ks"].min(axis=1))),
                        "drainageMmMedian": float(np.median(sim["drainage"].sum(axis=1))),
                        "depletionMedian": [float(v) for v in np.median(sim["depletion"], axis=0)]})
    for r in results:
        r["waterSavedMm"] = results[0]["waterAppliedMm"] - r["waterAppliedMm"]
    return results
