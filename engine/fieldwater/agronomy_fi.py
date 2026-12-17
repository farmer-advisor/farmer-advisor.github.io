"""Finnish agronomy knowledge base: crops, growing zones, calendars, pests, rules and real cases.

Domain model first: every JSON file in data/finland/ maps to one model below, and `load()` checks
that all cross references (sources, crops, zones) resolve before any tool can read the data.

This module holds reference knowledge only. Weather maths (effective temperature sum, frost nights)
lives in the weather modules; functions here take those numbers as inputs.

Debugging: set FIELD_DEBUG=1 to log which file and record failed validation.
"""
from __future__ import annotations

import json
import logging
import os
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError

log = logging.getLogger("fieldwater.agronomy_fi")
DATA_DIR = Path(__file__).parent / "data" / "finland"
ZONE_IDS = ("I", "II", "III", "IV", "V", "VI")
Confidence = Literal["checked", "estimate", "cited_not_checked"]


class KnowledgeError(RuntimeError):
    """The data files are missing, malformed or inconsistent."""


class Loose(BaseModel):
    # Data files carry extra descriptive keys (names, notes); keep them, but type the ones code uses.
    model_config = ConfigDict(extra="allow")


# ---------- domain models ----------

class Source(Loose):
    id: str
    publisher: str
    title: str
    url: Optional[str] = None
    status: Literal["checked", "cited_not_checked"]


class Zone(Loose):
    id: Literal["I", "II", "III", "IV", "V", "VI"]
    regions: list[str]
    lat_band: tuple[float, float]
    ets_normal_cd: tuple[int, int]
    sowing_offset_days: int = Field(ge=0, le=30)
    crops_suited: list[str]
    sources: list[str]


class Window(Loose):
    sow: tuple[str, str]
    harvest: tuple[str, str]


class Crop(Loose):
    id: str
    engine_crop: Optional[str] = None
    names: dict[str, str]
    eppo: Optional[str] = None
    kind: Literal["spring_cereal", "winter_cereal", "spring_oilseed", "root_tuber", "perennial_ley"]
    zones: list[str]
    ets_to_maturity_cd: Optional[tuple[int, int]] = None
    calendar_zone_I: Window
    min_soil_temp_sowing_c: Optional[float] = None
    soluble_n_max_kg_ha: Optional[dict[Literal["mineral_soil", "organic_soil"], int]] = None
    sources: list[str]

    @property
    def is_spring_sown(self) -> bool:
        return self.kind not in ("winter_cereal", "perennial_ley")


class PestDisease(Loose):
    id: str
    names: dict[str, str]
    type: str
    crops: list[str]
    months: list[int]
    favoured_by: list[str]
    action: str
    confidence: Confidence
    sources: list[str]


class YearWindow(Loose):
    start: str  # MM-DD
    end: str    # MM-DD, may be earlier than start (wraps over new year)


class Rule(Loose):
    id: str
    domain: Literal["nutrients", "record_keeping", "plant_protection", "subsidy", "plant_health"]
    title: str
    rule: str
    window: Optional[YearWindow] = None
    applies_to: list[str]
    params: dict
    reference: str
    confidence: Confidence
    sources: list[str]


class Case(Loose):
    id: str
    title: str
    year: int
    region: str
    crops: list[str]
    hazard: Optional[str] = None
    facts: list[str]
    lesson: str
    sources: list[str]


class KnowledgeBase(BaseModel):
    sources: dict[str, Source]
    zones: dict[str, Zone]
    crops: dict[str, Crop]
    pests: list[PestDisease]
    rules: list[Rule]
    cases: list[Case]
    thresholds: dict


# ---------- loading and validation ----------

def _read(name: str) -> dict:
    path = DATA_DIR / name
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise KnowledgeError(f"Missing knowledge file {path}") from exc
    except json.JSONDecodeError as exc:
        raise KnowledgeError(f"{name} is not valid JSON: line {exc.lineno} col {exc.colno}: {exc.msg}") from exc


