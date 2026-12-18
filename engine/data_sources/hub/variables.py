"""The vocabulary of the data layer: every variable the advisor can ask for.

Connectors name these ids in their capabilities. A connector that brings something new registers a new
Variable with ``register_variable`` in its own module, so no shared file has to change.
"""
from __future__ import annotations

import threading

from .model import Variable

WEATHER_FIELDS = ("tmax", "tmin", "tmean", "rain", "snow", "et0")

_BUILTIN = [
    Variable("weather.daily", "Daily weather", "daily_series", "degC, mm, cm", ttl_s=3 * 3600,
             fuse_fields=WEATHER_FIELDS, description="Observed daily temperature, precipitation, snow depth and "
             "reference ET. Station first, gridded data fills gaps."),
    Variable("weather.forecast", "Daily forecast", "daily_series", "degC, mm, %", ttl_s=1800,
             fuse_fields=("tmax", "tmin", "rain", "et0", "pop"), description="Point forecast summed into local days."),
    Variable("soil.class", "Soil texture class", "value", ttl_s=30 * 86400,
             description="One of fieldwater.soils.SOIL_CLASSES ids, with its basis."),
    Variable("climate.monthly", "Monthly precipitation vs normal", "value", "mm", ttl_s=86400,
             sample_in_live=True, description="This year, last year and the 1991-2020 normal by month."),
    Variable("groundwater.level", "Groundwater level", "value", "m", ttl_s=86400, sample_in_live=True,
             description="Nearest monitoring tube: depth to water series and trend."),
    Variable("context.areas", "Protected and risk areas", "value", ttl_s=7 * 86400, sample_in_live=True,
             fuse_fields=("groundwaterArea", "natura2000", "floodRisk", "acidSulfateSoil", "peatArea"),
             description="Classified groundwater area, Natura 2000, flood risk area, acid sulfate soil and peat at "
             "the point. Each layer may come from a different source."),
    Variable("drought.index", "Drought and soil moisture", "value", ttl_s=86400, sample_in_live=True,
             description="Soil moisture anomaly and drought level."),
    Variable("hydrology.discharge", "River discharge", "value", "m3/s", ttl_s=3600,
             description="Nearest discharge station and recent values."),
    Variable("hydrology.water_level", "Water level", "value", "cm", ttl_s=3600,
             description="Nearest water level station and recent values."),
    Variable("land.parcel", "Declared field parcel", "value", ttl_s=7 * 86400,
             description="The declared crop parcel at a point, with boundary."),
    Variable("airspace.uas_zones", "Drone zones", "value", ttl_s=6 * 3600,
             description="UAS geographical zones over a point. Information only."),
    Variable("vegetation.index", "Vegetation index series", "value", ttl_s=12 * 3600,
             description="Sentinel-2 NDVI/NDMI statistics over the field."),
    Variable("stats.crop_yield", "Regional crop yields", "table", "kg/ha", ttl_s=7 * 86400, point=False,
             description="Official yield statistics for a region."),
    Variable("stats.input_prices", "Farm input price index", "table", "2000=100", ttl_s=7 * 86400, point=False,
             description="Index of purchase prices of farm inputs."),
    Variable("place.search", "Place search", "features", ttl_s=7 * 86400, point=False, sample_in_live=True,
             description="Place names to coordinates."),
]

_lock = threading.Lock()
VARIABLES: dict[str, Variable] = {v.id: v for v in _BUILTIN}


def register_variable(v: Variable) -> Variable:
    """Add a variable. Registering the same id twice keeps the first one and returns it."""
    with _lock:
        return VARIABLES.setdefault(v.id, v)


def get_variable(variable_id: str) -> Variable:
    try:
        return VARIABLES[variable_id]
    except KeyError:
        raise KeyError(f"unknown variable '{variable_id}'. Known: {', '.join(sorted(VARIABLES))}") from None
