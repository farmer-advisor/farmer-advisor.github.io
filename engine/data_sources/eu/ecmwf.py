"""ECMWF: ERA5-Land history (Copernicus Climate Data Store) and IFS open-data forecasts.

Analogy: ERA5-Land is the field's diary (what the weather did, every hour since 1950, no gaps);
IFS open data is the weather forecaster's notebook for the next 10-15 days. Both are written in
SI units (kelvin, metres of water, joules), so this module is also the translator to the
engine's millimetres and megajoules.

ERA5-Land needs a free CDS account: put the key in CDSAPI_KEY (and optionally CDSAPI_URL) or in
~/.cdsapirc, accept the dataset licence once on its CDS page, and `pip install cdsapi`.
Open-data forecasts need no account; decoding GRIB2 needs `pip install eccodes`.
"""
from __future__ import annotations

import csv
import io
import json
import math
import os
import tempfile
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Iterable
from zoneinfo import ZoneInfo

from fieldwater.domain import DayWeather
from fieldwater.evapotranspiration import extraterrestrial_radiation, reference_et, wind_at_2m

from ._http import HttpClient, MissingDependency, ProviderError, env, log
from .models import DailyMet, Provenance, SourceResult

HELSINKI = ZoneInfo("Europe/Helsinki")
CDS_URL = "https://cds.climate.copernicus.eu/api"
ERA5_LAND_TS = "reanalysis-era5-land-timeseries"
ERA5_VARIABLES = ["2m_temperature", "2m_dewpoint_temperature", "total_precipitation",
                  "surface_solar_radiation_downwards", "10m_u_component_of_wind", "10m_v_component_of_wind",
                  "volumetric_soil_water_layer_1", "snow_depth"]
OPEN_DATA_ROOT = "https://data.ecmwf.int/forecasts"
OPEN_PARAMS = ["2t", "2d", "tp", "10u", "10v", "ssrd"]

# Short names (as in GRIB/NetCDF/CSV) and the long CDS names, mapped to one key each.
ALIASES = {
    "t2m": "t2m", "2m_temperature": "t2m", "2t": "t2m",
    "d2m": "d2m", "2m_dewpoint_temperature": "d2m", "2d": "d2m",
    "tp": "tp", "total_precipitation": "tp",
    "ssrd": "ssrd", "surface_solar_radiation_downwards": "ssrd",
    "u10": "u10", "10m_u_component_of_wind": "u10", "10u": "u10",
    "v10": "v10", "10m_v_component_of_wind": "v10", "10v": "v10",
    "swvl1": "swvl1", "volumetric_soil_water_layer_1": "swvl1",
    "sde": "sde", "snow_depth": "sde",
}
TIME_COLUMNS = ("valid_time", "time", "date", "datetime")


# ==== shared physics ==========================================================================
def svp_kpa(t_c: float) -> float:
    return 0.6108 * math.exp(17.27 * t_c / (t_c + 237.3))


def hargreaves_rs(tmax: float, tmin: float, lat: float, day: date, krs: float = 0.16) -> float:
    """FAO-56 eq. 50 fallback when radiation is missing. krs 0.16 for interior, 0.19 coastal."""
    return krs * math.sqrt(max(tmax - tmin, 0.0)) * extraterrestrial_radiation(lat, day.timetuple().tm_yday)