def _parse(model: type[BaseModel], items: list[dict], name: str) -> list:
    out = []
    for i, item in enumerate(items):
        try:
            out.append(model.model_validate(item))
        except ValidationError as exc:
            rid = item.get("id", f"#{i}") if isinstance(item, dict) else f"#{i}"
            if os.getenv("FIELD_DEBUG") == "1":
                log.error("knowledge validation failed file=%s record=%s\n%s", name, rid, exc)
            raise KnowledgeError(f"{name} record {rid} is invalid: {exc.errors()[0]['loc']} {exc.errors()[0]['msg']}") from exc
    return out


def _check_refs(kb: KnowledgeBase) -> list[str]:
    """Every source, crop and zone id that a record names must exist. Returns problems, empty if fine."""
    problems: list[str] = []

    def src(owner: str, ids: list[str]):
        problems.extend(f"{owner}: unknown source {s}" for s in ids if s not in kb.sources)

    def crop(owner: str, ids: list[str]):
        problems.extend(f"{owner}: unknown crop {c}" for c in ids if c not in kb.crops)

    for z in kb.zones.values():
        src(f"zone {z.id}", z.sources)
        crop(f"zone {z.id}", z.crops_suited)
    for c in kb.crops.values():
        src(f"crop {c.id}", c.sources)
        problems.extend(f"crop {c.id}: unknown zone {z}" for z in c.zones if z not in kb.zones)
        for key in ("sow", "harvest"):
            for md in getattr(c.calendar_zone_I, key):
                try:
                    _md(md, 2026)
                except ValueError:
                    problems.append(f"crop {c.id}: bad {key} date {md}")
    for p in kb.pests:
        src(f"pest {p.id}", p.sources)
        crop(f"pest {p.id}", p.crops)
        problems.extend(f"pest {p.id}: bad month {m}" for m in p.months if not 1 <= m <= 12)
    for r in kb.rules:
        src(f"rule {r.id}", r.sources)
    for k in kb.cases:
        src(f"case {k.id}", k.sources)
        crop(f"case {k.id}", k.crops)
    src("thresholds", kb.thresholds.get("sources", []))
    return problems


@lru_cache(maxsize=1)
def load() -> KnowledgeBase:
    """Load, validate and cross-check all files. Cached; call load.cache_clear() after editing data."""
    try:
        sources = _parse(Source, _read("sources.json")["sources"], "sources.json")
        zones = _parse(Zone, _read("zones.json")["zones"], "zones.json")
        crops = _parse(Crop, _read("crops.json")["crops"], "crops.json")
        pests = _parse(PestDisease, _read("pests_diseases.json")["items"], "pests_diseases.json")
        rules = _parse(Rule, _read("regulations.json")["rules"], "regulations.json")
        cases = _parse(Case, _read("case_studies.json")["cases"], "case_studies.json")
        thresholds = _read("thresholds.json")
    except KeyError as exc:
        raise KnowledgeError(f"A knowledge file lacks its top-level list {exc}") from exc
    for label, items in (("source", sources), ("zone", zones), ("crop", crops), ("pest", pests), ("rule", rules), ("case", cases)):
        ids = [x.id for x in items]
        dupes = {i for i in ids if ids.count(i) > 1}
        if dupes:
            raise KnowledgeError(f"Duplicate {label} ids: {sorted(dupes)}")
    kb = KnowledgeBase(sources={s.id: s for s in sources}, zones={z.id: z for z in zones},
                       crops={c.id: c for c in crops}, pests=pests, rules=rules, cases=cases, thresholds=thresholds)
    problems = _check_refs(kb)
    if problems:
        if os.getenv("FIELD_DEBUG") == "1":
            log.error("knowledge cross-reference problems:\n%s", "\n".join(problems))
        raise KnowledgeError(f"{len(problems)} broken references, first: {problems[0]}")
    return kb


# ---------- queries ----------

def _md(md: str, year: int) -> date:
    month, day = (int(x) for x in md.split("-"))
    return date(year, month, day)


