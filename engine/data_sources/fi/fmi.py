"""Finnish Meteorological Institute (FMI) open data, WFS 2.0 'simple' stored queries.

Docs:    https://en.ilmatieteenlaitos.fi/open-data-manual-fmi-wfs-services
Licence: CC BY 4.0, attribution "Finnish Meteorological Institute". No API key.
Limits:  600 requests per 5 minutes per caller.

The 'simple' format is one XML element per (place, time, parameter):

    <BsWfs:BsWfsElement>
      <BsWfs:Location><gml:Point><gml:pos>60.81 23.50</gml:pos></gml:Point></BsWfs:Location>
      <BsWfs:Time>2026-06-01T00:00:00Z</BsWfs:Time>
      <BsWfs:ParameterName>tmax</BsWfs:ParameterName>
      <BsWfs:ParameterValue>18.2</BsWfs:ParameterValue>
    </BsWfs:BsWfsElement>

VERIFY ON FIRST LIVE RUN: parameter names of the forecast query. Run scripts/check_live_sources.py,
which prints DescribeStoredQueries output if a parameter is rejected.
"""
from __future__ import annotations

import logging
import math
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from defusedxml import ElementTree as ET

from fieldwater.evapotranspiration import reference_et_from_temperature

from . import http
from .region import TIME_ZONE, is_coastal

log = logging.getLogger("data_sources.fmi")
WFS = "https://opendata.fmi.fi/wfs"
NS = {"wfs": "http://www.opengis.net/wfs/2.0", "BsWfs": "http://xml.fmi.fi/schema/wfs/2.0",
      "gml": "http://www.opengis.net/gml/3.2"}
DAILY_QUERY = "fmi::observations::weather::daily::simple"
DAILY_PARAMS = "rrday,tday,tmin,tmax,snow"
FORECAST_QUERY = "fmi::forecast::edited::weather::scandinavia::point::simple"  # about 10 days
FORECAST_FALLBACK = "fmi::forecast::harmonie::surface::point::simple"         # about 2.5 days
FORECAST_PARAMS = "Temperature,Precipitation1h,WindSpeedMS,Humidity"
PROVENANCE = {"source": "FMI", "license": "CC BY 4.0", "attribution": "Finnish Meteorological Institute",
              "url": "https://en.ilmatieteenlaitos.fi/open-data"}


def parse_simple(xml_text: str) -> list[dict]:
    """Flat rows: {lat, lon, time (aware datetime), name, value (float or None)}."""
    try:
        root = ET.fromstring(xml_text.encode())
    except ET.ParseError as exc:
        raise http.ProviderError("FMI", f"unreadable XML: {exc}") from exc
    if root.tag.endswith("ExceptionReport"):
        text = " ".join(t.strip() for t in root.itertext() if t.strip())
        raise http.ProviderError("FMI", f"service exception: {text[:400]}")
    rows = []
    for el in root.iterfind(".//BsWfs:BsWfsElement", NS):
        pos = el.findtext("BsWfs:Location/gml:Point/gml:pos", default="", namespaces=NS).split()
        raw = el.findtext("BsWfs:ParameterValue", default="NaN", namespaces=NS).strip()
        value = float(raw) if raw not in ("", "NaN") else None
        if value is not None and math.isnan(value):
            value = None
        rows.append({"lat": float(pos[0]), "lon": float(pos[1]),
                     "time": datetime.fromisoformat(el.findtext("BsWfs:Time", namespaces=NS).replace("Z", "+00:00")),
                     "name": el.findtext("BsWfs:ParameterName", namespaces=NS), "value": value})
    return rows