def daily_to_engine(days: Iterable[DailyMet], lat: float, elevation_m: float = 50.0,
                    pop_by_day: dict[date, float] | None = None) -> tuple[list[DayWeather], list[str]]:
    """DailyMet -> engine DayWeather, computing FAO-56 ET0 when the provider did not supply it.

    Days without temperature or rain are skipped and reported, never filled with guesses.
    """
    out, notes = [], []
    for d in days:
        if d.rain_mm is None or (d.et0_mm is None and (d.tmax_c is None or d.tmin_c is None)):
            notes.append(f"{d.date}: skipped, missing rain or temperature")
            continue
        et0 = d.et0_mm
        if et0 is None:
            rs = d.rs_mj_m2
            if rs is None:
                rs = hargreaves_rs(d.tmax_c, d.tmin_c, lat, d.date)
                notes.append(f"{d.date}: radiation estimated with Hargreaves (FAO-56 eq. 50)")
            ea = d.vapour_pressure_kpa
            if ea is not None:
                rhmax = min(100.0, 100 * ea / svp_kpa(d.tmin_c))
                rhmin = min(100.0, 100 * ea / svp_kpa(d.tmax_c))
            else:  # FAO-56: dewpoint ~ tmin when humidity is missing
                rhmax, rhmin = 100.0, min(100.0, 100 * svp_kpa(d.tmin_c) / svp_kpa(d.tmax_c))
            u2 = wind_at_2m(d.wind10_ms, 10) if d.wind10_ms is not None else 2.0
            tmax, tmin = max(d.tmax_c, d.tmin_c), min(d.tmax_c, d.tmin_c)
            et0 = reference_et(tmax=tmax, tmin=tmin, rhmax=rhmax, rhmin=rhmin, u2=u2, rs=rs,
                               lat=lat, elevation_m=elevation_m, day=d.date)
        out.append(DayWeather(date=d.date, et0_mm=round(et0, 2), rain_mm=round(d.rain_mm, 2),
                              pop_pct=(pop_by_day or {}).get(d.date)))
    return out, notes


# ==== hourly -> daily =========================================================================
def _is_accumulated(series: list[tuple[datetime, float]]) -> bool:
    """ERA5-Land tp/ssrd are accumulated since 00 UTC: rising through the day, dropping at 01 UTC.

    ASSUMPTION: if values never drop inside a UTC day and do drop between days, treat as
    accumulated. Hourly increments (already de-accumulated) fail the test and are summed.
    """
    by_day: dict[date, list[float]] = defaultdict(list)
    for t, v in sorted(series):
        by_day[(t - timedelta(hours=1)).date()].append(v)  # 01 UTC .. 00 UTC next day
    # Only days whose values change say anything: dry days (all zero) and constant drizzle do not.
    informative = [vals for vals in by_day.values() if len(vals) > 3 and max(vals) - min(vals) > 1e-12]
    if not informative:
        return False
    rising = sum(1 for vals in informative
                 if all(b >= a - 1e-12 for a, b in zip(vals, vals[1:])) and vals[-1] > vals[0])
    return rising >= 0.8 * len(informative)


def _deaccumulate(series: list[tuple[datetime, float]]) -> list[tuple[datetime, float]]:
    """Accumulated-since-00UTC -> hourly increments. The 00 UTC value closes the previous day."""
    out, prev = [], None
    for t, v in sorted(series):
        if prev is None or t.hour == 1:
            inc = v  # first hour after the reset
        else:
            inc = v - prev
        out.append((t, max(0.0, inc)))
        prev = v
    return out


