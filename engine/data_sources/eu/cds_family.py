"""Copernicus data stores that speak the same `cdsapi` protocol: CAMS (atmosphere), C3S seasonal
forecasts (climate) and CEMS GloFAS (early warning).

Analogy: three post offices run by one company. The counter (cdsapi.retrieve), the form and the
waiting line are identical; only the address and what you post differ. One helper does the
queueing, each product only fills in the form and reads the parcel.

Accounts: one ECMWF login works for all three, but each store needs its own key and its own
licence acceptance on the dataset page:
  CAMS ADS   ADSAPI_KEY   https://ads.atmosphere.copernicus.eu/api
  C3S CDS    CDSAPI_KEY   https://cds.climate.copernicus.eu/api
  CEMS EWDS  EWDSAPI_KEY  https://ewds.climate.copernicus.eu/api
Decoding NetCDF needs xarray and netCDF4 (pip install xarray netCDF4).
"""
from __future__ import annotations

import calendar
import os
import tempfile
from datetime import date, datetime
from typing import Any, Callable

from ._http import MissingDependency, ProviderError, env, log
from .models import Provenance, SourceResult

STORES = {
    "ads": ("https://ads.atmosphere.copernicus.eu/api", "ADSAPI_KEY"),
    "cds": ("https://cds.climate.copernicus.eu/api", "CDSAPI_KEY"),
    "ewds": ("https://ewds.climate.copernicus.eu/api", "EWDSAPI_KEY"),
}


class StoreClient:
    """cdsapi wrapper: picks the store's URL and key, turns cdsapi's bare Exceptions into errors."""

    def __init__(self, store: str, client: Any = None):
        self.store = store
        self.url, self.key_env = STORES[store]
        self._client = client

    def client(self):
        if self._client is not None:
            return self._client
        key = env(self.key_env)
        if not key:
            raise ProviderError(self.store, f"{self.store}: set {self.key_env} (your key from {self.url.rsplit('/', 1)[0]}"
                                f"/how-to-api) and accept the dataset licence on its page")
        try:
            import cdsapi  # type: ignore
        except ImportError as e:
            raise MissingDependency(self.store, "cdsapi", f"download from {self.url}") from e
        self._client = cdsapi.Client(url=self.url, key=key, quiet=True)
        return self._client

    def retrieve(self, dataset: str, request: dict, suffix: str) -> bytes:
        log.debug("%s: retrieve %s %s", self.store, dataset, request)
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, f"out{suffix}")
            try:
                self.client().retrieve(dataset, request, target)
            except ProviderError:
                raise
            except Exception as e:
                msg = str(e)
                hint = " Accept the licence on the dataset page." if "licen" in msg.lower() else ""
                raise ProviderError(self.store, f"{self.store}: {dataset} failed: {msg[:300]}{hint}") from e
            with open(target, "rb") as f:
                return f.read()


def _xarray():
    try:
        import xarray  # type: ignore
        return xarray
    except ImportError as e:
        raise MissingDependency("cds", "xarray netCDF4", "read NetCDF from the Copernicus stores") from e


# ==== CAMS solar radiation time series =========================================================
CAMS_RAD = "cams-solar-radiation-timeseries"


def parse_cams_radiation_csv(text: str) -> list[dict[str, Any]]:
    """CAMS radiation CSV (semicolon, '#' header lines, Wh/m2 per step) -> daily MJ/m2 rows.

    The last header line names the columns ("# Observation period;TOA;Clear sky GHI;...;GHI;...").
    """
    header, rows = None, []
    for line in text.splitlines():
        if line.startswith("#"):
            if ";" in line and "GHI" in line:
                header = [h.strip() for h in line.lstrip("# ").split(";")]
            continue
        if not line.strip():
            continue
        if header is None:
            raise ProviderError("cams", "cams: CSV has no column header line")
        rec = dict(zip(header, line.split(";")))
        period = rec.get("Observation period", "")
        start = period.split("/")[0]
        try:
            day = datetime.fromisoformat(start.replace("Z", "+00:00")[:19]).date()
            ghi = float(rec["GHI"])
            clear = float(rec.get("Clear sky GHI") or "nan")
        except (KeyError, ValueError) as e:
            raise ProviderError("cams", f"cams: bad row {line[:80]!r}: {e}") from e
        rows.append({"date": day, "ghi_mj_m2": round(ghi * 0.0036, 3),
                     "clear_sky_mj_m2": None if clear != clear else round(clear * 0.0036, 3),
                     "reliability": float(rec["Reliability"]) if rec.get("Reliability") not in (None, "") else None})
    return rows