def _distance_km(a: float, b: float, c: float, d: float) -> float:
    p = math.pi / 180
    h = math.sin((c - a) * p / 2) ** 2 + math.cos(a * p) * math.cos(c * p) * math.sin((d - b) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def daily_observations(lat: float, lon: float, start: date, end: date, radius_deg: float = 0.6) -> dict:
    """Daily weather from the nearest FMI station that reports temperature.

    Returns {"station": {...}, "days": [{date, tmax, tmin, tmean, rain, snow}]}.
    """
    bbox = f"{lon - radius_deg * 2},{lat - radius_deg},{lon + radius_deg * 2},{lat + radius_deg}"
    rows: list[dict] = []
    chunk = start
    while chunk <= end:  # the service caps one request at about a year of daily values
        stop = min(end, chunk + timedelta(days=360))
        rows += parse_simple(http.get("FMI", WFS, {
            "service": "WFS", "version": "2.0.0", "request": "getFeature", "storedquery_id": DAILY_QUERY,
            "bbox": bbox, "parameters": DAILY_PARAMS,
            "starttime": f"{chunk.isoformat()}T00:00:00Z", "endtime": f"{stop.isoformat()}T00:00:00Z"}))
        chunk = stop + timedelta(days=1)
    by_station: dict[tuple, dict[date, dict]] = defaultdict(lambda: defaultdict(dict))
    for r in rows:
        by_station[(r["lat"], r["lon"])][r["time"].date()][r["name"]] = r["value"]
    usable = [(k, v) for k, v in by_station.items()
              if sum(1 for d in v.values() if d.get("tmax") is not None) >= 0.8 * len(v)]
    if not usable:
        raise http.ProviderError("FMI", f"no station with daily temperatures within {radius_deg} degrees")
    (slat, slon), days = min(usable, key=lambda kv: _distance_km(lat, lon, *kv[0]))
    out = []
    for d in sorted(days):
        v = days[d]
        # FMI marks 'no precipitation' or 'no snow' as -1. Treat it as zero.
        rain = v.get("rrday")
        snow = v.get("snow")
        out.append({"date": d, "tmax": v.get("tmax"), "tmin": v.get("tmin"), "tmean": v.get("tday"),
                    "rain": max(0.0, rain) if rain is not None else None,
                    "snow": max(0.0, snow) if snow is not None else None})
    km = round(_distance_km(lat, lon, slat, slon), 1)
    log.debug("FMI station at %.3f,%.3f (%.1f km) with %d days", slat, slon, km, len(out))
    return {"station": {"network": "FMI", "id": f"{slat:.4f},{slon:.4f}", "name": f"FMI station {km} km away",
                        "lat": slat, "lon": slon, "distanceKm": km}, "days": out}


def point_forecast(lat: float, lon: float, days: int = 7) -> list[dict]:
    """Hourly point forecast summed into local (Helsinki) days.

    Returns [{date, tmax, tmin, rain, pop, u2, rh}] for today and the next days.
    """
    tz = ZoneInfo(TIME_ZONE)
    rows: list[dict] = []
    for query in (FORECAST_QUERY, FORECAST_FALLBACK):
        try:
            rows = parse_simple(http.get("FMI", WFS, {
                "service": "WFS", "version": "2.0.0", "request": "getFeature", "storedquery_id": query,
                "latlon": f"{lat},{lon}", "parameters": FORECAST_PARAMS, "timestep": "60"}, ttl_s=1800))
            if rows:
                break
        except http.ProviderError as exc:
            log.warning("FMI forecast query %s failed: %s", query, exc)
    if not rows:
        raise http.ProviderError("FMI", "no forecast available for this point")
    hours: dict[datetime, dict] = defaultdict(dict)
    for r in rows:
        hours[r["time"]][r["name"]] = r["value"]
    by_day: dict[date, list[dict]] = defaultdict(list)
    for t, v in hours.items():
        by_day[t.astimezone(tz).date()].append(v)
    out = []
    for d in sorted(by_day)[:days]:
        hs = by_day[d]
        temps = [h["Temperature"] for h in hs if h.get("Temperature") is not None]
        if len(temps) < 6:
            continue  # a day with only a few hours left would give a wrong minimum
        rain = sum(h.get("Precipitation1h") or 0.0 for h in hs)
        wet_hours = sum(1 for h in hs if (h.get("Precipitation1h") or 0) >= 0.1)
        winds = [h["WindSpeedMS"] for h in hs if h.get("WindSpeedMS") is not None]
        rhs = [h["Humidity"] for h in hs if h.get("Humidity") is not None]
        out.append({"date": d, "tmax": max(temps), "tmin": min(temps), "rain": round(rain, 1),
                    # ASSUMPTION: FMI's point forecast has no daily probability of rain, so it is
                    # estimated from the number of wet hours. Replace with ensemble data when available.
                    "pop": min(95, 15 * wet_hours) if rain >= 0.2 else 5,
                    "u2": (sum(winds) / len(winds)) * 0.75 if winds else None,  # 10 m to 2 m, FAO-56 eq. 47
                    "rh": sum(rhs) / len(rhs) if rhs else None})
    return out


def add_et0(rows: list[dict], lat: float, lon: float, elevation_m: float = 50) -> list[dict]:
    """Reference ET for each day with FAO-56's missing-data procedure."""
    coastal = is_coastal(lat, lon)
    for r in rows:
        if r.get("tmax") is None or r.get("tmin") is None:
            r["et0"] = None
            continue
        tmax, tmin = max(r["tmax"], r["tmin"]), min(r["tmax"], r["tmin"])
        r["et0"] = round(reference_et_from_temperature(
            tmax=tmax, tmin=tmin, lat=lat, elevation_m=elevation_m, day=r["date"],
            u2=r.get("u2"), rh_mean=r.get("rh"), coastal=coastal), 2)
    return rows


def provenance(dataset: str) -> dict:
    return {**PROVENANCE, "dataset": dataset, "retrievedAt": datetime.now(timezone.utc).isoformat(),
            "cache": {"hit": False, "ageSeconds": 0}, "notes": []}
