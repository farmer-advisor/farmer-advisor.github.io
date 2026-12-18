"""The European sources dressed in the app's row shapes, so api/datasource.py can plug them in.

Row shape used by the app (see data_sources/fi/synthetic.day):
    {"date": date, "tmax": C, "tmin": C, "tmean": C, "rain": mm, "snow": cm, "et0": mm, "pop": %}
Soil answer: one of fieldwater.soils.SOIL_CLASSES ids.
"""
from __future__ import annotations

import threading
import time
from datetime import date, timedelta
from typing import Any, Optional

from ._http import ProviderError, log
from .ecmwf import Era5LandClient, OpenForecastClient, daily_to_engine
from .models import DailyMet, SourceResult
from .soil_eu import SoilGridsClient
from .openmeteo import OpenMeteoClient


def met_to_row(d: DailyMet | dict, lat: float, elevation_m: float = 50.0) -> dict[str, Any]:
    d = d if isinstance(d, DailyMet) else DailyMet(**d)
    et0 = None
    if d.rain_mm is not None or d.et0_mm is not None:
        engine_days, _ = daily_to_engine([d.model_copy(update={"rain_mm": d.rain_mm or 0.0})], lat, elevation_m)
        et0 = engine_days[0].et0_mm if engine_days else None
    return {"date": d.date, "tmax": d.tmax_c, "tmin": d.tmin_c,
            "tmean": d.tmean_c if d.tmean_c is not None else (
                None if d.tmax_c is None or d.tmin_c is None else round((d.tmax_c + d.tmin_c) / 2, 2)),
            "rain": d.rain_mm, "snow": d.snow_depth_cm, "et0": et0, "pop": None,
            "soilWater": d.soil_water_m3m3}


def texture_to_soil_class(sand: Optional[float], clay: Optional[float],
                          organic_carbon_g_kg: Optional[float] = None) -> Optional[str]:
    """Nearest Finnish texture class (fieldwater.soils) from sand/clay %.

    ASSUMPTION: rough correspondence between the USDA-style fractions SoilGrids reports and the
    Finnish classes (GTK/viljavuustutkimus). Good enough to pick water-holding defaults; the
    farm's soil test class always wins.
    """
    if organic_carbon_g_kg is not None:
        if organic_carbon_g_kg >= 200:
            return "peat"
        if organic_carbon_g_kg >= 60:
            return "mull"
    if sand is None or clay is None:
        return None
    silt = max(0.0, 100 - sand - clay)
    if clay >= 30:
        return "clay" if clay >= 45 or silt < 30 else "clay_silt"
    if clay >= 15:
        return "clay_silt" if silt >= 40 else "moraine"
    if sand >= 85:
        return "sand"
    if sand >= 70:
        return "coarse_fine_sand"
    if sand >= 45:
        return "fine_fine_sand"
    return "silt"


class _TTLCache:
    def __init__(self, ttl_s: float):
        self.ttl, self._d, self._lock = ttl_s, {}, threading.Lock()

    def get(self, key):
        with self._lock:
            hit = self._d.get(key)
            if hit and time.monotonic() - hit[0] < self.ttl:
                return hit[1]
        return None

    def put(self, key, value):
        with self._lock:
            self._d[key] = (time.monotonic(), value)


