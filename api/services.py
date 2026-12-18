"""Everything the API and the agent tools need from the outside world, in one place.

The data comes from datasource.current() (sample or live). Receipts are kept in memory; replace
self.receipts with a database table for production.
"""
from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Callable

import datasource
import explorer
from fieldwater import receipts
from fieldwater.advisor import Prepared, prepare
from fieldwater.domain import DayWeather, FieldConfig, NeedsInput, Options, Refused, SoilProfile
from fieldwater.soils import soil_class

log = logging.getLogger("services")
HISTORY_DAYS = 120
METHODS = ["FAO-56 Penman-Monteith (missing-data procedure)", "FAO-56 root-zone balance", "Dynamic programming",
           "Monte Carlo"]
# Irrigation advice runs while crops can be in the field. ASSUMPTION: 15 April to 15 October covers
# southern Finland; in Lapland the real season is shorter and the planting date limits it anyway.
SEASON = ((4, 15), (10, 15))


def in_season(day: date) -> bool:
    return SEASON[0] <= (day.month, day.day) <= SEASON[1]


def to_weather(rows: list[dict]) -> list[DayWeather]:
    out = []
    for r in rows:
        if r.get("et0") is None:
            continue  # a day without temperatures; prepare() asks for it if it matters
        out.append(DayWeather(date=r["date"], et0_mm=r["et0"], rain_mm=r.get("rain") or 0.0, pop_pct=r.get("pop"),
                              tmin_c=r.get("tmin"), tmax_c=r.get("tmax"), snow_cm=r.get("snow")))
    return out


class LocalServices:
    def __init__(self, today: Callable[[], date] = date.today):
        self.today = today
        self.receipts: dict[str, dict] = {}  # Lost on restart. Replace with a database table.

    @property
    def source(self):
        return datasource.current()

    def covered(self, lat: float, lon: float) -> bool:
        return self.source.covered(lat, lon)

    def find_places(self, query: str) -> list[dict]:
        return self.source.places(query)

    def explorer_sections(self, lat: float, lon: float) -> dict[str, Callable[[], dict]]:
        """Section name -> function, so one failing provider does not stop the others."""
        explorer.today = self.today
        return {
            "soil": lambda: explorer.soil(lat, lon), "weather": lambda: explorer.weather(lat, lon, None, None),
            "forecast": lambda: explorer.forecast(lat, lon), "groundwater": lambda: explorer.groundwater(lat, lon, 15),
            "context": lambda: explorer.context(lat, lon), "climate": lambda: explorer.climate(lat, lon),
        }

    def data(self, variable: str, lat: float | None = None, lon: float | None = None, start: date | None = None,
             end: date | None = None, **params) -> dict:
        """Any variable from the unified data layer, with quality flags, provenance and the attempt trail."""
        return self.source.answer(variable, lat, lon, start, end, **params).as_dict()

    def data_sources(self, probe: bool = False) -> dict:
        hub = self.source.hub
        out = {"variables": hub.describe(), "health": hub.health()}
        if probe:
            out["probe"] = hub.probe()
        return out

    def season_status(self, lat: float, lon: float, crop: str | None) -> dict:
        """Effective temperature sum so far this year, and frost nights in the forecast."""
        from fieldwater.evapotranspiration import CROPS
        from fieldwater.season import effective_temperature_sum, frost_nights, thermal_growing_season_start
        today = self.today()
        jan1 = date(today.year, 1, 1)
        past = to_weather(self.source.daily(lat, lon, jan1, today - timedelta(days=1))["days"]) if today > jan1 else []
        ahead = self.source.forecast(lat, lon, today, 7)
        damage = CROPS[crop].frost_damage_c if crop else -1.0
        begin = thermal_growing_season_start(past)
        return {"effectiveTemperatureSumDegC": round(effective_temperature_sum(past)),
                "thermalGrowingSeasonStart": begin.isoformat() if begin else None,
                "frostNights": frost_nights(to_weather(ahead["days"]), damage), "frostDamageC": damage,
                "sample": self.source.mode == "sample"}

    def engine_soil(self, config: FieldConfig) -> SoilProfile:
        if config.soil.soilClass:
            sc = soil_class(config.soil.soilClass)  # advisor.prepare applies it; this is only the fallback
        else:
            found = self.source.soil(config.location.lat, config.location.lon)["soilClass"]
            if not found and not config.soil.availableWater:
                raise NeedsInput([{"field": "soil.soilClass", "message":
                                   "Which soil texture class does the field's soil test report give (for example "
                                   "fine fine sand, silt or clay)?"}])
            sc = soil_class(found or "moraine")
        return SoilProfile(awc_mm_per_mm=sc.awc_mm_per_mm, root_depth_mm=sc.max_root_mm,
                           field_capacity_pct=sc.fc_pct, hydrologic_group=sc.hydrologic_group)

    def prepare_field(self, config: FieldConfig, events: list, options: Options) -> Prepared:
        loc, today = config.location, self.today()
        if not self.covered(loc.lat, loc.lon):
            raise Refused("This location is outside Finland, the covered region.")
        if not in_season(today):
            raise Refused("Irrigation advice runs from 15 April to 15 October, while crops are in the field.")
        if config.expectedEndDate and today > config.expectedEndDate:
            raise Refused("The crop's expected end date has passed.")
        first = max(today - timedelta(days=HISTORY_DAYS), config.plantingDate - timedelta(days=7))
        anchors = [e.date for e in events if e.kind in ("wetted", "soil_moisture") and e.date < today]
        if anchors and max(anchors) < today - timedelta(days=HISTORY_DAYS):
            raise NeedsInput([{"field": "events", "message":
                               f"The last soil-water record is older than {HISTORY_DAYS} days. Add a more recent one."}])
        if anchors:
            first = min(first, min(anchors))
        history = self.source.daily(loc.lat, loc.lon, first, today - timedelta(days=1))["days"]
        ahead = self.source.forecast(loc.lat, loc.lon, today, options.horizonDays)["days"]
        log.debug("prepare_field history=%d forecast=%d", len(history), len(ahead))
        return prepare(config, events, self.engine_soil(config), to_weather(history), to_weather(ahead), today, options)

    def issue_receipt(self, inputs: dict, result: dict) -> str:
        src = self.source
        if src.mode == "sample":
            sources = [datasource.sample_provenance("Sample soil and weather")]
        else:  # the weather chain as configured: national first, European fallback and gap fill
            sources = [{"source": c.provider, "dataset": c.label, "license": c.licence, "tier": c.tier.name.lower()}
                       for v in ("weather.daily", "weather.forecast", "soil.class")
                       for c in src.hub.capabilities(v) if c.tier.name != "SAMPLE"]
        receipt = receipts.seal(inputs, result, sources, METHODS)
        self.receipts[receipt["body"]["id"]] = receipt
        return receipt["body"]["id"]

    def get_receipt(self, receipt_id: str) -> dict | None:
        return self.receipts.get(receipt_id)

    def receipt_intact(self, receipt: dict) -> bool:
        return receipts.intact(receipt)
