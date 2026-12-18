"""More FMI open data products, next to the daily weather and forecast in ``fmi.py``.

What it gives the advisor:
- soil temperature and soil water at FMI soil stations (is the soil warm enough to sow, is it waterlogged?)
- global radiation (better ET0 than the temperature-only estimate)
- lightning strikes near the field (storm warnings for field work)
- 1991-2020 monthly normals at the nearest climate station (this season against the usual one)

All stored query ids below are in the live ``listStoredQueries`` answer read on 2026-12-17.
Parameter names are not fixed here on purpose: without ``parameters`` FMI returns every default parameter of
the query, and the rows keep FMI's own names. ``scripts/check_live_sources.py`` prints them on the first live run.

Licence CC BY 4.0, credit "Finnish Meteorological Institute". Limits: 20,000 download requests per day and
600 requests per 5 minutes (FMI open data manual).
"""
from __future__ import annotations

import logging
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from . import http
from .fmi import WFS, _distance_km, parse_simple

log = logging.getLogger("data_sources.fmi_more")

SOIL_QUERY = "fmi::observations::soil::hourly::simple"
RADIATION_QUERY = "fmi::observations::radiation::simple"
LIGHTNING_QUERY = "fmi::observations::lightning::simple"
NORMALS_QUERY = "fmi::observations::weather::monthly::30year::simple"
MONTHLY_QUERY = "fmi::observations::weather::monthly::simple"
LICENCE = {"license": "CC BY 4.0", "attribution": "Finnish Meteorological Institute",
           "url": "https://en.ilmatieteenlaitos.fi/open-data"}


def provenance(dataset: str, query: str, notes: list[str] | None = None) -> dict:
    return {"source": "FMI", "dataset": dataset, "url": f"{WFS}?storedquery_id={query}", **{
        k: v for k, v in LICENCE.items() if k != "url"}, "retrievedAt": datetime.now(timezone.utc).isoformat(),
            "cache": {"hit": False, "ageSeconds": 0}, "notes": notes or []}


def _bbox(lat: float, lon: float, radius_deg: float) -> str:
    return f"{lon - radius_deg * 2:.4f},{lat - radius_deg:.4f},{lon + radius_deg * 2:.4f},{lat + radius_deg:.4f}"


def _z(t: datetime) -> str:
    return t.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _query(query: str, **params) -> list[dict]:
    base = {"service": "WFS", "version": "2.0.0", "request": "getFeature", "storedquery_id": query}
    return parse_simple(http.get("FMI", WFS, {**base, **{k: v for k, v in params.items() if v is not None}}))


def nearest_station_series(rows: list[dict], lat: float, lon: float) -> tuple[Optional[dict], list[dict]]:
    """Group simple rows by station location and keep the nearest station that has any value."""
    by_station: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        by_station[(r["lat"], r["lon"])].append(r)
    usable = [(k, v) for k, v in by_station.items() if any(r["value"] is not None for r in v)]
    if not usable:
        return None, []
    (slat, slon), series = min(usable, key=lambda kv: _distance_km(lat, lon, *kv[0]))
    km = round(_distance_km(lat, lon, slat, slon), 1)
    return {"network": "FMI", "lat": slat, "lon": slon, "distanceKm": km}, series


def pivot_by_time(series: list[dict]) -> list[dict]:
    """[{time, name, value}] -> [{time, <name>: value, ...}] sorted by time."""
    out: dict[datetime, dict] = defaultdict(dict)
    for r in series:
        out[r["time"]][r["name"]] = r["value"]
    return [{"time": t.isoformat(), **vals} for t, vals in sorted(out.items())]


def soil_observations(lat: float, lon: float, hours: int = 48, radius_deg: float = 1.5) -> dict:
    """Hourly soil temperature and moisture from the nearest FMI soil station (sparse network, ~30 sites)."""
    end = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    rows = _query(SOIL_QUERY, bbox=_bbox(lat, lon, radius_deg), starttime=_z(end - timedelta(hours=hours)),
                  endtime=_z(end))
    station, series = nearest_station_series(rows, lat, lon)
    if station is None:
        raise http.ProviderError("FMI", f"no soil station within {radius_deg} degrees")
    return {"station": station, "hours": pivot_by_time(series),
            "provenance": [provenance("Soil observations (hourly)", SOIL_QUERY,
                                      ["Soil stations are few; the nearest one may be far from the field."])]}


