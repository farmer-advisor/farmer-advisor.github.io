"""Domain model for the European sources.

Think of every connector as a customs office at the EU border of the app: whatever a provider
sends (GRIB, JSON-stat, CSV with semicolons, STAC items) is declared, converted to metric and
stamped with provenance here, and only these shapes travel further into the engine.

The shapes below depend on nothing but pydantic and the engine domain model.
"""
from __future__ import annotations

from datetime import date, datetime, timezone  # noqa: F401  (date is used by pydantic annotations)
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

# Mainland Finland plus the Aland islands, with a small margin. south, north, west, east.
FINLAND_BOUNDS = (59.3, 70.2, 19.0, 31.7)

# NUTS 2 regions of mainland Finland and Aland (NUTS 2024). Used by the Eurostat connector.
FINLAND_NUTS2 = {
    "FI19": "Lansi-Suomi (West Finland)",
    "FI1B": "Helsinki-Uusimaa",
    "FI1C": "Etela-Suomi (South Finland)",
    "FI1D": "Pohjois- ja Ita-Suomi (North and East Finland)",
    "FI20": "Aland",
}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Point(Strict):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class BBox(Strict):
    """Bounding box in EPSG:4326 degrees."""
    west: float = Field(ge=-180, le=180)
    south: float = Field(ge=-90, le=90)
    east: float = Field(ge=-180, le=180)
    north: float = Field(ge=-90, le=90)

    @field_validator("north")
    @classmethod
    def _north_above_south(cls, v: float, info) -> float:
        south = info.data.get("south")
        if south is not None and v <= south:
            raise ValueError(f"north {v} must be above south {south}")
        return v

    @classmethod
    def around(cls, p: Point, half_size_deg: float = 0.001) -> "BBox":
        """A small box around a point; 0.001 deg is about 110 m north-south at any latitude."""
        return cls(west=p.lon - half_size_deg, south=p.lat - half_size_deg,
                   east=p.lon + half_size_deg, north=p.lat + half_size_deg)

    def as_list(self) -> list[float]:
        return [self.west, self.south, self.east, self.north]

    @property
    def centre(self) -> Point:
        return Point(lat=(self.south + self.north) / 2, lon=(self.west + self.east) / 2)


def in_finland(lat: float, lon: float) -> bool:
    s, n, w, e = FINLAND_BOUNDS
    return s <= lat <= n and w <= lon <= e


class Provenance(Strict):
    """Same keys as api/sample_data.provenance(), so the receipts and UI need no change."""
    source: str
    dataset: str
    url: str
    retrievedAt: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    license: str
    attribution: str
    cache: dict[str, Any] = Field(default_factory=lambda: {"hit": False, "ageSeconds": 0})
    notes: list[str] = []


class SourceResult(Strict):
    """What every public connector function returns. `data` is None when `error` is set.

    Adapter rule 5 of spec/data/sources.md: a failing provider returns an error section and
    lets the others load.
    """
    data: Any = None
    provenance: list[Provenance] = []
    error: Optional[dict[str, Any]] = None
    warnings: list[str] = []

    @property
    def ok(self) -> bool:
        return self.error is None


class DailyMet(Strict):
    """One day of weather, metric, before it becomes the engine's DayWeather."""
    date: date
    tmax_c: Optional[float] = None
    tmin_c: Optional[float] = None
    tmean_c: Optional[float] = None
    rain_mm: Optional[float] = Field(default=None, ge=0)
    rs_mj_m2: Optional[float] = Field(default=None, ge=0)
    wind10_ms: Optional[float] = Field(default=None, ge=0)
    vapour_pressure_kpa: Optional[float] = Field(default=None, ge=0)
    et0_mm: Optional[float] = Field(default=None, ge=0)
    snow_depth_cm: Optional[float] = Field(default=None, ge=0)
    soil_water_m3m3: Optional[float] = Field(default=None, ge=0, le=1)
    et0_method: Optional[str] = None  # "provider" or "fao56" when computed here


class IndexObservation(Strict):
    """One satellite statistic over a field for one interval (for example one Sentinel-2 day)."""
    start: datetime
    end: datetime
    index: str               # NDVI, NDMI, VV, VH, ...
    mean: Optional[float]
    min: Optional[float] = None
    max: Optional[float] = None
    stdev: Optional[float] = None
    valid_pixels: int = 0
    nodata_pixels: int = 0

    @property
    def valid_fraction(self) -> float:
        total = self.valid_pixels + self.nodata_pixels
        return self.valid_pixels / total if total else 0.0


class SoilHorizonEU(Strict):
    top_cm: float
    bottom_cm: float
    sand_pct: Optional[float] = None
    silt_pct: Optional[float] = None
    clay_pct: Optional[float] = None
    organic_carbon_g_kg: Optional[float] = None
    ph_h2o: Optional[float] = None
    bulk_density_g_cm3: Optional[float] = None
    field_capacity_pct_vol: Optional[float] = None
    wilting_point_pct_vol: Optional[float] = None

    @property
    def awc_mm_per_mm(self) -> Optional[float]:
        if self.field_capacity_pct_vol is None or self.wilting_point_pct_vol is None:
            return None
        return max(0.0, (self.field_capacity_pct_vol - self.wilting_point_pct_vol) / 100)


class StatRow(Strict):
    """One tidy observation from a statistics cube (Eurostat JSON-stat)."""
    dims: dict[str, str]
    labels: dict[str, str] = {}
    value: Optional[float]
    status: Optional[str] = None


Access = Literal["open", "free_registration", "free_registration_and_request", "licence_agreement"]