class CamsRadiation:
    """Daily global radiation at the field, from satellite (CAMS / Heliosat-4).

    Coverage is the Meteosat disk, roughly up to 65 N: southern and central Finland are covered
    at low sun angles, Lapland is not. Use FMI or ERA5-Land radiation north of that.
    """
    MAX_LAT = 65.0

    def __init__(self, store: StoreClient | None = None):
        self.store = store or StoreClient("ads")

    def request(self, lat: float, lon: float, start: date, end: date, altitude_m: float | None = None) -> dict:
        return {"sky_type": "observed_cloud", "location": {"latitude": round(lat, 4), "longitude": round(lon, 4)},
                "altitude": str(altitude_m) if altitude_m is not None else "-999.",
                "date": f"{start.isoformat()}/{end.isoformat()}", "time_step": "1day",
                "time_reference": "universal_time", "format": "csv"}

    def daily(self, lat: float, lon: float, start: date, end: date) -> SourceResult:
        if lat > self.MAX_LAT:
            return SourceResult(error={"source": "cams", "message": f"cams: {lat:.2f} N is north of the CAMS radiation "
                                       f"coverage ({self.MAX_LAT} N)", "status": None, "retryable": False})
        try:
            text = self.store.retrieve(CAMS_RAD, self.request(lat, lon, start, end), ".csv").decode("utf-8")
            rows = parse_cams_radiation_csv(text)
            return SourceResult(data=[{**r, "date": r["date"].isoformat()} for r in rows], provenance=[Provenance(
                source="cams", dataset="CAMS solar radiation time series (Heliosat-4)", url=f"{self.store.url}/{CAMS_RAD}",
                license="Copernicus licence (free and open)",
                attribution=f"Generated using Copernicus Atmosphere Monitoring Service information {date.today().year}",
                notes=["Wh/m2 x 0.0036 -> MJ/m2", "UTC days", "Low sun angles in Finland reduce accuracy in winter"])])
        except ProviderError as e:
            return SourceResult(error=e.to_error())


# ==== C3S seasonal forecast anomalies ==========================================================
C3S_SEASONAL = "seasonal-postprocessed-single-levels"
SEASONAL_VARS = {"2m_temperature_anomaly": "t2a", "total_precipitation_anomalous_rate_of_accumulation": "tpara"}


def month_seconds(year: int, month: int) -> int:
    return calendar.monthrange(year, month)[1] * 86400


