"""Where data comes from. One object answers every question the API and the agent tools ask.

FIELD_DATA=sample (default)  synthetic Finnish data, works offline
FIELD_DATA=live              FMI weather and forecast, MML place search (with MML_API_KEY),
                             GTK soil map; sections without a live adapter yet fall back to sample
                             data and say so in a warning
"""
from __future__ import annotations

import logging
import os
from datetime import date, datetime, timezone

from fieldwater.soils import SOIL_CLASSES
from data_sources.fi import fmi, gtk, mml, places, region, synthetic
from data_sources.fi.http import ProviderError

log = logging.getLogger("datasource")
SAMPLE_WARNING = {"code": "sample", "message": "Synthetic sample data, not measurements."}


def sample_provenance(dataset: str) -> dict:
    return {"source": "sample", "dataset": dataset, "url": None, "license": "Synthetic sample data",
            "attribution": "Synthetic sample data", "retrievedAt": datetime.now(timezone.utc).isoformat(),
            "cache": {"hit": False, "ageSeconds": 0}, "notes": []}


class SampleSource:
    mode = "sample"

    def covered(self, lat: float, lon: float) -> bool:
        return region.covered(lat, lon)

    def places(self, query: str) -> list[dict]:
        return places.find(query)

    def stations(self) -> list[dict]:
        return synthetic.stations()

    def daily(self, lat: float, lon: float, start: date, end: date) -> dict:
        near = min(synthetic.stations(), key=lambda s: fmi._distance_km(lat, lon, s["lat"], s["lon"]))
        km = round(fmi._distance_km(lat, lon, near["lat"], near["lon"]), 1)
        return {"station": {**near, "distanceKm": km}, "days": synthetic.days(start, end, lat, lon),
                "provenance": [sample_provenance("Sample daily weather")], "warnings": [SAMPLE_WARNING]}

    def forecast(self, lat: float, lon: float, today: date, n: int = 7) -> dict:
        from datetime import timedelta
        return {"days": synthetic.days(today, today + timedelta(days=n - 1), lat, lon),
                "provenance": [sample_provenance("Sample forecast")], "warnings": [SAMPLE_WARNING]}

    def soil(self, lat: float, lon: float) -> dict:
        return {"soilClass": synthetic.SOIL_CLASS, "basis": "Synthetic sample soil",
                "provenance": [sample_provenance("Sample soil")], "warnings": [SAMPLE_WARNING]}


class LiveSource(SampleSource):
    """Real Finnish providers. Each method says in its warnings when it had to fall back."""
    mode = "live"

    def places(self, query: str) -> list[dict]:
        try:
            return mml.search(query)
        except ProviderError as exc:
            log.warning("place search fell back to the offline list: %s", exc)
            return places.find(query)

    def stations(self) -> list[dict]:
        return []  # FMI stations are found per request, nearest first

    def daily(self, lat: float, lon: float, start: date, end: date) -> dict:
        obs = fmi.daily_observations(lat, lon, start, end)
        fmi.add_et0(obs["days"], lat, lon)
        return {"station": obs["station"], "days": obs["days"],
                "provenance": [fmi.provenance("Daily weather observations")],
                "warnings": [{"code": "et0_estimated", "message":
                              "Reference ET uses FAO-56's method for missing radiation, humidity and wind."}]}

    def forecast(self, lat: float, lon: float, today: date, n: int = 7) -> dict:
        rows = [r for r in fmi.point_forecast(lat, lon, n + 1) if r["date"] >= today][:n]
        fmi.add_et0(rows, lat, lon)
        return {"days": rows, "provenance": [fmi.provenance("Point forecast")],
                "warnings": [{"code": "pop_estimated", "message": "Chance of rain is estimated from wet hours."}]}

    def soil(self, lat: float, lon: float) -> dict:
        try:
            hit = gtk.soil_at(lat, lon)
        except ProviderError as exc:
            log.warning("GTK soil lookup failed: %s", exc)
            return {"soilClass": None, "basis": "Soil map unavailable", "provenance": [],
                    "warnings": [{"code": "soil_unavailable", "message":
                                  "The soil map could not be read. Ask the grower for the soil test class."}]}
        return {"soilClass": hit["soilClass"], "basis": f"GTK soil map: {hit['gtkName']}",
                "provenance": [{"source": "GTK", "dataset": "Soil map (maaperäkartta)", "license": "CC BY 4.0",
                                "attribution": "Geological Survey of Finland", "url": gtk.WFS,
                                "retrievedAt": datetime.now(timezone.utc).isoformat(),
                                "cache": {"hit": False, "ageSeconds": 0}, "notes": []}],
                "warnings": [{"code": "soil_map_coarse", "message":
                              "The soil map describes the subsoil roughly. The farm's soil test class is better."}]}


def from_env() -> SampleSource:
    mode = os.getenv("FIELD_DATA", "sample")
    if mode not in ("sample", "live"):
        raise ValueError(f"FIELD_DATA must be 'sample' or 'live', not '{mode}'")
    log.info("data source: %s", mode)
    return LiveSource() if mode == "live" else SampleSource()


def soil_class_names() -> list[dict]:
    return [{"id": s.id, "label": s.label, "nameFi": s.name_fi, "code": s.code_fi,
             "awcMmPerM": round(s.awc_mm_per_mm * 1000)} for s in SOIL_CLASSES.values()]


_current: SampleSource | None = None


def current() -> SampleSource:
    """The data source the running app uses. Tests may replace it with use()."""
    global _current
    if _current is None:
        _current = from_env()
    return _current


def use(source: SampleSource) -> None:
    global _current
    _current = source
