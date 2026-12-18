"""Explorer routes for Finland. Each section names its sources and says when data is synthetic."""
from __future__ import annotations

import logging
import math
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Optional

from fastapi import APIRouter, HTTPException, Query

import datasource
from fieldwater.domain import DayWeather
from fieldwater.evapotranspiration import CROPS
from fieldwater.season import effective_temperature_sum, frost_nights, thermal_growing_season_start
from fieldwater.soils import SOIL_CLASSES

router = APIRouter()
log = logging.getLogger("explorer")
NOT_CONNECTED = {"code": "not_connected", "message": "No live adapter yet: synthetic sample data."}
today: Callable[[], date] = date.today  # replaced in tests


def statement(id_: str, text: str, kind: str, basis: str) -> dict:
    return {"id": id_, "text": text, "kind": kind, "basis": basis}


def section(lat: float, lon: float, build: Callable[[], dict]) -> dict:
    src = datasource.current()
    now = datetime.now(timezone.utc).isoformat()
    if not src.covered(lat, lon):
        return {"status": "out_of_coverage", "data": None, "warnings": [], "provenance": [], "generatedAt": now}
    out = build()
    return {"status": "ok", "data": out["data"], "warnings": out["warnings"], "provenance": out["provenance"],
            "generatedAt": now}


def sample_only(dataset: str) -> dict:
    warn = [datasource.SAMPLE_WARNING] + ([NOT_CONNECTED] if datasource.current().mode == "live" else [])
    return {"warnings": warn, "provenance": [datasource.sample_provenance(dataset)]}


Lat, Lon = Query(ge=-90, le=90), Query(ge=-180, le=180)


@router.get("/api/explorer/location")
def location(lat: float = Lat, lon: float = Lon):
    return {"lat": lat, "lon": lon, "covered": datasource.current().covered(lat, lon), "municipality": None,
            "place": None, "timeZone": "Europe/Helsinki"}


def soil_data(lat: float, lon: float) -> dict:
    s = datasource.current().soil(lat, lon)
    sc = SOIL_CLASSES.get(s["soilClass"]) if s["soilClass"] else None
    if sc is None:
        data = {"soilClass": None, "rootZone": None, "classes": datasource.soil_class_names(), "statements": [
            statement("soil-0", "No soil class is known here. The farm's soil test report names it.", "missing", s["basis"])]}
    else:
        depth_cm = round(sc.max_root_mm / 10)
        awc = sc.awc_mm_per_mm * sc.max_root_mm
        data = {"soilClass": {"id": sc.id, "label": sc.label, "nameFi": sc.name_fi, "code": sc.code_fi,
                              "fieldCapacityPctVol": sc.fc_pct, "wiltingPointPctVol": sc.wp_pct,
                              "awcMmPerM": round(sc.awc_mm_per_mm * 1000), "hydrologicGroup": sc.hydrologic_group},
                "rootZone": {"depthCm": depth_cm, "limitedBy": "typical rooting limit for this soil",
                             "availableWaterMm": {"low": round(awc * 0.8), "rep": round(awc), "high": round(awc * 1.2)}},
                "classes": datasource.soil_class_names(),
                "statements": [statement("soil-1", f"{sc.label} ({sc.name_fi}) holds about {sc.awc_mm_per_mm * 1000:.0f} mm "
                                         f"of plant-available water per metre of soil.", "mapped", s["basis"])]}
    return {"data": data, "warnings": s["warnings"], "provenance": s["provenance"]}


@router.get("/api/explorer/soil")
def soil(lat: float = Lat, lon: float = Lon):
    return section(lat, lon, lambda: soil_data(lat, lon))


def _as_weather(rows: list[dict]) -> list[DayWeather]:
    return [DayWeather(date=r["date"], et0_mm=r.get("et0") or 0, rain_mm=r.get("rain") or 0,
                       tmin_c=r.get("tmin"), tmax_c=r.get("tmax")) for r in rows]


