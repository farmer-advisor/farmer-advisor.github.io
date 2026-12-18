"""Where data comes from. One object answers every question the API and the agent tools ask.

FIELD_DATA=sample (default)  synthetic Finnish data, works offline
FIELD_DATA=live              FMI weather and forecast, MML place search (with MML_API_KEY),
                             GTK soil map; sections without a live adapter yet fall back to sample
                             data and say so in a warning
FIELD_EU=1 (with live)       add the European sources as fallbacks and gap fillers: ERA5-Land
                             history (needs CDSAPI_KEY), ECMWF open-data forecast (needs eccodes),
                             SoilGrids soil, and ERA5-Land climate normals. National data stays first.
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


class LiveEuSource(LiveSource):
    """Finnish providers first; European sources fill gaps and stand in when a national one fails.

    Analogy: the Finnish services are the local doctor, the European ones the regional hospital.
    You see the local doctor first, and the hospital takes over when the clinic is closed.
    """
    eu = True

    def __init__(self, eu_data=None):
        from data_sources.eu.source import EuData
        self.eu_data = eu_data or EuData()

    @staticmethod
    def _fallback(code: str, what: str, exc: Exception) -> dict:
        log.warning("%s fell back to European data: %s", what, exc)
        return {"code": code, "message": f"{what} unavailable from the national source, using European data instead."}

    def daily(self, lat: float, lon: float, start: date, end: date) -> dict:
        try:
            out = super().daily(lat, lon, start, end)
        except ProviderError as exc:
            eu = self.eu_data.daily(lat, lon, start, end)  # raises if this fails too
            return {"station": {"network": "ERA5-Land", "id": f"{lat:.1f},{lon:.1f}", "name": "ERA5-Land grid cell",
                                "lat": round(lat, 1), "lon": round(lon, 1), "distanceKm": None},
                    "days": eu["days"], "provenance": eu["provenance"],
                    "warnings": [self._fallback("eu_daily", "Station weather", exc)] + eu["warnings"]}
        # Fill days the station missed (no rain or no temperature) from ERA5-Land, and say so.
        gaps = [r for r in out["days"] if r.get("rain") is None or r.get("tmax") is None]
        if gaps:
            try:
                eu = {r["date"]: r for r in self.eu_data.daily(lat, lon, gaps[0]["date"], gaps[-1]["date"])["days"]}
                filled = 0
                for r in gaps:
                    e = eu.get(r["date"])
                    if e:
                        for k in ("tmax", "tmin", "tmean", "rain", "et0"):
                            if r.get(k) is None and e.get(k) is not None:
                                r[k] = e[k]
                        filled += 1
                if filled:
                    out["warnings"] = out["warnings"] + [{"code": "eu_gap_fill", "message":
                                                          f"{filled} day(s) filled from ERA5-Land."}]
                    out["provenance"] = out["provenance"] + self.eu_data.daily(
                        lat, lon, gaps[0]["date"], gaps[-1]["date"])["provenance"]
            except ProviderError as exc:
                log.info("ERA5-Land gap fill skipped: %s", exc)
        return out

    def forecast(self, lat: float, lon: float, today: date, n: int = 7) -> dict:
        try:
            return super().forecast(lat, lon, today, n)
        except ProviderError as exc:
            eu = self.eu_data.forecast(lat, lon, today, n)
            return {**eu, "warnings": [self._fallback("eu_forecast", "The FMI forecast", exc)] + eu["warnings"]}

    def soil(self, lat: float, lon: float) -> dict:
        national = super().soil(lat, lon)
        if national["soilClass"]:
            return national
        try:
            eu = self.eu_data.soil(lat, lon)
        except ProviderError as exc:
            log.info("SoilGrids fallback failed too: %s", exc)
            return national
        return {**eu, "warnings": national["warnings"] + eu["warnings"]}

    def climate(self, lat: float, lon: float, today: date) -> dict:
        return self.eu_data.climate(lat, lon, today)

    def context(self, lat: float, lon: float, today: date) -> dict:
        return self.eu_data.context(lat, lon, today)


def from_env() -> SampleSource:
    mode = os.getenv("FIELD_DATA", "sample")
    if mode not in ("sample", "live"):
        raise ValueError(f"FIELD_DATA must be 'sample' or 'live', not '{mode}'")
    eu = mode == "live" and os.getenv("FIELD_EU") == "1"
    log.info("data source: %s%s", mode, " + European fallbacks" if eu else "")
    if eu:
        return LiveEuSource()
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
