"""SYNTHETIC Finnish weather and soil for offline work and tests. Nothing here is a measurement.

The generator follows Finland's climate in broad strokes: July highs near 22 C in the south and
18 C in Lapland, winters below zero, and summer rain on about 40% of days. It is a stand-in for
FMI data, the way a flight simulator stands in for a real aircraft: good for practice, never for
an actual decision.
"""
from __future__ import annotations

import math
from datetime import date, timedelta

import numpy as np

from fieldwater.evapotranspiration import reference_et_from_temperature

from .places import PLACES


def _season(day: date) -> float:
    """+1 in mid July, -1 in mid January."""
    return math.cos(2 * math.pi * (day.timetuple().tm_yday - 197) / 365)


def day(d: date, lat: float, lon: float) -> dict:
    rng = np.random.default_rng([d.toordinal(), int((lat + 90) * 10), int((lon + 180) * 10)])
    s = _season(d)
    north = max(0.0, lat - 60)
    summer_high, winter_high = 22 - 0.5 * north, -2 - 1.2 * north
    tmax = (summer_high + winter_high) / 2 + (summer_high - winter_high) / 2 * s + rng.normal(0, 2.5)
    tmin = tmax - rng.uniform(5, 11)
    wet = rng.random() < 0.40
    rain = round(float(rng.gamma(1.0, 5.5)), 1) if wet else 0.0
    et0 = reference_et_from_temperature(tmax=tmax, tmin=tmin, lat=lat, elevation_m=60, day=d)
    return {"date": d, "tmax": round(tmax, 1), "tmin": round(tmin, 1), "tmean": round((tmax + tmin) / 2, 1),
            "rain": rain, "snow": None, "et0": round(et0, 2),
            "pop": int(rng.integers(55, 95)) if wet else int(rng.integers(0, 30))}


def days(start: date, end: date, lat: float, lon: float) -> list[dict]:
    rows = [day(start + timedelta(days=i), lat, lon) for i in range((end - start).days + 1)]
    # Snow depth: accumulate precipitation on freezing days, melt 3 mm per degree-day above zero.
    snow_mm = 0.0
    for r in rows:
        if r["tmean"] < 0:
            snow_mm += r["rain"]
        else:
            snow_mm = max(0.0, snow_mm - 3 * r["tmean"])
        r["snow"] = round(snow_mm / 3, 0)  # about 3 mm of water per cm of settled snow
    return rows


def stations() -> list[dict]:
    return [{"network": "SAMPLE", "id": f"S{i:02d}", "name": f"Sample station {n}", "lat": la, "lon": lo,
             "elevationM": 60, "hasSoilMoisture": False} for i, (n, _, la, lo) in enumerate(PLACES[:12], 1)]


SOIL_CLASS = "fine_fine_sand"  # the synthetic answer for every point
