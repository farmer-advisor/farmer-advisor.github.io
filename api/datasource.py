"""Where data comes from. One object answers every question the API and the agent tools ask.

Every source class is a thin face on the unified data layer (engine/data_sources/hub): a registry of all
Finnish and European providers with priority and fallback chains, gap filling, caching, rate limits, circuit
breakers, health checks and provenance on every value.

FIELD_DATA=sample (default)  synthetic Finnish data, works offline, never calls a provider
FIELD_DATA=live              national providers first (FMI, GTK, MML, Syke, Ruokavirasto, Traficom, Luke,
                             Statistics Finland), European ones (ERA5-Land, ECMWF, SoilGrids, LUCAS, AGRI4CAST,
                             Sentinel-2, Eurostat) as fallback and gap fill. Sources without credentials are skipped.
FIELD_EU=0 (with live)       switch the European tier off
FIELD_CACHE_DIR=/path        keep the answer cache on disk between restarts
FIELD_DEBUG=1                log every provider attempt, with tracebacks in the attempt trail
"""
from __future__ import annotations

import logging
import os
from datetime import date, timedelta
from typing import Any, Optional

from data_sources.fi import region, synthetic
from data_sources.fi.http import ProviderError
from data_sources.hub import Answer, DataHub, Query, default_hub
from data_sources.hub.adapters_sample import SAMPLE_WARNING, sample_provenance  # noqa: F401  (re-exported)
from fieldwater.soils import SOIL_CLASSES

log = logging.getLogger("datasource")


def _national_connector(name: str, factory):
    """Share connector instances with the national routes (and their test fixtures)."""
    import national  # api module; imported late to avoid a cycle
    return national.connector(name, factory)


def summary(ans: Answer) -> dict:
    """Quality and trail of an answer, small enough to put in every API response."""
    return {**ans.quality(), "attempts": [a.as_dict() for a in ans.attempts]}


class HubSource:
    """Asks the hub and returns the dict shapes the explorer, services and agent tools already use."""
    mode = "sample"
    eu = False

    def __init__(self, hub: Optional[DataHub] = None, **hub_kw: Any):
        self.hub = hub or default_hub(self.mode, self.eu, connector=_national_connector, **hub_kw)

    # -- generic -------------------------------------------------------------------------------
    def answer(self, variable: str, lat: float | None = None, lon: float | None = None, start: date | None = None,
               end: date | None = None, **params: Any) -> Answer:
        return self.hub.get(variable, lat, lon, start, end, **params)

    @staticmethod
    def hub_query(variable: str, lat: float | None = None, lon: float | None = None, start: date | None = None,
                  end: date | None = None, **params: Any) -> Query:
        return Query.make(variable, lat, lon, start, end, **params)

    def _required(self, ans: Answer, what: str) -> Answer:
        if not ans.ok:
            errors = "; ".join(f"{e['provider']}: {e['message']}" for e in ans.errors()) or "no source available"
            raise ProviderError("hub", f"{what} unavailable ({errors})")
        return ans

    # -- the questions the app asks -----------------------------------------------------------
    def covered(self, lat: float, lon: float) -> bool:
        return region.covered(lat, lon)

    def places(self, query: str) -> list[dict]:
        ans = self.answer("place.search", text=query)
        return ans.data or []

    def stations(self) -> list[dict]:
        return synthetic.stations() if self.mode == "sample" else []  # live: FMI stations are found per request

    def daily(self, lat: float, lon: float, start: date, end: date) -> dict:
        ans = self._required(self.answer("weather.daily", lat, lon, start, end), "Daily weather")
        return {"station": ans.meta.get("station"), "days": ans.data, "provenance": ans.provenance,
                "warnings": ans.warnings + self._flag_warnings(ans), "quality": summary(ans)}

    def forecast(self, lat: float, lon: float, today: date, n: int = 7) -> dict:
        ans = self._required(self.answer("weather.forecast", lat, lon, today, today + timedelta(days=n - 1)),
                             "The forecast")
        return {"days": ans.data, "provenance": ans.provenance, "warnings": ans.warnings + self._flag_warnings(ans),
                "quality": summary(ans)}

    def soil(self, lat: float, lon: float) -> dict:
        ans = self.answer("soil.class", lat, lon)
        if not ans.ok:
            return {"soilClass": None, "basis": "Soil map unavailable", "provenance": [], "quality": summary(ans),
                    "warnings": [{"code": "soil_unavailable", "message":
                                  "The soil map could not be read. Ask the grower for the soil test class."}]}
        return {**ans.data, "provenance": ans.provenance, "warnings": ans.warnings + self._flag_warnings(ans),
                "quality": summary(ans)}

    def climate(self, lat: float, lon: float, today: date) -> Answer:
        return self.answer("climate.monthly", lat, lon, today=today)

    @staticmethod
    def _flag_warnings(ans: Answer) -> list[dict]:
        out = []
        if "fallback" in ans.flags:
            failed = [a.provider for a in ans.attempts if a.outcome in ("error", "empty")]
            out.append({"code": "fallback", "message": f"Answered by {ans.provider}"
                        + (f" because {', '.join(failed)} failed." if failed else " because better sources were unavailable.")})
        if "stale_cache" in ans.flags:
            out.append({"code": "stale_cache", "message": "Every provider failed; showing the last copy we had."})
        return out


class SampleSource(HubSource):
    mode = "sample"


class LiveSource(HubSource):
    """National providers only (FIELD_EU=0)."""
    mode = "live"


class LiveEuSource(LiveSource):
    """Finnish providers first; European sources fill gaps and stand in when a national one fails.

    Analogy: the Finnish services are the local doctor, the European ones the regional hospital.
    You see the local doctor first, and the hospital takes over when the clinic is closed.
    """
    eu = True

    def __init__(self, eu_data=None, hub: Optional[DataHub] = None, **hub_kw: Any):
        super().__init__(hub, eu_data=eu_data, **hub_kw)

    def context(self, lat: float, lon: float, today: date) -> dict:
        return self.eu_data.context(lat, lon, today)


def from_env() -> HubSource:
    mode = os.getenv("FIELD_DATA", "sample")
    if mode not in ("sample", "live"):
        raise ValueError(f"FIELD_DATA must be 'sample' or 'live', not '{mode}'")
    eu = mode == "live" and os.getenv("FIELD_EU", "1") != "0"
    log.info("data source: %s%s", mode, " + European fallbacks" if eu else "")
    if eu:
        return LiveEuSource()
    return LiveSource() if mode == "live" else SampleSource()


def soil_class_names() -> list[dict]:
    return [{"id": s.id, "label": s.label, "nameFi": s.name_fi, "code": s.code_fi,
             "awcMmPerM": round(s.awc_mm_per_mm * 1000)} for s in SOIL_CLASSES.values()]


_current: HubSource | None = None


def current() -> HubSource:
    """The data source the running app uses. Tests may replace it with use()."""
    global _current
    if _current is None:
        _current = from_env()
    return _current


def use(source: HubSource) -> None:
    global _current
    _current = source