class SeasonalOutlook:
    """Monthly ensemble-mean anomalies (vs 1993-2016 hindcasts) for the next 1-6 months.

    Tells a grower whether the coming months look warmer or wetter than usual; it is a tendency,
    not a forecast for a given day.
    """

    def __init__(self, store: StoreClient | None = None, reader: Callable[[bytes, float, float], dict] | None = None):
        self.store = store or StoreClient("cds")
        self.reader = reader or self._read_netcdf

    def request(self, lat: float, lon: float, issued: date, centre: str = "ecmwf", system: str = "51") -> dict:
        return {"originating_centre": centre, "system": system, "variable": list(SEASONAL_VARS),
                "product_type": ["ensemble_mean"], "year": [str(issued.year)], "month": [f"{issued.month:02d}"],
                "leadtime_month": [str(i) for i in range(1, 7)], "data_format": "netcdf",
                "area": [round(lat + 1, 2), round(lon - 1, 2), round(lat - 1, 2), round(lon + 1, 2)]}

    @staticmethod
    def _read_netcdf(blob: bytes, lat: float, lon: float) -> dict:
        xr = _xarray()
        with tempfile.NamedTemporaryFile(suffix=".nc") as f:
            f.write(blob)
            f.flush()
            ds = xr.open_dataset(f.name)
            pt = ds.sel(latitude=lat, longitude=lon, method="nearest")
            lead = "forecastMonth" if "forecastMonth" in pt.dims else next(d for d in pt.dims if "month" in d.lower())
            out = {}
            for short in SEASONAL_VARS.values():
                if short in pt:
                    v = pt[short]
                    v = v.squeeze()
                    out[short] = [float(x) for x in v.values.reshape(-1)][: pt.sizes[lead]]
            return out

    def outlook(self, lat: float, lon: float, issued: date | None = None) -> SourceResult:
        issued = issued or date.today().replace(day=1)
        try:
            blob = self.store.retrieve(C3S_SEASONAL, self.request(lat, lon, issued), ".nc")
            vals = self.reader(blob, lat, lon)
            months = []
            for i in range(6):
                y, m = divmod(issued.month - 1 + i, 12)
                y, m = issued.year + y, m + 1
                t = vals.get("t2a", [None] * 6)
                p = vals.get("tpara", [None] * 6)
                months.append({"year": y, "month": m,
                               "tempAnomalyC": None if i >= len(t) or t[i] is None else round(t[i], 2),
                               "precipAnomalyMm": None if i >= len(p) or p[i] is None
                               else round(p[i] * month_seconds(y, m) * 1000, 1)})
            return SourceResult(data={"issued": issued.isoformat(), "months": months}, provenance=[Provenance(
                source="c3s_seasonal", dataset="C3S seasonal forecast anomalies (ECMWF SEAS5, ensemble mean)",
                url=f"{self.store.url}/{C3S_SEASONAL}", license="CC-BY 4.0",
                attribution=f"Contains modified Copernicus Climate Change Service information {date.today().year}",
                notes=["Anomaly vs 1993-2016 hindcast", "precip rate m/s x seconds in month x 1000 -> mm",
                       "Nearest 1 deg grid point; a regional tendency only"])])
        except ProviderError as e:
            return SourceResult(error=e.to_error())


# ==== CEMS GloFAS river discharge forecast =====================================================
GLOFAS = "cems-glofas-forecast"


class GlofasDischarge:
    """GloFAS daily river discharge forecast (m3/s) at the grid cell nearest a point.

    For Finnish fields next to rivers. SYKE's national flood forecasts are more detailed; this is
    the EU fallback and the long-range (30 day) view.
    """

    def __init__(self, store: StoreClient | None = None, reader: Callable[[bytes, float, float], list] | None = None):
        self.store = store or StoreClient("ewds")
        self.reader = reader or self._read

    def request(self, lat: float, lon: float, issued: date, days: int = 10) -> dict:
        return {"system_version": ["operational"], "hydrological_model": ["lisflood"],
                "product_type": ["control_forecast"], "variable": "river_discharge_in_the_last_24_hours",
                "year": [str(issued.year)], "month": [f"{issued.month:02d}"], "day": [f"{issued.day:02d}"],
                "leadtime_hour": [str(24 * i) for i in range(1, days + 1)], "data_format": "netcdf",
                "area": [round(lat + 0.1, 3), round(lon - 0.1, 3), round(lat - 0.1, 3), round(lon + 0.1, 3)]}

    @staticmethod
    def _read(blob: bytes, lat: float, lon: float) -> list:
        xr = _xarray()
        with tempfile.NamedTemporaryFile(suffix=".nc") as f:
            f.write(blob)
            f.flush()
            ds = xr.open_dataset(f.name)
            var = "dis24" if "dis24" in ds else list(ds.data_vars)[0]
            pt = ds[var].sel(latitude=lat, longitude=lon, method="nearest").squeeze()
            return [float(x) for x in pt.values.reshape(-1)]

    def forecast(self, lat: float, lon: float, issued: date | None = None, days: int = 10) -> SourceResult:
        issued = issued or date.today()
        try:
            values = self.reader(self.store.retrieve(GLOFAS, self.request(lat, lon, issued, days), ".nc"), lat, lon)
            return SourceResult(data={"issued": issued.isoformat(), "dischargeM3s": [round(v, 2) for v in values]},
                                provenance=[Provenance(source="glofas", dataset="GloFAS river discharge forecast (control)",
                                                       url=f"{self.store.url}/{GLOFAS}", license="CC-BY 4.0",
                                                       attribution="Copernicus Emergency Management Service, GloFAS",
                                                       notes=["Nearest 0.05 deg river cell; check it is the field's river"])])
        except ProviderError as e:
            return SourceResult(error=e.to_error())