@router.get("/api/explorer/weather")
def weather(lat: float = Lat, lon: float = Lon, start: Optional[date] = None, end: Optional[date] = None):
    end = end or today() - timedelta(days=1)
    start = start or end - timedelta(days=29)
    if start > end or (end - start).days > 365:
        raise HTTPException(400, {"error": "period", "message": "Choose a period of 1 to 366 days."})

    def build():
        w = datasource.current().daily(lat, lon, start, end)
        rows = w["days"]

        def series(id_, label, unit, kind, key):
            return {"id": id_, "label": label, "unit": unit, "kind": kind,
                    "points": [{"t": r["date"].isoformat(), "v": r[key]} for r in rows if r.get(key) is not None]}
        rain = sum(r["rain"] or 0 for r in rows)
        et = sum(r["et0"] or 0 for r in rows)
        # Effective temperature sum counts from 1 January of the end year, the way FMI reports it.
        jan1 = date(end.year, 1, 1)
        season_rows = rows if start <= jan1 else datasource.current().daily(lat, lon, jan1, end)["days"]
        ets = effective_temperature_sum(_as_weather([r for r in season_rows if r["date"] >= jan1]))
        begin = thermal_growing_season_start(_as_weather([r for r in season_rows if r["date"] >= jan1]))
        data = {
            "stations": [w["station"]], "primaryStation": w["station"],
            "period": {"start": start.isoformat(), "end": end.isoformat()},
            "daily": [series("rain", "Precipitation", "mm", "observed", "rain"),
                      series("tmax", "High", "degC", "observed", "tmax"), series("tmin", "Low", "degC", "observed", "tmin"),
                      series("snow", "Snow depth", "cm", "observed", "snow"),
                      series("et0", "Reference ET (FAO-56)", "mm", "derived", "et0")],
            "totals": {"rainMm": round(rain, 1), "etoFao56Mm": round(et, 1),
                       "daysWithData": sum(1 for r in rows if r.get("tmax") is not None), "daysInPeriod": len(rows)},
            "season": {"effectiveTemperatureSumDegC": round(ets), "baseC": 5,
                       "thermalGrowingSeasonStart": begin.isoformat() if begin else None},
            "statements": [
                statement("wx-1", f"Precipitation minus reference ET over the period: {rain - et:+.1f} mm.", "derived",
                          "Station precipitation and FAO-56 reference ET"),
                statement("wx-2", f"Effective temperature sum since 1 January: {ets:.0f} degree days above 5 C.",
                          "derived", "Daily mean temperature")]}
        return {"data": data, "warnings": w["warnings"], "provenance": w["provenance"]}
    return section(lat, lon, build)


@router.get("/api/explorer/forecast")
def forecast(lat: float = Lat, lon: float = Lon, crop: Optional[str] = None):
    def build():
        f = datasource.current().forecast(lat, lon, today())
        rows = f["days"]
        damage = CROPS[crop].frost_damage_c if crop in CROPS else -1.0
        frost = frost_nights(_as_weather(rows), damage)
        data = {"issuedAt": datetime.now(timezone.utc).isoformat(), "alerts": [], "frost": frost, "days": [
            {"date": r["date"].isoformat(), "tMaxC": round(r["tmax"], 1), "tMinC": round(r["tmin"], 1),
             "popPct": r.get("pop"), "qpfMm": r["rain"], "fretMm": r.get("et0")} for r in rows],
            "statements": [statement("fc-1", f"Expected precipitation over {len(rows)} days: "
                                     f"{sum(r['rain'] for r in rows):.1f} mm.", "forecast", "Point forecast")]}
        if frost:
            worst = min(frost, key=lambda x: x["tMinC"])
            data["statements"].append(statement("fc-2", f"Frost risk on {len(frost)} night(s); coldest "
                                                f"{worst['tMinC']} C on {worst['date']}.", "forecast", "Forecast minimum temperature"))
        return {"data": data, "warnings": f["warnings"], "provenance": f["provenance"]}
    return section(lat, lon, build)