def get_crop(crop_id: str) -> Crop:
    kb = load()
    if crop_id in kb.crops:
        return kb.crops[crop_id]
    # Accept the engine's crop name and Finnish / English names too.
    want = crop_id.strip().lower()
    for c in kb.crops.values():
        if want == (c.engine_crop or "") or want in (n.lower() for n in c.names.values()):
            return c
    raise KeyError(f"Unknown crop {crop_id!r}. Known: {', '.join(sorted(kb.crops))}")


def zone_for_latitude(lat: float) -> Zone:
    """First guess only: zones follow climate, so ask the farmer near a band edge."""
    if not 59.5 <= lat <= 70.2:
        raise ValueError(f"Latitude {lat} is outside Finland")
    zones = load().zones
    for zid in ZONE_IDS:
        lo, hi = zones[zid].lat_band
        if lo <= lat < hi:
            return zones[zid]
    return zones["I"] if lat < zones["I"].lat_band[0] else zones["VI"]


def crop_calendar(crop_id: str, zone_id: str, year: int) -> dict:
    """Sowing and harvest windows for a crop in a zone. Spring crops shift later by the zone's offset."""
    crop, zone = get_crop(crop_id), load().zones[zone_id]
    shift = timedelta(days=zone.sowing_offset_days if crop.is_spring_sown else 0)
    cal = crop.calendar_zone_I
    sow = [_md(d, year) + shift for d in cal.sow]
    harvest = [_md(d, year) + shift for d in cal.harvest]
    if crop.kind == "winter_cereal":  # sown this autumn, harvested next summer
        harvest = [d.replace(year=year + 1) for d in harvest]
    return {"crop": crop.id, "zone": zone.id, "suited": zone.id in crop.zones,
            "sow": [d.isoformat() for d in sow], "harvest": [d.isoformat() for d in harvest],
            "shiftDays": shift.days, "confidence": "estimate"}


def pests_for(crop_id: str, month: int | None = None) -> list[PestDisease]:
    crop = get_crop(crop_id)
    return [p for p in load().pests if crop.id in p.crops and (month is None or month in p.months)]


def _in_window(day: date, w: YearWindow) -> bool:
    start, end = _md(w.start, day.year), _md(w.end, day.year)
    return start <= day <= end if start <= end else (day >= start or day <= end)


def rules_active_on(day: date, applies_to: str | None = None) -> list[Rule]:
    """Rules with a yearly window that includes `day` (wraps over new year)."""
    return [r for r in load().rules if r.window and _in_window(day, r.window)
            and (applies_to is None or applies_to in r.applies_to)]


def rule(rule_id: str) -> Rule:
    for r in load().rules:
        if r.id == rule_id:
            return r
    raise KeyError(f"Unknown rule {rule_id!r}")


FertiliserKind = Literal["manure", "organic_fertiliser", "mineral_fertiliser"]