def radiation(lat: float, lon: float, start: date, end: date, radius_deg: float = 1.5) -> dict:
    """Daily global radiation in MJ/m2 from the nearest radiation station, integrated from W/m2 means.

    FMI's radiation query returns 1-minute W/m2 values (parameter names starting with GLOB). We average each
    day and multiply by 0.0864, the same conversion the reference site used. Days with under 80 % coverage
    are left as None.
    """
    if (end - start).days > 6:
        raise http.ProviderError("FMI", "radiation query is 1-minute data; ask for at most 7 days at a time")
    rows = _query(RADIATION_QUERY, bbox=_bbox(lat, lon, radius_deg), starttime=f"{start.isoformat()}T00:00:00Z",
                  endtime=f"{end.isoformat()}T23:59:00Z")
    glob = [r for r in rows if (r["name"] or "").upper().startswith("GLOB")]
    station, series = nearest_station_series(glob, lat, lon)
    if station is None:
        raise http.ProviderError("FMI", "no global radiation values near the point")
    per_day: dict[date, list[float]] = defaultdict(list)
    times_per_day: dict[date, int] = defaultdict(int)
    for r in series:
        d = r["time"].date()
        times_per_day[d] += 1
        if r["value"] is not None and r["value"] > -50:  # small negative night values are sensor offset
            per_day[d].append(max(0.0, r["value"]))
    days = []
    for d in sorted(times_per_day):
        vals = per_day.get(d, [])
        complete = times_per_day[d] >= 0.8 * 1440 and len(vals) >= 0.8 * times_per_day[d]
        days.append({"date": d.isoformat(), "rsMJm2": round(sum(vals) / len(vals) * 0.0864, 2) if vals and complete
                     else None, "samples": len(vals)})
    return {"station": station, "days": days,
            "provenance": [provenance("Global radiation", RADIATION_QUERY, ["Daily mean W/m2 x 0.0864 = MJ/m2"])]}


def lightning(lat: float, lon: float, hours: int = 24, radius_km: float = 30) -> dict:
    """Lightning strikes within ``radius_km`` in the last ``hours`` hours."""
    end = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    deg = radius_km / 111.0
    rows = _query(LIGHTNING_QUERY, bbox=_bbox(lat, lon, deg), starttime=_z(end - timedelta(hours=hours)),
                  endtime=_z(end))
    strikes: dict[tuple, dict] = {}
    for r in rows:
        key = (r["lat"], r["lon"], r["time"])
        strikes.setdefault(key, {"lat": r["lat"], "lon": r["lon"], "time": r["time"].isoformat()})[r["name"]] = r["value"]
    near = []
    for s in strikes.values():
        km = _distance_km(lat, lon, s["lat"], s["lon"])
        if km <= radius_km:
            near.append({**s, "distanceKm": round(km, 1)})
    near.sort(key=lambda s: s["time"], reverse=True)
    return {"count": len(near), "nearestKm": min((s["distanceKm"] for s in near), default=None),
            "latest": near[0]["time"] if near else None, "strikes": near[:200],
            "provenance": [provenance("Lightning observations", LIGHTNING_QUERY)]}


def monthly_normals(lat: float, lon: float, radius_deg: float = 1.0) -> dict:
    """1991-2020 monthly normals at the nearest climate station: rows {month, <FMI parameter>: value}."""
    rows = _query(NORMALS_QUERY, bbox=_bbox(lat, lon, radius_deg))
    station, series = nearest_station_series(rows, lat, lon)
    if station is None:
        raise http.ProviderError("FMI", f"no 30-year normals station within {radius_deg} degrees")
    months: dict[int, dict] = defaultdict(dict)
    for r in series:
        months[r["time"].month][r["name"]] = r["value"]
    return {"station": station, "months": [{"month": m, **v} for m, v in sorted(months.items())],
            "provenance": [provenance("Monthly normals 1991-2020", NORMALS_QUERY)]}
