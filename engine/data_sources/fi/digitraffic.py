"""Fintraffic Digitraffic road weather stations: a dense second weather network.

Why it helps a farm: FMI has about 200 synoptic stations, Digitraffic about 350 road weather stations along
main roads, reporting every few minutes. For a field far from an FMI station, the nearest road station gives
current air temperature, dew point, rain intensity and wind, which is enough for frost and spraying checks.
FMI moved road weather out of its own open data in August 2026 and points to Digitraffic for it.

Endpoints (checked 2026-12-17, https://digitraffic.fi/en/road-traffic):
  https://tie.digitraffic.fi/api/weather/v1/stations             GeoJSON FeatureCollection of Point stations
  https://tie.digitraffic.fi/api/weather/v1/stations/{id}/data   {id, dataUpdatedTime, sensorValues: [
                                                                   {id, stationId, name, shortName,
                                                                    measuredTime, unit, value}]}
  .../stations/{id}/data/history?from=&to=                       last 24 h by default 1 h
Sensor names are Finnish codes, for example ILMA (air temperature), TIE_2 (road surface), KASTEPISTE (dew
point), SADE_INTENSITEETTI, KESKITUULI. Units come with every value.
Licence: Digitraffic data is open under CC BY 4.0, credit "Fintraffic / digitraffic.fi".
Caveat: sensors stand by the road, not in a field. Use the values for timing, not for water balance.
"""
from __future__ import annotations

from datetime import datetime, timezone

from . import http
from .fmi import _distance_km

BASE = "https://tie.digitraffic.fi/api/weather/v1"
SENSOR_KEYS = {"ILMA": "airTempC", "KASTEPISTE": "dewPointC", "ILMAN_KOSTEUS": "rhPct", "TIE_1": "roadTempC",
               "TIE_2": "roadTemp2C", "KESKITUULI": "windMs", "MAKSIMITUULI": "gustMs",
               "SADE_INTENSITEETTI": "rainIntensityMmH", "SADESUMMA": "rainSumMm", "SADE": "rainState"}


def provenance(dataset: str, url: str) -> dict:
    return {"source": "Digitraffic", "dataset": dataset, "url": url, "license": "CC BY 4.0",
            "attribution": "Fintraffic / digitraffic.fi", "retrievedAt": datetime.now(timezone.utc).isoformat(),
            "cache": {"hit": False, "ageSeconds": 0},
            "notes": ["Road-side sensors; use for timing (frost, spraying), not for field water balance."]}


def parse_stations(body: dict) -> list[dict]:
    if not isinstance(body, dict) or body.get("type") != "FeatureCollection":
        raise http.ProviderError("Digitraffic", "station list is not a GeoJSON FeatureCollection", f"{BASE}/stations")
    out = []
    for f in body.get("features", []):
        coords = (f.get("geometry") or {}).get("coordinates") or []
        props = f.get("properties") or {}
        if len(coords) < 2:
            continue
        out.append({"id": props.get("id", f.get("id")), "name": props.get("name"), "lon": coords[0], "lat": coords[1],
                    "status": props.get("collectionStatus")})
    return out


def stations() -> list[dict]:
    return parse_stations(http.get("Digitraffic", f"{BASE}/stations", as_json=True, ttl_s=86400))


def nearest(lat: float, lon: float, limit: int = 3) -> list[dict]:
    rows = [s for s in stations() if s.get("status") in (None, "GATHERING")]
    for s in rows:
        s["distanceKm"] = round(_distance_km(lat, lon, s["lat"], s["lon"]), 1)
    return sorted(rows, key=lambda s: s["distanceKm"])[:limit]


def parse_data(body: dict) -> dict:
    if not isinstance(body, dict) or "sensorValues" not in body:
        raise http.ProviderError("Digitraffic", "station data has no sensorValues", BASE)
    values, raw = {}, []
    for v in body["sensorValues"]:
        raw.append({"name": v.get("name"), "value": v.get("value"), "unit": v.get("unit"), "time": v.get("measuredTime")})
        key = SENSOR_KEYS.get(v.get("name", ""))
        if key:
            values[key] = v.get("value")
    return {"stationId": body.get("id"), "updated": body.get("dataUpdatedTime"), "values": values, "sensors": raw}


def latest_near(lat: float, lon: float) -> dict:
    """Current readings of the nearest working road weather station."""
    errors = []
    for st in nearest(lat, lon, limit=3):
        url = f"{BASE}/stations/{st['id']}/data"
        try:
            data = parse_data(http.get("Digitraffic", url, as_json=True, ttl_s=300))
        except http.ProviderError as exc:
            errors.append(str(exc))
            continue
        if data["values"]:
            return {"station": st, **data, "provenance": [provenance("Road weather station data", url)]}
    raise http.ProviderError("Digitraffic", "no nearby station returned readings; " + "; ".join(errors)[:300])