def check_fertiliser_plan(*, kind: FertiliserKind, day: date, crop_id: str, soluble_n_kg_ha: float,
                          soil: Literal["mineral_soil", "organic_soil"] = "mineral_soil",
                          manure_total_n_kg_ha: float = 0.0, ground: list[str] | None = None,
                          distance_to_water_m: float | None = None) -> dict:
    """Check one planned application against the Nitrates Decree. Returns problems and notes, never raises for a breach."""
    if soluble_n_kg_ha < 0 or manure_total_n_kg_ha < 0:
        raise ValueError("Nitrogen amounts cannot be negative")
    crop = get_crop(crop_id)
    problems: list[dict] = []
    notes: list[str] = []

    def add(rid: str, msg: str):
        problems.append({"rule": rid, "message": msg, "reference": rule(rid).reference})

    organic = kind in ("manure", "organic_fertiliser")
    winter = rule("nd_no_spreading_winter")
    if organic and _in_window(day, winter.window):
        add(winter.id, "Manure and organic fertilisers may not be spread from 1 November to 31 March.")
    blocked = set(ground or []) & set(rule("nd_no_frozen_ground").params["blocking_conditions"])
    if blocked:
        add("nd_no_frozen_ground", f"No fertiliser on {', '.join(sorted(blocked)).replace('_', ' ')} ground.")
    if distance_to_water_m is not None and distance_to_water_m < rule("nd_water_buffer").params["no_fertiliser_m"]:
        add("nd_water_buffer", "No fertilising within 5 m of a water body.")
    cap = rule("nd_manure_n_cap").params
    if kind == "manure" and manure_total_n_kg_ha > cap["manure_total_n_max_kg_ha"]:
        add("nd_manure_n_cap", f"Manure total N {manure_total_n_kg_ha:.0f} kg/ha is above the 170 kg/ha yearly cap.")
    if crop.soluble_n_max_kg_ha and soluble_n_kg_ha > crop.soluble_n_max_kg_ha[soil]:
        add("nd_manure_n_cap", f"Soluble N {soluble_n_kg_ha:.0f} kg/ha is above the {crop.soluble_n_max_kg_ha[soil]} kg/ha "
                               f"maximum for {crop.names['en']} on {soil.replace('_', ' ')}.")
    elif not crop.soluble_n_max_kg_ha:
        notes.append(f"No soluble N cap for {crop.names['en']} is stored yet; check Decree 1250/2014 s11(2).")
    if soluble_n_kg_ha > cap["split_above_soluble_n_kg_ha"]:
        notes.append("Above 150 kg/ha soluble N a year: split into at least two applications at least two weeks apart.")
    autumn = rule("nd_autumn_n_cap")
    if organic and _in_window(day, autumn.window) and soluble_n_kg_ha > autumn.params["autumn_soluble_n_max_kg_ha"]:
        add(autumn.id, "From September, soluble N from manure and organic fertilisers is limited to 35 kg/ha.")
    if organic:
        notes.append("Incorporate within 24 hours (12 hours on slopes of 15% or more), unless trailing-hose on a growing crop.")
    notes.append("Record date, parcel, product, amount and soluble and total N for the yearly fertilisation records.")
    return {"allowed": not problems, "problems": problems, "notes": notes, "crop": crop.id, "date": day.isoformat()}


def ets_progress(crop_id: str, ets_so_far_cd: float, zone_id: str | None = None) -> dict:
    """How far a crop is toward maturity, given an effective temperature sum computed elsewhere."""
    crop = get_crop(crop_id)
    if ets_so_far_cd < 0:
        raise ValueError("Effective temperature sum cannot be negative")
    if not crop.ets_to_maturity_cd:
        return {"crop": crop.id, "known": False, "message": f"No maturity temperature sum is stored for {crop.names['en']}."}
    lo, hi = crop.ets_to_maturity_cd
    out = {"crop": crop.id, "known": True, "needCd": [lo, hi], "fraction": round(min(ets_so_far_cd / lo, 1.5), 3),
           "confidence": "estimate"}
    if zone_id:
        z_lo, _ = load().zones[zone_id].ets_normal_cd
        out["zoneNormalCd"] = list(load().zones[zone_id].ets_normal_cd)
        out["tightSeason"] = z_lo < hi
    return out


def cases_for(crop_id: str | None = None, hazard: str | None = None) -> list[Case]:
    cid = get_crop(crop_id).id if crop_id else None
    return [c for c in load().cases if (cid is None or cid in c.crops or not c.crops)
            and (hazard is None or c.hazard == hazard)]


def cite(source_ids: list[str]) -> list[dict]:
    kb = load()
    return [{"id": s, "title": kb.sources[s].title, "url": kb.sources[s].url, "status": kb.sources[s].status}
            for s in dict.fromkeys(source_ids) if s in kb.sources]


if __name__ == "__main__":  # quick manual check: python -m fieldwater.agronomy_fi
    try:
        kb = load()
        print(f"OK: {len(kb.crops)} crops, {len(kb.zones)} zones, {len(kb.pests)} pests, "
              f"{len(kb.rules)} rules, {len(kb.cases)} cases, {len(kb.sources)} sources")
    except KnowledgeError as exc:
        print(f"Knowledge base error: {exc}")
        raise SystemExit(1)
