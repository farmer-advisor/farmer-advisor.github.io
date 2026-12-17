"""Domain model. Every other module depends on this one; it depends on nothing."""
from __future__ import annotations

from datetime import date
from typing import Annotated, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field

MM_PER_INCH = 25.4
SUPPORTED_SYSTEMS = {"drip", "overhead_sprinkler", "traveller_gun", "center_pivot"}

# Default application efficiency (%). ASSUMPTION: typical textbook values, confirm locally.
# A travelling gun (sadetuskone with a big-gun nozzle) is the common system for Finnish potato fields;
# wind drift makes it the least efficient of the four.
DEFAULT_EFFICIENCY = {"drip": 90.0, "overhead_sprinkler": 75.0, "traveller_gun": 70.0, "center_pivot": 85.0}

# Crops with crop coefficients in evapotranspiration.CROPS. Keep the two lists in step.
CropId = Literal["potato", "strawberry", "carrot", "onion", "cabbage", "spring_barley", "spring_wheat", "oats"]

# Finnish soil texture classes as used in the national soil fertility test (viljavuustutkimus).
# Hydraulic values for each class are in soils.py.
SoilClassId = Literal["sand", "coarse_fine_sand", "fine_fine_sand", "silt", "clay_silt", "clay",
                      "moraine", "mull", "peat"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Depth(Strict):
    value: float = Field(ge=0, le=2000)
    unit: Literal["in", "mm"]

    @property
    def mm(self) -> float:
        return self.value * MM_PER_INCH if self.unit == "in" else self.value


class Rate(Strict):
    value: float = Field(gt=0, le=200)
    unit: Literal["in/h", "mm/h"]

    @property
    def mm_h(self) -> float:
        return self.value * MM_PER_INCH if self.unit == "in/h" else self.value


class AvailableWater(Strict):
    value: float = Field(gt=0, le=1)
    unit: Literal["in/in"] = "in/in"


class Location(Strict):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class Polygon(Strict):
    type: Literal["Polygon"] = "Polygon"
    coordinates: list[list[tuple[float, float]]] = Field(min_length=1, max_length=5)


class Irrigation(Strict):
    system: Literal["drip", "overhead_sprinkler", "traveller_gun", "center_pivot", "micro_sprinkler",
                    "seepage", "subsurface_drainage", "other"]
    applicationRate: Optional[Rate] = None
    efficiencyPct: Optional[float] = Field(default=None, ge=30, le=100)
    maxHoursPerDay: Optional[float] = Field(default=None, gt=0, le=24)
    minEventMinutes: Optional[float] = Field(default=None, ge=0, le=720)
    blockedWeekdays: list[Annotated[int, Field(ge=0, le=6)]] = []  # 0 = Sunday
    mulch: Literal["none", "plastic"] = "none"
    wettedPct: Optional[float] = Field(default=None, ge=5, le=100)


class SoilOverride(Strict):
    soilClass: Optional[SoilClassId] = None  # from the farm's soil test report, if the grower knows it
    rootDepth: Optional[Depth] = None
    availableWater: Optional[AvailableWater] = None
    shallowWaterTable: Optional[bool] = None


class FieldConfig(Strict):
    name: Optional[str] = Field(default=None, max_length=80)
    location: Location
    boundary: Optional[Polygon] = None
    areaHa: Optional[float] = Field(default=None, gt=0, le=10_000)
    crop: CropId
    plantingDate: date
    expectedEndDate: Optional[date] = None
    irrigation: Irrigation
    soil: SoilOverride = SoilOverride()
    weatherStationId: Optional[str] = None  # FMI station id (fmisid), if the grower prefers one


class IrrigationEvent(Strict):
    kind: Literal["irrigation"]
    date: date
    depth: Optional[Depth] = None
    durationHours: Optional[float] = Field(default=None, gt=0, le=24)


class RainEvent(Strict):
    kind: Literal["rain"]
    date: date
    depth: Depth


class SoilMoistureEvent(Strict):
    kind: Literal["soil_moisture"]
    date: date
    vwcPct: float = Field(ge=0, le=70)
    depth: Depth


class WettedEvent(Strict):
    kind: Literal["wetted"]
    date: date


FieldEvent = Annotated[
    Union[IrrigationEvent, RainEvent, SoilMoistureEvent, WettedEvent], Field(discriminator="kind")
]


class Options(Strict):
    horizonDays: int = Field(default=7, ge=3, le=7)
    members: int = Field(default=500, ge=100, le=2000)
    seed: int = Field(default=1, ge=0, le=2_147_483_647)


class SoilProfile(Strict):
    """What the engine needs from a soil provider."""
    awc_mm_per_mm: float = Field(gt=0, le=1)
    root_depth_mm: float = Field(gt=0)
    field_capacity_pct: Optional[float] = None
    hydrologic_group: str = "B"


class DayWeather(Strict):
    date: date
    et0_mm: float = Field(ge=0)
    rain_mm: float = Field(ge=0)
    pop_pct: Optional[float] = None  # forecast days only
    tmin_c: Optional[float] = None   # for frost checks and the effective temperature sum
    tmax_c: Optional[float] = None
    snow_cm: Optional[float] = None


class NeedsInput(Exception):
    """The setup is valid, but the water balance cannot start yet."""
    def __init__(self, missing: list[dict]):
        self.missing = missing
        super().__init__("; ".join(m["message"] for m in missing))


class Refused(Exception):
    """The request is outside the supported scope."""
