"""SYNTHETIC sample data in the same shapes the reference site returns.

Replace each function with an adapter that calls a real provider. Nothing here is a measurement.
"""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone

import numpy as np

from fieldwater.domain import DayWeather, SoilProfile
from fieldwater.evapotranspiration import reference_et, wind_at_2m

PLACES = [("Sample Grove", 28.10, -81.70), ("Sample Prairie", 27.40, -81.30), ("Sample Springs", 29.60, -82.40),
          ("Sample Bay", 26.60, -81.60)]
STATIONS = [{"network": "SAMPLE", "id": f"{i:03d}", "name": n, "lat": la, "lon": lo, "elevationM": 20,
             "hasSoilMoisture": i % 2 == 1} for i, (n, la, lo) in enumerate(PLACES, 1)]
BOUNDS = (24.3, 31.1, -87.7, -79.8)  # south, north, west, east


def covered(lat: float, lon: float) -> bool:
    s, n, w, e = BOUNDS
    return s <= lat <= n and w <= lon <= e


def provenance(dataset: str) -> dict:
    return {"source": "sample", "dataset": dataset, "url": "https://example.com/replace-me",
            "retrievedAt": datetime.now(timezone.utc).isoformat(), "license": "Synthetic sample data",
            "attribution": "Synthetic sample data", "cache": {"hit": False, "ageSeconds": 0}, "notes": []}


def statement(id_: str, text: str, kind: str, basis: str = "Synthetic sample data") -> dict:
    return {"id": id_, "text": text, "kind": kind, "basis": basis}


def distance_km(a, b, c, d) -> float:
    p = math.pi / 180
    h = (math.sin((c - a) * p / 2) ** 2
         + math.cos(a * p) * math.cos(c * p) * math.sin((d - b) * p / 2) ** 2)
    return 12742 * math.asin(math.sqrt(h))


def nearest_stations(lat, lon) -> list[dict]:
    rows = []
    for s in STATIONS:
        km = round(distance_km(lat, lon, s["lat"], s["lon"]), 1)
        level = "good" if km <= 10 else "fair" if km <= 30 else "poor"
        rows.append({**s, "distanceKm": km, "representativeness": {"level": level, "distanceKm": km}})
    return sorted(rows, key=lambda r: r["distanceKm"])


def _daily(day: date, lat: float, lon: float) -> dict:
    rng = np.random.default_rng([day.toordinal(), int((lat + 90) * 10), int((lon + 180) * 10)])
    season = math.cos(2 * math.pi * (day.timetuple().tm_yday - 200) / 365)
    tmax = 27 + 5 * season + rng.normal(0, 1.5)
    tmin = tmax - rng.uniform(8, 12)
    wet = rng.random() < 0.3 + 0.15 * season
    rain = float(rng.gamma(1.2, 8)) if wet else 0.0
    rs = (17 + 5 * season) * (0.65 if wet else 1.0)
    et0 = reference_et(tmax=tmax, tmin=tmin, rhmax=95, rhmin=55, u2=wind_at_2m(rng.uniform(1.5, 4), 10), rs=rs,
                       lat=lat, elevation_m=20, day=day)
    return {"date": day, "tmax": tmax, "tmin": tmin, "rain": round(rain, 1), "et0": round(et0, 2),
            "radar": round(rain * rng.uniform(0.7, 1.3), 1), "pop": int(rng.integers(55, 96) if wet else rng.integers(0, 35))}


def days(start: date, end: date, lat: float, lon: float) -> list[dict]:
    return [_daily(start + timedelta(days=i), lat, lon) for i in range((end - start).days + 1)]


def engine_weather(start: date, end: date, lat: float, lon: float) -> list[DayWeather]:
    return [DayWeather(date=d["date"], et0_mm=d["et0"], rain_mm=d["rain"], pop_pct=d["pop"])
            for d in days(start, end, lat, lon)]


def soil(lat: float, lon: float) -> dict:
    def horizon(name, top, bottom, sand, silt, clay, awc, fc, wp):
        return {"name": name, "topCm": top, "bottomCm": bottom, "texture": "Sand" if sand > 85 else "Sandy loam",
                "sandPct": sand, "siltPct": silt, "clayPct": clay, "omPct": 1.5, "ph": 6.2, "ksatUmS": 90,
                "awcCmCm": {"low": awc - 0.02, "rep": awc, "high": awc + 0.02},
                "fieldCapacityPctVol": fc, "wiltingPointPctVol": wp}
    comp = {"name": "Sample sand", "pct": 85, "major": True, "taxonomy": "Synthetic example",
            "drainageClass": "Well drained", "hydrologicGroup": "A", "slopePct": 1, "restrictions": [],
            "horizons": [horizon("A", 0, 20, 90, 6, 4, 0.09, 13, 4), horizon("E", 20, 60, 93, 4, 3, 0.07, 10, 3),
                         horizon("Bt", 60, 120, 70, 12, 18, 0.12, 20, 8)]}
    return {"mapUnits": [{"mukey": "0", "symbol": "S1", "name": "Sample sand, 0 to 2 percent slopes",
                          "drainageClass": "Well drained", "hydrologicGroup": "A",
                          "availableWaterStorage0to100cmCm": 9.4, "waterTableMinDepthCm": None,
                          "floodingFrequency": "None", "components": [comp]}],
            "rootZone": {"depthCm": 30, "limitedBy": None, "availableWaterMm": {"low": 19, "rep": 25, "high": 31}},
            "statements": [statement("soil-1", "The sample soil holds about 25 mm of plant-available water in the top 30 cm.", "mapped")]}


def engine_soil(lat: float, lon: float) -> SoilProfile:
    return SoilProfile(awc_mm_per_mm=25 / 300, root_depth_mm=300, field_capacity_pct=12, hydrologic_group="A")
