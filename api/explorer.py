"""Explorer routes for Finland. Each section names its sources and says when data is synthetic."""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Optional

from fastapi import APIRouter, HTTPException, Query

import datasource
from data_sources.fi.http import ProviderError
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
    try:
        out = build()
    except ProviderError as exc:  # every source in the chain failed: say so instead of a 500
        log.warning("explorer section failed at %.3f,%.3f: %s", lat, lon, exc)
        return {"status": "error", "data": None, "warnings": [{"code": "unavailable", "message": str(exc)}],
                "provenance": [], "generatedAt": now}
    res = {"status": out.get("status", "ok"), "data": out["data"], "warnings": out["warnings"],
           "provenance": out["provenance"], "generatedAt": now}
    if out.get("quality"):
        res["quality"] = out["quality"]
    return res


def from_answer(ans, data: dict) -> dict:
    """A hub answer as a section body: data plus its warnings, provenance and quality."""
    return {"data": data, "warnings": ans.warnings, "provenance": ans.provenance, "quality": datasource.summary(ans),
            "status": "ok" if ans.status != "unavailable" else "unavailable"}


def basis(ans, real: str) -> str:
    return "Sample data" if "sample" in ans.flags else real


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
    return {"data": data, "warnings": s["warnings"], "provenance": s["provenance"], "quality": s.get("quality")}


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

        main_src = (w.get("quality") or {}).get("provider")

        def point(r, key):
            p = {"t": r["date"].isoformat(), "v": r[key]}
            src = r.get("filled", {}).get(key) or r.get("src")
            if src and src != main_src:
                p["src"] = src  # provenance per value: only marked where it differs from the main source
            return p

        def series(id_, label, unit, kind, key):
            return {"id": id_, "label": label, "unit": unit, "kind": kind,
                    "points": [point(r, key) for r in rows if r.get(key) is not None]}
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
        return {"data": data, "warnings": w["warnings"], "provenance": w["provenance"], "quality": w.get("quality")}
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
        return {"data": data, "warnings": f["warnings"], "provenance": f["provenance"], "quality": f.get("quality")}
    return section(lat, lon, build)


@router.get("/api/explorer/groundwater")
def groundwater(lat: float = Lat, lon: float = Lon, radiusKm: float = Query(15, ge=1, le=50)):
    def build():
        ans = datasource.current().answer("groundwater.level", lat, lon, today=today(), radiusKm=radiusKm)
        if not ans.ok:
            return {**from_answer(ans, None), "status": "unavailable"}
        data = {"searchRadiusKm": radiusKm, "wells": ans.data.get("wells", []), "statements": [statement(
            "gw-1", "Groundwater levels in Finland are monitored by SYKE and the ELY Centres; a tube shows the "
            "aquifer at that point, not the water table under a field.", "interpretation",
            basis(ans, "Groundwater monitoring network"))]}
        return from_answer(ans, data)
    return section(lat, lon, build)


@router.get("/api/explorer/context")
def context(lat: float = Lat, lon: float = Lon):
    """Mapped rules and risks at the point. Each layer names its own source (meta.layerSources in /api/data)."""
    def build():
        src = datasource.current()
        found = src.hub.get_many({
            "areas": src.hub_query("context.areas", lat, lon, today=today()),
            "drought": src.hub_query("drought.index", lat, lon, today=today())})
        areas, drought = found["areas"], found["drought"]
        if not areas.ok and not drought.ok:
            return {**from_answer(areas, None), "status": "unavailable"}
        a = areas.data or {}
        layer_src = areas.meta.get("layerSources", {})
        data = {"groundwaterArea": a.get("groundwaterArea"), "natura2000": a.get("natura2000"),
                "floodRisk": a.get("floodRisk"), "drought": drought.data if drought.ok else None, "statements": []}
        for extra in ("acidSulfateSoil", "peatArea"):
            if a.get(extra) is not None:
                data[extra] = a[extra]
        said = []

        def basis_of(key: str, real: str) -> str:
            return "Sample data" if layer_src.get(key) == "sample" else real
        gw, nat = a.get("groundwaterArea"), a.get("natura2000")
        if gw is not None:
            said.append(("Inside groundwater area {} (class {}).".format(gw.get("name"), gw.get("class")) if gw.get("inside")
                         else "Not inside a classified groundwater area.", basis_of("groundwaterArea", "Syke groundwater areas")))
        if nat is not None:
            said.append(("Inside Natura 2000 site {}.".format(nat.get("name")) if nat.get("inside")
                         else "Not inside a Natura 2000 site.", basis_of("natura2000", "Natura 2000 site layer")))
        fl = a.get("floodRisk")
        if fl is not None:
            said.append(("Inside a flood risk area." if fl.get("inside") else "Not inside a flood risk area.",
                         basis_of("floodRisk", "Flood risk areas")))
        acid = a.get("acidSulfateSoil")
        if acid and acid.get("mapped"):
            said.append((f"Acid sulfate soil is mapped here (likelihood: {acid.get('probability') or 'see map'}); "
                         "avoid deep ditching without advice.", "GTK acid sulfate soil map"))
        if drought.ok and not ("sample" in drought.flags) and drought.data.get("level"):
            said.append((f"European Drought Observatory level: {drought.data['level']}.", "EDO soil moisture anomaly"))
        for i, (text, b) in enumerate(said):
            if b == "Sample data":
                text = text[:-1] + " (sample answer)."
            data["statements"].append(statement(f"ctx-{i + 1}", text, "mapped", b))
        out = from_answer(areas if areas.ok else drought, data)
        if areas.ok and drought.ok:
            out["provenance"] = areas.provenance + drought.provenance
            out["warnings"] = areas.warnings + [w for w in drought.warnings if w not in areas.warnings]
            out["quality"] = {"areas": datasource.summary(areas), "drought": datasource.summary(drought),
                              "layerSources": layer_src}
        return out
    return section(lat, lon, build)


@router.get("/api/explorer/climate")
def climate(lat: float = Lat, lon: float = Lon):
    def build():
        ans = datasource.current().climate(lat, lon, today())
        if not ans.ok:
            return {**from_answer(ans, None), "status": "unavailable"}
        c = ans.data
        month = today().month
        monthly = [{"month": i + 1, "normalMm": c["normal"][i], "thisYearMm": c["thisYear"][i],
                    "lastYearMm": c["lastYear"][i]} for i in range(12)]
        this = sum(m["thisYearMm"] or 0 for m in monthly[: month - 1])
        norm = sum(c["normal"][: month - 1])
        sample = "sample" in ans.flags
        text = ("Precipitation is compared with a sample 1991-2020 normal." if sample else
                f"Precipitation is compared with the 1991-2020 normal from {ans.provider}.")
        data = {"kind": "estimated" if sample else "modelled", "monthly": monthly, "yearToDate": {
            "thisYearMm": round(this, 1), "normalMm": round(norm, 1), "pctOfNormal": round(100 * this / norm) if norm else None},
            "statements": [statement("clim-1", text, "estimated", basis(ans, "Climate reanalysis"))]}
        return from_answer(ans, data)
    return section(lat, lon, build)