def hourly_to_daily(rows: list[dict[str, Any]], tz: ZoneInfo = HELSINKI) -> list[DailyMet]:
    """Aggregate hourly ERA5-style rows (UTC, SI units) to local calendar days, metric units.

    Each hour's flux (tp, ssrd) is the amount over the hour ending at that time, so it is booked
    to the local day of (time - 1 h).
    """
    if not rows:
        return []
    series: dict[str, list[tuple[datetime, float]]] = defaultdict(list)
    for r in rows:
        t = r["time"]
        for k, v in r.items():
            if k != "time" and v is not None:
                series[k].append((t, float(v)))
    for k in ("tp", "ssrd"):
        if k in series and _is_accumulated(series[k]):
            log.debug("era5: %s looks accumulated, de-accumulating", k)
            series[k] = _deaccumulate(series[k])

    buckets: dict[date, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for k, vals in series.items():
        for t, v in vals:
            local = t.astimezone(tz) - (timedelta(hours=1) if k in ("tp", "ssrd") else timedelta(0))
            buckets[local.date()][k].append(v)

    days = []
    for d in sorted(buckets):
        b = buckets[d]
        if len(b.get("t2m", [])) < 20:  # partial day at the series edges
            continue
        t = [x - 273.15 for x in b["t2m"]]
        wind = [math.hypot(u, v) for u, v in zip(b.get("u10", []), b.get("v10", []))]
        dew = [x - 273.15 for x in b.get("d2m", [])]
        days.append(DailyMet(
            date=d, tmax_c=round(max(t), 2), tmin_c=round(min(t), 2), tmean_c=round(sum(t) / len(t), 2),
            rain_mm=round(sum(b["tp"]) * 1000, 2) if b.get("tp") else None,
            rs_mj_m2=round(sum(b["ssrd"]) / 1e6, 3) if b.get("ssrd") else None,
            wind10_ms=round(sum(wind) / len(wind), 2) if wind else None,
            vapour_pressure_kpa=round(sum(svp_kpa(x) for x in dew) / len(dew), 4) if dew else None,
            snow_depth_cm=round(sum(b["sde"]) / len(b["sde"]) * 100, 1) if b.get("sde") else None,
            soil_water_m3m3=round(sum(b["swvl1"]) / len(b["swvl1"]), 4) if b.get("swvl1") else None,
            et0_method="fao56"))
    return days


def parse_timeseries_csv(text: str) -> list[dict[str, Any]]:
    """Parse a CDS point time-series CSV into rows of {'time': aware UTC datetime, 't2m': ..., ...}.

    Column names vary between CDS releases, so unknown columns are ignored and both short and long
    variable names are accepted. Comment lines starting with '#' are skipped.
    """
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    if not lines:
        raise ProviderError("era5land", "era5land: empty CSV")
    reader = csv.DictReader(io.StringIO("\n".join(lines)))
    fields = reader.fieldnames or []
    tcol = next((c for c in fields if c.strip().lower() in TIME_COLUMNS), None)
    if tcol is None:
        raise ProviderError("era5land", f"era5land: no time column in CSV header {fields}")
    mapping = {c: ALIASES[c.strip().lower()] for c in fields if c.strip().lower() in ALIASES}
    if not mapping:
        raise ProviderError("era5land", f"era5land: no known variables in CSV header {fields}")
    rows = []
    for r in reader:
        raw_t = r[tcol].strip()
        try:
            t = datetime.fromisoformat(raw_t.replace("Z", "+00:00").replace(" ", "T"))
        except ValueError as e:
            raise ProviderError("era5land", f"era5land: bad time value {raw_t!r}") from e
        if t.tzinfo is None:
            t = t.replace(tzinfo=timezone.utc)
        row: dict[str, Any] = {"time": t}
        for c, k in mapping.items():
            v = (r.get(c) or "").strip()
            row[k] = float(v) if v not in ("", "nan", "NaN", "--") else None
        rows.append(row)
    return rows


# ==== ERA5-Land via the CDS ===================================================================
class Era5LandClient:
    def __init__(self, key: str | None = None, url: str | None = None, cds_client: Any = None):
        self.key = key or env("CDSAPI_KEY")
        self.url = url or env("CDSAPI_URL") or CDS_URL
        self._cds = cds_client  # injectable for tests

    def _client(self):
        if self._cds is not None:
            return self._cds
        try:
            import cdsapi  # type: ignore
        except ImportError as e:
            raise MissingDependency("era5land", "cdsapi", "download ERA5-Land from the Climate Data Store") from e
        kw = {"url": self.url, "key": self.key} if self.key else {}
        if not kw and not os.path.exists(os.path.expanduser("~/.cdsapirc")):
            raise ProviderError("era5land", "era5land: set CDSAPI_KEY or create ~/.cdsapirc "
                                "(see https://cds.climate.copernicus.eu/how-to-api)")
        self._cds = cdsapi.Client(quiet=True, **kw)
        return self._cds

    def request(self, lat: float, lon: float, start: date, end: date,
                variables: list[str] | None = None) -> dict:
        return {"variable": variables or ERA5_VARIABLES,
                "location": {"latitude": round(lat, 3), "longitude": round(lon, 3)},
                "date": [f"{start.isoformat()}/{end.isoformat()}"], "data_format": "csv"}

    def daily(self, lat: float, lon: float, start: date, end: date, elevation_m: float = 50.0) -> SourceResult:
        """Daily metric weather plus FAO-56 ET0 for a point, from the nearest 0.1 deg grid cell."""
        try:
            req = self.request(lat, lon, start - timedelta(days=1), end + timedelta(days=1))
            log.debug("era5land: request %s", json.dumps(req))
            with tempfile.TemporaryDirectory() as tmp:
                target = os.path.join(tmp, "era5land.csv")
                try:
                    self._client().retrieve(ERA5_LAND_TS, req, target)
                except ProviderError:
                    raise
                except Exception as e:  # cdsapi raises plain Exceptions with the server message
                    msg = str(e)
                    hint = " Accept the licence on the dataset's CDS page." if "licen" in msg.lower() else ""
                    raise ProviderError("era5land", f"era5land: CDS request failed: {msg[:300]}{hint}") from e
                text = _read_maybe_zipped(target)
            daily = [d for d in hourly_to_daily(parse_timeseries_csv(text)) if start <= d.date <= end]
            return SourceResult(data=[d.model_dump(mode="json") for d in daily], provenance=[Provenance(
                source="era5land", dataset="ERA5-Land hourly time series", url=f"{self.url}/{ERA5_LAND_TS}",
                license="CC-BY 4.0",
                attribution=f"Contains modified Copernicus Climate Change Service information {datetime.now().year}",
                notes=["K -> C; m -> mm; J/m2 -> MJ/m2", "Hours grouped into Europe/Helsinki calendar days",
                       "Nearest 0.1 deg grid cell to the field", "ET0 is FAO-56 Penman-Monteith computed here"])])
        except ProviderError as e:
            return SourceResult(error=e.to_error())


def _read_maybe_zipped(path: str) -> str:
    import zipfile
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            name = next((n for n in z.namelist() if n.endswith(".csv")), None)
            if not name:
                raise ProviderError("era5land", f"era5land: zip had no CSV ({z.namelist()})")
            return z.read(name).decode("utf-8")
    with open(path, encoding="utf-8") as f:
        return f.read()


# ==== IFS open-data forecast ==================================================================
Decoder = Callable[[bytes, float, float], dict[str, float]]


def latest_run(now: datetime | None = None, delay_hours: int = 8) -> datetime:
    """Most recent 00 or 12 UTC run that should be published (the 0.25 deg files lag about 7-8 h)."""
    now = (now or datetime.now(timezone.utc)) - timedelta(hours=delay_hours)
    return now.replace(hour=0 if now.hour < 12 else 12, minute=0, second=0, microsecond=0)


def open_data_url(run: datetime, step: int, resolution: str = "0p25", ext: str = "grib2") -> str:
    ymd, hh = run.strftime("%Y%m%d"), run.strftime("%H")
    return (f"{OPEN_DATA_ROOT}/{ymd}/{hh}z/ifs/{resolution}/oper/"
            f"{ymd}{hh}0000-{step}h-oper-fc.{ext}")


def parse_index(text: str, params: list[str]) -> dict[str, tuple[int, int]]:
    """JSON-lines index -> {param: (offset, length)} for single-level fields we want."""
    found: dict[str, tuple[int, int]] = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        p = rec.get("param")
        if p in params and rec.get("levtype", "sfc") == "sfc" and p not in found:
            found[p] = (int(rec["_offset"]), int(rec["_length"]))
    return found


def eccodes_decoder(blob: bytes, lat: float, lon: float) -> dict[str, float]:
    """Decode concatenated GRIB2 messages and take the nearest grid value of each to (lat, lon)."""
    try:
        import eccodes  # type: ignore
    except ImportError as e:
        raise MissingDependency("ecmwf_open", "eccodes", "decode GRIB2 forecasts") from e
    out: dict[str, float] = {}
    with tempfile.NamedTemporaryFile(suffix=".grib2") as f:
        f.write(blob)
        f.flush()
        with open(f.name, "rb") as fh:
            while True:
                gid = eccodes.codes_grib_new_from_file(fh)
                if gid is None:
                    break
                try:
                    name = eccodes.codes_get(gid, "shortName")
                    out[name] = float(eccodes.codes_grib_find_nearest(gid, lat, lon)[0]["value"])
                finally:
                    eccodes.codes_release(gid)
    return out


class OpenForecastClient:
    def __init__(self, http: HttpClient | None = None, decoder: Decoder | None = None):
        self.http = http or HttpClient("ecmwf_open", timeout=60)
        self.decoder = decoder or eccodes_decoder

    def point_values(self, run: datetime, step: int, lat: float, lon: float,
                     params: list[str]) -> tuple[dict[str, float], list[str]]:
        idx = self.http.request("GET", open_data_url(run, step, ext="index")).text
        ranges = parse_index(idx, params)
        missing = [p for p in params if p not in ranges]
        blob = b""
        for p, (off, length) in ranges.items():
            blob += self.http.request("GET", open_data_url(run, step),
                                      headers={"Range": f"bytes={off}-{off + length - 1}"}, ok=(200, 206)).body
        return (self.decoder(blob, lat, lon) if blob else {}), missing

    def daily(self, lat: float, lon: float, days: int = 6, run: datetime | None = None,
              step_hours: int = 6, params: list[str] | None = None) -> SourceResult:
        """Daily forecast (metric) for a point from the IFS deterministic run, up to `days` days."""
        params = params or OPEN_PARAMS
        run = run or latest_run()
        try:
            rows, missing_all = [], set()
            for step in range(0, days * 24 + 1, step_hours):
                vals, missing = self.point_values(run, step, lat, lon, params)
                missing_all.update(missing)
                rows.append({"time": run + timedelta(hours=step), **{ALIASES.get(k, k): v for k, v in vals.items()}})
            daily = forecast_rows_to_daily(rows, step_hours)
            warnings = [f"Parameter {p} not in the open-data index; ET0 falls back where needed"
                        for p in sorted(missing_all)]
            return SourceResult(data=[d.model_dump(mode="json") for d in daily], warnings=warnings,
                                provenance=[Provenance(
                                    source="ecmwf_open", dataset=f"IFS 0.25 deg open data, run {run:%Y-%m-%d %H}Z",
                                    url=open_data_url(run, 0), license="CC-BY 4.0",
                                    attribution=f"Copyright ECMWF {run.year}. ECMWF open data, CC-BY 4.0",
                                    notes=[f"{step_hours}-hourly steps; tmax/tmin from instantaneous 2t "
                                           "underestimate the true extremes", "Nearest grid point"])])
        except ProviderError as e:
            return SourceResult(error=e.to_error())


def forecast_rows_to_daily(rows: list[dict[str, Any]], step_hours: int, tz: ZoneInfo = HELSINKI) -> list[DailyMet]:
    """Forecast steps -> local days. tp and ssrd are accumulated from the run start."""
    rows = sorted(rows, key=lambda r: r["time"])
    for k in ("tp", "ssrd"):
        prev = None
        for r in rows:
            v = r.get(k)
            r[f"{k}_inc"] = None if v is None else max(0.0, v - (prev or 0.0)) if prev is not None else 0.0
            prev = v if v is not None else prev
    buckets: dict[date, list[dict]] = defaultdict(list)
    for r in rows:
        buckets[(r["time"] - timedelta(hours=1)).astimezone(tz).date()].append(r)
    min_steps = max(1, 24 // step_hours - 1)
    out = []
    for d in sorted(buckets):
        b = buckets[d]
        temps = [r["t2m"] - 273.15 for r in b if r.get("t2m") is not None]
        if len(temps) < min_steps:
            continue
        rain = [r["tp_inc"] for r in b if r.get("tp_inc") is not None]
        rad = [r["ssrd_inc"] for r in b if r.get("ssrd_inc") is not None]
        wind = [math.hypot(r["u10"], r["v10"]) for r in b if r.get("u10") is not None and r.get("v10") is not None]
        dew = [r["d2m"] - 273.15 for r in b if r.get("d2m") is not None]
        out.append(DailyMet(date=d, tmax_c=round(max(temps), 2), tmin_c=round(min(temps), 2),
                            tmean_c=round(sum(temps) / len(temps), 2),
                            rain_mm=round(sum(rain) * 1000, 2) if rain else None,
                            rs_mj_m2=round(sum(rad) / 1e6, 3) if rad else None,
                            wind10_ms=round(sum(wind) / len(wind), 2) if wind else None,
                            vapour_pressure_kpa=round(sum(svp_kpa(x) for x in dew) / len(dew), 4) if dew else None,
                            et0_method="fao56"))
    return out