@router.get("/api/explorer/groundwater")
def groundwater(lat: float = Lat, lon: float = Lon, radiusKm: float = Query(15, ge=1, le=50)):
    def build():
        end = today() - timedelta(days=1)
        points = []
        for i in range(0, 730, 10):
            d = end - timedelta(days=729 - i)
            # Finnish groundwater peaks after snowmelt (May) and in late autumn.
            doy = d.timetuple().tm_yday
            points.append({"t": d.isoformat(), "v": round(2.5 - 0.5 * math.cos(2 * math.pi * (doy - 130) / 365)
                                                          - 0.2 * math.cos(4 * math.pi * (doy - 130) / 365), 2)})
        well = {"site": {"network": "SAMPLE", "id": "P1", "name": "Sample groundwater tube", "lat": lat + 0.02,
                         "lon": lon + 0.02, "distanceKm": 2.5},
                "wellDepthM": 8, "aquifer": "Sample esker aquifer",
                "latest": {"date": points[-1]["t"], "depthToWaterM": points[-1]["v"], "approval": "provisional"},
                "change30dM": round(points[-1]["v"] - points[-4]["v"], 2),
                "trend": {"slopeMPerYear": 0.0, "years": 2, "n": len(points), "method": "Not calculated for sample data"},
                "series": {"id": "dtw", "label": "Depth to water", "unit": "m", "kind": "observed", "points": points}}
        data = {"searchRadiusKm": radiusKm, "wells": [well], "statements": [statement(
            "gw-1", "Groundwater levels in Finland are monitored by SYKE and the ELY Centres; a tube shows the "
            "aquifer at that point, not the water table under a field.", "interpretation", "Sample data")]}
        return {"data": data, **sample_only("Sample groundwater (SYKE monitoring planned)")}
    return section(lat, lon, build)


@router.get("/api/explorer/context")
def context(lat: float = Lat, lon: float = Lon):
    def build():
        data = {"groundwaterArea": {"inside": False, "name": None, "class": None},
                "natura2000": {"inside": False, "name": None},
                "floodRisk": {"inside": False, "returnPeriodYears": None},
                "drought": {"date": today().isoformat(), "soilMoistureAnomaly": -0.4, "level": "watch"},
                "statements": [statement("ctx-1", "Not inside a classified groundwater area, Natura 2000 site or "
                                         "flood risk area (sample answer).", "mapped", "Sample data")]}
        src = datasource.current()
        national = _live_context(lat, lon, data) if src.mode == "live" else None
        eu = None
        if getattr(src, "eu", False):
            try:
                eu = src.context(lat, lon, today())
            except Exception as exc:  # keep the other layers if the European ones fail
                log.warning("EU context failed: %s", exc)
        if eu and (eu["drought"] or eu["natura2000"]):
            base = national or {"data": data, "provenance": [], "warnings": []}
            d = base["data"]
            if eu["drought"]:
                d["drought"] = {k: eu["drought"].get(k) for k in ("date", "soilMoistureAnomaly", "level", "cdi", "cdiLabel")}
                d["statements"] = d.get("statements", []) + [statement(
                    f"ctx-{len(d.get('statements', [])) + 1}", f"European Drought Observatory level: {d['drought'].get('level')}.",
                    "mapped", "EDO soil moisture anomaly")]
            if eu["natura2000"] and not (national and national["data"].get("natura2000")):
                d["natura2000"] = eu["natura2000"]
                n = d["natura2000"]
                d["statements"] = [s_ for s_ in d.get("statements", []) if "Natura" not in s_["text"]] + [statement(
                    "ctx-n2k", (f"Inside Natura 2000 site {n['name']} ({n['code']})." if n.get("inside")
                                else "Not inside a Natura 2000 site (EEA)."), "mapped", "EEA Natura 2000")]
            warn = [w for w in base["warnings"] if w.get("code") != "partly_sample"]
            missing = ["flood risk"] + ([] if national else ["groundwater area"])
            return {"data": d, "provenance": base["provenance"] + eu["provenance"],
                    "warnings": warn + eu["warnings"] + [{"code": "partly_sample", "message":
                                                          f"{', '.join(missing).capitalize()} still sample answers."}]}
        if national:
            return national
        return {"data": data, **sample_only("Sample context (SYKE and EDO layers planned)")}
    return section(lat, lon, build)