class EuData:
    """ERA5-Land history, ECMWF open forecast, SoilGrids soil; every answer carries provenance."""

    def __init__(self, era5: Era5LandClient | None = None, forecast: OpenForecastClient | None = None,
                 soilgrids: SoilGridsClient | None = None, openmeteo: OpenMeteoClient | None = None):
        self.era5 = era5 or Era5LandClient()
        self.open = forecast or OpenForecastClient()
        self.soilgrids = soilgrids or SoilGridsClient()
        self.openmeteo = openmeteo or OpenMeteoClient()
        self._cache = _TTLCache(6 * 3600)  # ERA5-Land updates once a day; CDS requests take minutes

    def daily(self, lat: float, lon: float, start: date, end: date) -> dict:
        # Snap to the 0.1 deg grid and whole years so repeated app calls reuse one CDS request.
        cell = (round(lat, 1), round(lon, 1))
        rows: list[dict] = []
        prov, warnings = [], []
        for year in range(start.year, end.year + 1):
            want_end = min(end, date(year, 12, 31))
            hit = self._cache.get((cell, year))  # (fetched_end, result) covering 1 Jan .. fetched_end
            if hit is None or hit[0] < want_end:
                res = self.era5.daily(cell[0], cell[1], date(year, 1, 1), want_end)
                if not res.ok:  # CDS route down or not configured: same reanalysis through Open-Meteo
                    log.info("ERA5-Land via CDS failed (%s); trying Open-Meteo", res.error["message"])
                    om = self.openmeteo.history(lat, lon, date(year, 1, 1), want_end)
                    if not om.ok:
                        raise ProviderError("era5land", f"{res.error['message']}; {om.error['message']}")
                    om.warnings.append("ERA5-Land read through Open-Meteo (the CDS route failed).")
                    res = om
                hit = (want_end, res)
                self._cache.put((cell, year), hit)
            res = hit[1]
            rows += [met_to_row(d, lat) for d in res.data]
            prov = [p.model_dump() for p in res.provenance]
            warnings += res.warnings
        rows = [r for r in rows if start <= r["date"] <= end]
        return {"days": rows, "provenance": prov, "warnings": [{"code": "eu", "message": w} for w in warnings]}

    def forecast(self, lat: float, lon: float, today: date, n: int = 7) -> dict:
        key = ("fc", round(lat, 2), round(lon, 2), today, n)
        res = self._cache.get(key)
        if res is None:
            res = self.open.daily(lat, lon, days=n + 1)
            if not res.ok:  # GRIB route needs eccodes; Open-Meteo serves the same IFS run as JSON
                om = self.openmeteo.forecast(lat, lon, days=n + 1)
                if not om.ok:
                    raise ProviderError("ecmwf_open", f"{res.error['message']}; {om.error['message']}")
                res = om
            self._cache.put(key, res)
        rows = []
        for d in res.data:
            row = met_to_row({k: v for k, v in d.items() if k != "pop_pct"}, lat)
            row["pop"] = d.get("pop_pct")
            rows.append(row)
        rows = [r for r in rows if r["date"] >= today and r["rain"] is not None][:n]
        warnings = [{"code": "eu", "message": w} for w in res.warnings]
        if all(r["pop"] is None for r in rows):
            warnings.append({"code": "pop_missing", "message": "This forecast gives no chance of rain."})
        return {"days": rows, "provenance": [p.model_dump() for p in res.provenance], "warnings": warnings}

    def context(self, lat: float, lon: float, today: date) -> dict:
        """EDO drought level and EEA Natura 2000 at the field; each part may fail on its own."""
        from .edo import EdoClient
        from .eea import EeaClient
        out: dict[str, Any] = {"drought": None, "natura2000": None, "provenance": [], "warnings": []}
        d = EdoClient().drought(lat, lon)
        if d.ok:
            out["drought"] = d.data
            out["provenance"] += [p.model_dump() for p in d.provenance]
        else:
            out["warnings"].append({"code": "edo_unavailable", "message": d.error["message"]})
        n = EeaClient().natura2000(lat, lon)
        if n.ok:
            sites = n.data["sites"]
            out["natura2000"] = {"inside": bool(sites), "name": sites[0]["name"] if sites else None,
                                 "code": sites[0]["code"] if sites else None}
            out["provenance"] += [p.model_dump() for p in n.provenance]
        else:
            out["warnings"].append({"code": "natura_unavailable", "message": n.error["message"]})
        return out

    def soil(self, lat: float, lon: float) -> dict:
        res: SourceResult = self.soilgrids.profile(lat, lon)
        if not res.ok:
            raise ProviderError("soilgrids", res.error["message"])
        top = [h for h in res.data["horizons"] if h["top_cm"] < 30]
        def mean(k):
            vals = [h[k] for h in top if h.get(k) is not None]
            return sum(vals) / len(vals) if vals else None
        cls = texture_to_soil_class(mean("sand_pct"), mean("clay_pct"), mean("organic_carbon_g_kg"))
        log.debug("soilgrids: topsoil sand %s clay %s -> %s", mean("sand_pct"), mean("clay_pct"), cls)
        return {"soilClass": cls, "basis": "SoilGrids 2.0 topsoil texture (modelled, 250 m)",
                "provenance": [p.model_dump() for p in res.provenance],
                "profile": res.data, "warnings": [{"code": "soil_modelled", "message":
                    "Soil class estimated from modelled SoilGrids texture. The farm's soil test class is better."}]}

    def climate(self, lat: float, lon: float, today: date, normal: tuple[int, int] = (1991, 2020)) -> dict:
        """Monthly precipitation: this year, last year and the 1991-2020 ERA5-Land normal."""
        monthly_normal = [0.0] * 12
        years = range(normal[0], normal[1] + 1)
        for y in years:
            for r in self.daily(lat, lon, date(y, 1, 1), date(y, 12, 31))["days"]:
                monthly_normal[r["date"].month - 1] += (r["rain"] or 0) / len(years)
        def by_month(y):
            end = min(date(y, 12, 31), today - timedelta(days=1))
            if end < date(y, 1, 1):
                return [None] * 12
            out: list[Optional[float]] = [0.0] * 12
            last = None
            for r in self.daily(lat, lon, date(y, 1, 1), end)["days"]:
                out[r["date"].month - 1] += r["rain"] or 0
                last = r["date"]
            return [None if last is None or m + 1 > last.month else round(v, 1) for m, v in enumerate(out)]
        return {"normal": [round(v, 1) for v in monthly_normal], "thisYear": by_month(today.year),
                "lastYear": by_month(today.year - 1)}
