"""Open-Meteo: a no-key JSON front door to ECMWF, ERA5 and ERA5-Land, used as the last fallback.

Analogy: ERA5-Land through the Climate Data Store is the archive's reading room (complete, but you
fill in a request slip and wait); Open-Meteo is the photocopy desk at the entrance (instant, a few
variables, fair-use limits). The app uses it when FMI and the CDS route both fail, and for the
elevation of a field (Copernicus DEM GLO-90).

Terms: data CC BY 4.0 with "Weather data by Open-Meteo.com"; the free API is for non-commercial
use with a daily request cap. A commercial deployment needs an Open-Meteo API key
(set OPENMETEO_API_KEY; the customer endpoints are then used).
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any

from ._http import HttpClient, ProviderError, env, log
from .models import DailyMet, Provenance, SourceResult

SOURCE = "openmeteo"
FREE = {"forecast": "https://api.open-meteo.com/v1/forecast",
        "archive": "https://archive-api.open-meteo.com/v1/archive",
        "elevation": "https://api.open-meteo.com/v1/elevation"}
CUSTOMER = {k: v.replace("https://", "https://customer-") for k, v in FREE.items()}

DAILY_VARS = ["temperature_2m_max", "temperature_2m_min", "temperature_2m_mean", "precipitation_sum",
              "shortwave_radiation_sum", "wind_speed_10m_mean", "et0_fao_evapotranspiration"]
FORECAST_EXTRA = ["precipitation_probability_max"]
LICENCE = "CC BY 4.0 (free API non-commercial only)"
ATTRIBUTION = "Weather data by Open-Meteo.com"


def parse_daily(payload: dict) -> tuple[list[DailyMet], dict[date, float]]:
    """Open-Meteo daily block -> DailyMet list (metric) and chance of rain by day.

    Units are checked, not assumed: a payload in other units raises, so a silent km/h never
    becomes m/s in the water balance.
    """
    if payload.get("error"):
        raise ProviderError(SOURCE, f"openmeteo: {payload.get('reason', 'error')}")
    daily, units = payload.get("daily"), payload.get("daily_units", {})
    if not daily or "time" not in daily:
        raise ProviderError(SOURCE, "openmeteo: response has no daily block")
    expected = {"temperature_2m_max": "°C", "precipitation_sum": "mm", "shortwave_radiation_sum": "MJ/m²",
                "wind_speed_10m_mean": "m/s", "et0_fao_evapotranspiration": "mm"}
    for k, u in expected.items():
        if k in units and units[k] != u:
            raise ProviderError(SOURCE, f"openmeteo: {k} came in {units[k]!r}, expected {u!r}")

    def col(k: str) -> list[Any]:
        return daily.get(k) or [None] * len(daily["time"])

    out, pop = [], {}
    for i, t in enumerate(daily["time"]):
        d = date.fromisoformat(t[:10])
        out.append(DailyMet(date=d, tmax_c=col("temperature_2m_max")[i], tmin_c=col("temperature_2m_min")[i],
                            tmean_c=col("temperature_2m_mean")[i], rain_mm=col("precipitation_sum")[i],
                            rs_mj_m2=col("shortwave_radiation_sum")[i], wind10_ms=col("wind_speed_10m_mean")[i],
                            et0_mm=col("et0_fao_evapotranspiration")[i],
                            et0_method="provider" if col("et0_fao_evapotranspiration")[i] is not None else None))
        p = col("precipitation_probability_max")[i]
        if p is not None:
            pop[d] = float(p)
    return out, pop


class OpenMeteoClient:
    def __init__(self, http: HttpClient | None = None, api_key: str | None = None):
        self.http = http or HttpClient(SOURCE, timeout=30)
        self.key = api_key or env("OPENMETEO_API_KEY")
        self.urls = CUSTOMER if self.key else FREE

    def _params(self, lat: float, lon: float, **kw) -> dict[str, Any]:
        p = {"latitude": round(lat, 4), "longitude": round(lon, 4), "timezone": "Europe/Helsinki",
             "wind_speed_unit": "ms", **kw}
        if self.key:
            p["apikey"] = self.key
        return p

    def _prov(self, kind: str, model: str, notes: list[str]) -> Provenance:
        return Provenance(source=SOURCE, dataset=f"Open-Meteo {kind} ({model})", url=FREE[kind],
                          license=LICENCE, attribution=ATTRIBUTION, notes=notes)

    def history(self, lat: float, lon: float, start: date, end: date, model: str = "era5_land") -> SourceResult:
        """Daily history from ERA5-Land (default) or 'era5', 'ecmwf_ifs' through the archive API."""
        try:
            payload = self.http.get_json(self.urls["archive"], params=self._params(
                lat, lon, start_date=start.isoformat(), end_date=end.isoformat(), daily=",".join(DAILY_VARS),
                models=model))
            days, _ = parse_daily(payload)
            return SourceResult(data=[d.model_dump(mode="json") for d in days], provenance=[self._prov(
                "archive", model, ["Europe/Helsinki days", "ET0 is Open-Meteo's FAO-56 value",
                                   f"grid elevation {payload.get('elevation')} m"])])
        except ProviderError as e:
            return SourceResult(error=e.to_error())

    def forecast(self, lat: float, lon: float, days: int = 7, model: str = "ecmwf_ifs025") -> SourceResult:
        """Daily forecast from the ECMWF IFS 0.25 deg run (default), with chance of rain where offered."""
        try:
            payload = self.http.get_json(self.urls["forecast"], params=self._params(
                lat, lon, forecast_days=min(max(days, 1), 16), daily=",".join(DAILY_VARS + FORECAST_EXTRA),
                models=model))
            met, pop = parse_daily(payload)
            rows = []
            for d in met:
                row = d.model_dump(mode="json")
                row["pop_pct"] = pop.get(d.date)
                rows.append(row)
            warnings = [] if pop else ["This model gives no chance of rain."]
            return SourceResult(data=rows, warnings=warnings, provenance=[self._prov(
                "forecast", model, ["Europe/Helsinki days", f"issued {datetime.now():%Y-%m-%d %H:%M}"])])
        except ProviderError as e:
            return SourceResult(error=e.to_error())

    def elevation(self, lat: float, lon: float) -> SourceResult:
        """Ground elevation (m) from the Copernicus DEM GLO-90, for FAO-56 air pressure."""
        try:
            payload = self.http.get_json(self.urls["elevation"], params={"latitude": lat, "longitude": lon,
                                                                         **({"apikey": self.key} if self.key else {})})
            values = payload.get("elevation") or []
            if not values or values[0] is None:
                raise ProviderError(SOURCE, f"openmeteo: no elevation in {str(payload)[:120]}")
            log.debug("openmeteo: elevation %s m at %s,%s", values[0], lat, lon)
            return SourceResult(data={"elevationM": float(values[0])}, provenance=[Provenance(
                source=SOURCE, dataset="Copernicus DEM GLO-90 via Open-Meteo", url=FREE["elevation"],
                license=LICENCE, attribution=f"{ATTRIBUTION}; Copernicus DEM (c) DLR/Airbus, ESA")])
        except ProviderError as e:
            return SourceResult(error=e.to_error())
