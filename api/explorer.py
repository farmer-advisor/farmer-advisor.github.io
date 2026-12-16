"""Explorer routes. Synthetic data until real adapters replace sample_data.py."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

import sample_data as sample

router = APIRouter()


def section(lat: float, lon: float, data: dict, dataset: str) -> dict:
    inside = sample.covered(lat, lon)
    return {"status": "ok" if inside else "out_of_coverage", "data": data if inside else None,
            "warnings": [{"code": "sample", "message": "Synthetic sample data, not measurements."}],
            "provenance": [sample.provenance(dataset)], "generatedAt": datetime.now(timezone.utc).isoformat()}


Lat, Lon = Query(ge=-90, le=90), Query(ge=-180, le=180)


@router.get("/api/explorer/location")
def location(lat: float = Lat, lon: float = Lon):
    return {"lat": lat, "lon": lon, "covered": sample.covered(lat, lon), "county": None, "place": None,
            "timeZone": "America/New_York"}


@router.get("/api/explorer/soil")
def soil(lat: float = Lat, lon: float = Lon):
    return section(lat, lon, sample.soil(lat, lon), "Sample soil")


@router.get("/api/explorer/weather")
def weather(lat: float = Lat, lon: float = Lon, start: Optional[date] = None, end: Optional[date] = None):
    end = end or date.today() - timedelta(days=1)
    start = start or end - timedelta(days=29)
    if start > end or (end - start).days > 365:
        raise HTTPException(400, {"error": "period", "message": "Choose a period of 1 to 366 days."})
    rows = sample.days(start, end, lat, lon)

    def series(id_, label, unit, kind, key):
        return {"id": id_, "label": label, "unit": unit, "kind": kind,
                "points": [{"t": r["date"].isoformat(), "v": round(r[key], 2)} for r in rows]}
    rain, et = sum(r["rain"] for r in rows), sum(r["et0"] for r in rows)
    near = sample.nearest_stations(lat, lon)
    return section(lat, lon, {
        "stations": near, "primaryStation": near[0], "period": {"start": start.isoformat(), "end": end.isoformat()},
        "daily": [series("rain", "Rain gauge", "mm", "observed", "rain"),
                  series("radar", "Radar estimate", "mm", "estimated", "radar"),
                  series("tmax", "High", "degC", "observed", "tmax"), series("tmin", "Low", "degC", "observed", "tmin"),
                  series("et0", "Reference ET (FAO-56)", "mm", "derived", "et0")],
        "totals": {"rainMm": round(rain, 1), "radarRainMm": round(sum(r["radar"] for r in rows), 1),
                   "etoFao56Mm": round(et, 1), "daysWithData": len(rows), "daysInPeriod": len(rows)},
        "statements": [sample.statement("wx-1", f"Rain minus reference ET over the period: {rain - et:+.1f} mm.", "derived")],
    }, "Sample weather")


@router.get("/api/explorer/forecast")
def forecast(lat: float = Lat, lon: float = Lon):
    today = date.today()
    rows = sample.days(today, today + timedelta(days=6), lat, lon)
    return section(lat, lon, {"issuedAt": datetime.now(timezone.utc).isoformat(), "alerts": [], "days": [
        {"date": r["date"].isoformat(), "tMaxC": round(r["tmax"], 1), "tMinC": round(r["tmin"], 1),
         "popPct": r["pop"], "qpfMm": r["rain"], "fretMm": r["et0"]} for r in rows],
        "statements": [sample.statement("fc-1", f"Expected rain over 7 days: {sum(r['rain'] for r in rows):.1f} mm.", "forecast")]},
        "Sample forecast")


@router.get("/api/explorer/groundwater")
def groundwater(lat: float = Lat, lon: float = Lon, radiusKm: float = Query(15, ge=1, le=50)):
    end = date.today() - timedelta(days=1)
    points = []
    for i in range(0, 730, 10):
        d = end - timedelta(days=729 - i)
        seasonal = sample.math.sin(2 * sample.math.pi * d.timetuple().tm_yday / 365)
        points.append({"t": d.isoformat(), "v": round(3 + 0.4 * seasonal, 2)})
    well = {"site": {"network": "SAMPLE", "id": "W1", "name": "Sample well", "lat": lat + 0.02, "lon": lon + 0.02,
                     "distanceKm": round(sample.distance_km(lat, lon, lat + 0.02, lon + 0.02), 1)},
            "wellDepthM": 18, "aquifer": "Sample aquifer",
            "latest": {"date": points[-1]["t"], "depthToWaterM": points[-1]["v"], "approval": "provisional"},
            "change30dM": round(points[-1]["v"] - points[-4]["v"], 2),
            "trend": {"slopeMPerYear": 0.0, "years": 2, "n": len(points), "method": "Not calculated for sample data"},
            "series": {"id": "dtw", "label": "Depth to water", "unit": "m", "kind": "observed", "points": points}}
    return section(lat, lon, {"searchRadiusKm": radiusKm, "wells": [well], "statements": [sample.statement(
        "gw-1", "A nearby well shows the aquifer at the well, not the water table under a field.", "interpretation")]},
        "Sample groundwater")


@router.get("/api/explorer/context")
def context(lat: float = Lat, lon: float = Lon):
    return section(lat, lon, {"floodZone": {"zone": "X", "specialFloodHazardArea": False},
                              "protectedArea": {"inside": False, "name": None},
                              "drought": {"mapDate": date.today().isoformat(), "area": "Sample county",
                                          "categoriesPct": {"none": 60, "D0": 40, "D1": 15, "D2": 5, "D3": 0, "D4": 0}},
                              "statements": [sample.statement("ctx-1", "15% of the sample county is in moderate drought or worse.", "mapped")]},
                   "Sample context")


@router.get("/api/explorer/climate")
def climate(lat: float = Lat, lon: float = Lon):
    normal = [60, 65, 80, 70, 95, 190, 185, 195, 160, 75, 55, 60]
    month = date.today().month
    monthly = [{"month": i + 1, "normalMm": n, "thisYearMm": round(n * (0.8 + 0.05 * (i % 7)), 1) if i + 1 < month else None,
                "lastYearMm": round(n * (1.1 - 0.04 * (i % 6)), 1)} for i, n in enumerate(normal)]
    this, norm = sum(m["thisYearMm"] or 0 for m in monthly), sum(normal[: month - 1])
    return section(lat, lon, {"kind": "estimated", "monthly": monthly, "yearToDate": {
        "thisYearMm": round(this, 1), "normalMm": norm, "pctOfNormal": round(100 * this / norm) if norm else None},
        "statements": [sample.statement("clim-1", "Rainfall is compared with an invented sample normal.", "estimated")]},
        "Sample climate")
