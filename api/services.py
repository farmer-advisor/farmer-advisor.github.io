"""Everything the API and the agent tools need from the outside world, in one place.

Swap LocalServices for a class that uses real providers and a database. Nothing else has to change.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Callable

import explorer
import sample_data as sample
from fieldwater import receipts
from fieldwater.advisor import Prepared, prepare
from fieldwater.domain import FieldConfig, NeedsInput, Options, Refused

HISTORY_DAYS = 120
METHODS = ["FAO-56 Penman-Monteith", "FAO-56 root-zone balance", "Dynamic programming", "Monte Carlo"]


class LocalServices:
    def __init__(self, today: Callable[[], date] = date.today):
        self.today = today
        self.receipts: dict[str, dict] = {}  # Lost on restart. Replace with a database table.

    def covered(self, lat: float, lon: float) -> bool:
        return sample.covered(lat, lon)

    def find_places(self, query: str) -> list[dict]:
        return [{"label": n, "lat": a, "lon": b} for n, a, b in sample.PLACES if query.lower() in n.lower()]

    def explorer_sections(self, lat: float, lon: float) -> dict[str, Callable[[], dict]]:
        """Section name -> function, so one failing provider does not stop the others."""
        return {
            "soil": lambda: explorer.soil(lat, lon), "weather": lambda: explorer.weather(lat, lon, None, None),
            "forecast": lambda: explorer.forecast(lat, lon), "groundwater": lambda: explorer.groundwater(lat, lon, 15),
            "context": lambda: explorer.context(lat, lon), "climate": lambda: explorer.climate(lat, lon),
        }

    def prepare_field(self, config: FieldConfig, events: list, options: Options) -> Prepared:
        loc, today = config.location, self.today()
        if not self.covered(loc.lat, loc.lon):
            raise Refused("This location is outside the covered region.")
        first = today - timedelta(days=HISTORY_DAYS)
        anchors = [e.date for e in events if e.kind in ("wetted", "soil_moisture") and e.date < today]
        if anchors and max(anchors) < first:
            raise NeedsInput([{"field": "events", "message":
                               f"The last soil-water record is older than {HISTORY_DAYS} days. Add a more recent one."}])
        return prepare(config, events, sample.engine_soil(loc.lat, loc.lon),
                       sample.engine_weather(first, today - timedelta(days=1), loc.lat, loc.lon),
                       sample.engine_weather(today, today + timedelta(days=6), loc.lat, loc.lon), today, options)

    def issue_receipt(self, inputs: dict, result: dict) -> str:
        receipt = receipts.seal(inputs, result, [sample.provenance("Sample soil and weather")], METHODS)
        self.receipts[receipt["body"]["id"]] = receipt
        return receipt["body"]["id"]

    def get_receipt(self, receipt_id: str) -> dict | None:
        return self.receipts.get(receipt_id)

    def receipt_intact(self, receipt: dict) -> bool:
        return receipts.intact(receipt)