def _live_context(lat: float, lon: float, sample: dict) -> dict:
    """Groundwater area, Natura 2000, acid sulfate soil and peat from Syke/GTK layers; flood and drought stay
    sample until their connectors exist, and say so."""
    from data_sources.fi import context_fi
    live = context_fi.field_context(lat, lon)
    data = {**sample, **{k: v for k, v in live["data"].items() if v is not None}}
    said = []
    gw, nat = live["data"].get("groundwaterArea"), live["data"].get("natura2000")
    if gw is not None:
        said.append(f"Inside groundwater area {gw['name']} (class {gw['class']})." if gw["inside"]
                    else "Not inside a classified groundwater area.")
    if nat is not None:
        said.append(f"Inside Natura 2000 site {nat['name']}." if nat["inside"] else "Not inside a Natura 2000 site.")
    acid = live["data"].get("acidSulfateSoil")
    if acid and acid.get("mapped"):
        said.append(f"Acid sulfate soil is mapped here (likelihood: {acid.get('probability') or 'see map'}); "
                    "avoid deep ditching without advice.")
    data["statements"] = [statement(f"ctx-{i + 1}", t, "mapped", "Syke and GTK map layers") for i, t in enumerate(said)]
    warnings = live["warnings"] + [{"code": "partly_sample", "message": "Flood risk and drought are still sample values."}]
    return {"data": data, "warnings": warnings,
            "provenance": live["provenance"] + [datasource.sample_provenance("Sample flood risk and drought")]}


def _eu_climate(lat: float, lon: float) -> Optional[dict]:
    """ERA5-Land monthly precipitation when the European sources are switched on (FIELD_EU=1)."""
    src = datasource.current()
    if not getattr(src, "eu", False):
        return None
    try:
        c = src.climate(lat, lon, today())
    except Exception as exc:  # any provider failure falls back to the sample section below
        log.warning("ERA5-Land climate failed, using sample normals: %s", exc)
        return None
    month = today().month
    monthly = [{"month": i + 1, "normalMm": c["normal"][i], "thisYearMm": c["thisYear"][i],
                "lastYearMm": c["lastYear"][i]} for i in range(12)]
    this = sum(m["thisYearMm"] or 0 for m in monthly[: month - 1])
    norm = sum(c["normal"][: month - 1])
    data = {"kind": "modelled", "monthly": monthly, "yearToDate": {
        "thisYearMm": round(this, 1), "normalMm": round(norm, 1), "pctOfNormal": round(100 * this / norm) if norm else None},
        "statements": [statement("clim-1", "Precipitation is compared with the 1991-2020 ERA5-Land normal for this "
                                 "0.1 degree grid cell.", "estimated", "ERA5-Land reanalysis")]}
    return {"data": data, "warnings": [{"code": "reanalysis", "message":
                                        "Reanalysis, not a station record; FMI normals are better where a station is near."}],
            "provenance": [{"source": "era5land", "dataset": "ERA5-Land 1991-2020 and recent years",
                            "url": "https://cds.climate.copernicus.eu/datasets/reanalysis-era5-land-timeseries",
                            "license": "CC-BY 4.0", "attribution": "Contains modified Copernicus Climate Change "
                            "Service information", "retrievedAt": datetime.now(timezone.utc).isoformat(),
                            "cache": {"hit": False, "ageSeconds": 0}, "notes": []}]}


@router.get("/api/explorer/climate")
def climate(lat: float = Lat, lon: float = Lon):
    def build():
        eu = _eu_climate(lat, lon)
        if eu:
            return eu
        # Shape of a southern Finnish 1991-2020 normal; real values come from FMI's climate normals.
        normal = [55, 40, 37, 33, 38, 66, 77, 80, 60, 74, 68, 59]
        month = today().month
        monthly = [{"month": i + 1, "normalMm": n,
                    "thisYearMm": round(n * (0.8 + 0.05 * (i % 7)), 1) if i + 1 < month else None,
                    "lastYearMm": round(n * (1.1 - 0.04 * (i % 6)), 1)} for i, n in enumerate(normal)]
        this, norm = sum(m["thisYearMm"] or 0 for m in monthly), sum(normal[: month - 1])
        data = {"kind": "estimated", "monthly": monthly, "yearToDate": {
            "thisYearMm": round(this, 1), "normalMm": norm, "pctOfNormal": round(100 * this / norm) if norm else None},
            "statements": [statement("clim-1", "Precipitation is compared with a sample 1991-2020 normal.", "estimated",
                                     "Sample data")]}
        return {"data": data, **sample_only("Sample climate normals (FMI normals planned)")}
    return section(lat, lon, build)
