"""Sample (synthetic) capabilities: the whole app works offline with these, and they are labelled as such.

In live mode they stand in only for variables that allow it (groundwater, context, drought, climate), and the
answer then carries the ``sample`` flag and a ``not_connected`` warning. They never fill gaps in real data.
"""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone

from data_sources.fi import places, region, synthetic

from .model import Capability, Payload, Query, Tier

SAMPLE_WARNING = {"code": "sample", "message": "Synthetic sample data, not measurements."}
# Shape of a southern Finnish 1991-2020 monthly precipitation normal (mm).
SAMPLE_NORMAL = [55, 40, 37, 33, 38, 66, 77, 80, 60, 74, 68, 59]


def sample_provenance(dataset: str) -> dict:
    return {"source": "sample", "dataset": dataset, "url": None, "license": "Synthetic sample data",
            "attribution": "Synthetic sample data", "retrievedAt": datetime.now(timezone.utc).isoformat(),
            "cache": {"hit": False, "ageSeconds": 0}, "notes": []}


def _sample(data, dataset: str, meta: dict | None = None) -> Payload:
    return Payload(data, [sample_provenance(dataset)], [dict(SAMPLE_WARNING)], meta or {})


def _today(q: Query) -> date:
    return q.param("today") or date.today()


def weather_daily(q: Query) -> Payload:
    near = min(synthetic.stations(), key=lambda s: _km(q.lat, q.lon, s["lat"], s["lon"]))
    station = {**near, "distanceKm": round(_km(q.lat, q.lon, near["lat"], near["lon"]), 1)}
    return _sample(synthetic.days(q.start, q.end, q.lat, q.lon), "Sample daily weather", {"station": station})


def weather_forecast(q: Query) -> Payload:
    return _sample(synthetic.days(q.start, q.end, q.lat, q.lon), "Sample forecast")


def soil_class(q: Query) -> Payload:
    return _sample({"soilClass": synthetic.SOIL_CLASS, "basis": "Synthetic sample soil"}, "Sample soil")


def climate_monthly(q: Query) -> Payload:
    month = _today(q).month
    this = [round(n * (0.8 + 0.05 * (i % 7)), 1) if i + 1 < month else None for i, n in enumerate(SAMPLE_NORMAL)]
    last = [round(n * (1.1 - 0.04 * (i % 6)), 1) for i, n in enumerate(SAMPLE_NORMAL)]
    return _sample({"normal": list(SAMPLE_NORMAL), "thisYear": this, "lastYear": last},
                   "Sample climate normals (FMI normals planned)")


def groundwater_level(q: Query) -> Payload:
    end = _today(q) - timedelta(days=1)
    points = []
    for i in range(0, 730, 10):
        d = end - timedelta(days=729 - i)
        doy = d.timetuple().tm_yday  # Finnish groundwater peaks after snowmelt (May) and in late autumn
        points.append({"t": d.isoformat(), "v": round(2.5 - 0.5 * math.cos(2 * math.pi * (doy - 130) / 365)
                                                      - 0.2 * math.cos(4 * math.pi * (doy - 130) / 365), 2)})
    well = {"site": {"network": "SAMPLE", "id": "P1", "name": "Sample groundwater tube", "lat": q.lat + 0.02,
                     "lon": q.lon + 0.02, "distanceKm": 2.5},
            "wellDepthM": 8, "aquifer": "Sample esker aquifer",
            "latest": {"date": points[-1]["t"], "depthToWaterM": points[-1]["v"], "approval": "provisional"},
            "change30dM": round(points[-1]["v"] - points[-4]["v"], 2),
            "trend": {"slopeMPerYear": 0.0, "years": 2, "n": len(points), "method": "Not calculated for sample data"},
            "series": {"id": "dtw", "label": "Depth to water", "unit": "m", "kind": "observed", "points": points}}
    return _sample({"wells": [well]}, "Sample groundwater (SYKE monitoring planned)")


def context_areas(q: Query) -> Payload:
    return _sample({"groundwaterArea": {"inside": False, "name": None, "class": None},
                    "natura2000": {"inside": False, "name": None},
                    "floodRisk": {"inside": False, "returnPeriodYears": None}},
                   "Sample context (SYKE layers planned)")


def drought_index(q: Query) -> Payload:
    return _sample({"date": _today(q).isoformat(), "soilMoistureAnomaly": -0.4, "level": "watch"},
                   "Sample drought index (EDO planned)")


def place_search(q: Query) -> Payload:
    """The offline gazetteer is real (a curated list of Finnish places), so it is 'mapped', not sample."""
    return Payload(places.find(q.param("text", "")), [{
        "source": "offline_places", "dataset": "Offline list of Finnish places", "url": None,
        "license": "Project data", "attribution": "Field advisor project", "notes": []}])


def _km(a: float, b: float, c: float, d: float) -> float:
    p = math.pi / 180
    h = math.sin((c - a) * p / 2) ** 2 + math.cos(a * p) * math.cos(c * p) * math.sin((d - b) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def capabilities() -> list[Capability]:
    cov = region.covered
    s = lambda var, fn, label: Capability("sample", var, Tier.SAMPLE, "sample", fn, label=label, quality=0.0,  # noqa: E731
                                         coverage=cov, institute="Synthetic", licence="Synthetic sample data")
    return [
        s("weather.daily", weather_daily, "Sample daily weather"),
        s("weather.forecast", weather_forecast, "Sample forecast"),
        s("soil.class", soil_class, "Sample soil"),
        s("climate.monthly", climate_monthly, "Sample climate normals"),
        s("groundwater.level", groundwater_level, "Sample groundwater tube"),
        s("context.areas", context_areas, "Sample protected and risk areas"),
        s("drought.index", drought_index, "Sample drought index"),
        Capability("offline_places", "place.search", Tier.SAMPLE, "mapped", place_search,
                   label="Offline list of Finnish places", quality=0.6, institute="Field advisor project"),
    ]
