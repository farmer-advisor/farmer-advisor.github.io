"""Second-round connectors as hub capabilities: more FMI products, road weather, terrain, property parcels,
Open-Meteo, CAMS radiation, C3S seasonal outlook and GloFAS river forecasts.

Kept apart from adapters_fi/adapters_eu so each file stays small. Same rules: an adapter raises when its
connector fails, and declares what it needs so the hub can skip it with a reason.
"""
from __future__ import annotations

import os
from collections import defaultdict
from datetime import date, timedelta
from typing import Any, Optional

from data_sources.fi import fmi, region
from data_sources.fi.http import ProviderError

from .model import Capability, Payload, Query, RateSpec, Tier, Variable
from .variables import register_variable

for _v in [
    Variable("weather.radiation", "Daily global radiation", "daily_series", "MJ/m2", ttl_s=6 * 3600,
             fuse_fields=("rsMJm2",), description="Daily global radiation; station first, satellite fills gaps."),
    Variable("weather.road_station", "Road weather station", "value", ttl_s=300,
             description="Current readings of the nearest road weather station (air, road surface, rain)."),
    Variable("weather.lightning", "Lightning near the field", "value", ttl_s=300,
             description="Lightning strikes near the point in the last hours."),
    Variable("soil.station", "Soil station readings", "value", ttl_s=1800,
             description="Hourly soil temperature and moisture at the nearest soil station."),
    Variable("terrain.elevation", "Elevation and slope", "value", "m", ttl_s=30 * 86400,
             description="Ground elevation (and slope where a DEM grid is read) around the point."),
    Variable("land.property", "Property parcel", "value", ttl_s=30 * 86400,
             description="Cadastral property parcel and property id at the point."),
    Variable("climate.seasonal", "Seasonal outlook", "value", ttl_s=86400,
             description="Ensemble-mean temperature and precipitation anomalies for the next months."),
    Variable("hydrology.discharge_forecast", "River discharge forecast", "value", "m3/s", ttl_s=6 * 3600,
             description="Forecast discharge of the nearest river cell."),
]:
    register_variable(_v)

# ASSUMPTION: FMI's 30-year monthly normals name precipitation PRA1M (temperature is TAP1M, seen in tests).
# The adapter also accepts the other names FMI uses for monthly precipitation; check with check_data_hub.py.
PRECIP_KEYS = ("PRA1M", "PRAM", "rrmon", "RRMON", "precipitation", "Precipitation")


def _precip_key(months: list[dict]) -> str:
    keys = {k for m in months for k in m if k != "month"}
    for k in PRECIP_KEYS:
        if k in keys:
            return k
    raise ProviderError("FMI", f"normals carry no precipitation parameter (got {sorted(keys)})")


def _dates(rows: list[dict]) -> list[dict]:
    for r in rows:
        if isinstance(r.get("date"), str):
            r["date"] = date.fromisoformat(r["date"][:10])
    return rows


def capabilities(eu_clients: Optional[dict] = None) -> list[Capability]:
    cov = region.covered
    clients: dict[str, Any] = dict(eu_clients or {})

    # ------------------------------------------------------------------ FMI: national climate from normals + obs
    def fmi_climate(q: Query) -> Payload:
        from data_sources.fi import fmi_more
        today = q.param("today") or date.today()
        norm = fmi_more.monthly_normals(q.lat, q.lon)
        key = _precip_key(norm["months"])
        normal = [None] * 12
        for m in norm["months"]:
            normal[m["month"] - 1] = m.get(key)
        if any(v is None for v in normal):
            raise ProviderError("FMI", "normals miss some months")
        first = date(today.year - 1, 1, 1)
        obs = fmi.daily_observations(q.lat, q.lon, first, today - timedelta(days=1))
        sums: dict[tuple[int, int], float] = defaultdict(float)
        seen: dict[tuple[int, int], int] = defaultdict(int)
        for r in obs["days"]:
            if r.get("rain") is not None:
                sums[(r["date"].year, r["date"].month)] += r["rain"]
                seen[(r["date"].year, r["date"].month)] += 1

        def year(y: int) -> list[Optional[float]]:
            out = []
            for m in range(1, 13):
                done = date(y, m, 1) < date(today.year, today.month, 1)
                out.append(round(sums[(y, m)], 1) if done and seen[(y, m)] >= 20 else None)
            return out
        return Payload({"normal": [round(v, 1) for v in normal], "thisYear": year(today.year),
                        "lastYear": year(today.year - 1), "station": norm["station"]},
                       norm["provenance"] + [fmi.provenance("Daily precipitation, summed by month")],
                       [{"code": "station_climate", "message": "FMI station normal and observed monthly totals; months "
                         "with under 20 days of data are left out."}])

    # ------------------------------------------------------------------ radiation: FMI station, CAMS satellite
    def fmi_radiation(q: Query) -> Payload:
        from data_sources.fi import fmi_more
        rows, prov, station = [], [], None
        d = q.start
        while d <= q.end:  # the service gives 1-minute data: at most 7 days per request
            stop = min(q.end, d + timedelta(days=6))
            out = fmi_more.radiation(q.lat, q.lon, d, stop)
            rows += _dates(out["days"])
            prov, station = out["provenance"], out["station"]
            d = stop + timedelta(days=1)
        return Payload(rows, prov, [], {"station": station})

    def cams_radiation(q: Query) -> Payload:
        from data_sources.eu.cds_family import CamsRadiation
        clients.setdefault("cams", CamsRadiation())
        res = clients["cams"].daily(q.lat, q.lon, q.start, q.end)
        if not res.ok:
            raise ProviderError("cams", res.error["message"])
        rows = [{"date": r["date"], "rsMJm2": r.get("ghi_mj_m2")} for r in _dates(res.data)]
        return Payload(rows, [p.model_dump() for p in res.provenance])

    # ------------------------------------------------------------------ single-reading products
    def plain(fn):
        def fetch(q: Query) -> Payload:
            out = dict(fn(q))
            prov = out.pop("provenance", [])
            return Payload(out, prov)
        return fetch

    def road(q):
        from data_sources.fi import digitraffic
        return digitraffic.latest_near(q.lat, q.lon)

    def lightning(q):
        from data_sources.fi import fmi_more
        return fmi_more.lightning(q.lat, q.lon, int(q.param("hours", 24)), float(q.param("radiusKm", 30)))

    def soil_station(q):
        from data_sources.fi import fmi_more
        return fmi_more.soil_observations(q.lat, q.lon, int(q.param("hours", 48)))

    def mml_terrain(q):
        from data_sources.fi import mml_more
        return mml_more.elevation(q.lat, q.lon, float(q.param("halfM", 50)))

    def mml_property(q):
        from data_sources.fi import mml_more
        return mml_more.property_at(q.lat, q.lon)

    # ------------------------------------------------------------------ Open-Meteo (ERA5-Land and IFS, no key)
    def om() -> Any:
        from data_sources.eu.openmeteo import OpenMeteoClient
        return clients.setdefault("openmeteo", OpenMeteoClient())

    def om_rows(res, lat: float) -> list[dict]:
        from data_sources.eu.source import met_to_row
        out = []
        for d in res.data:
            pop = d.pop("pop_pct", None) if isinstance(d, dict) else None
            row = met_to_row(d, lat)
            if d.get("et0_mm") is not None:
                row["et0"] = d["et0_mm"]
            row["pop"] = pop
            out.append(row)
        return out

    def om_history(q: Query) -> Payload:
        res = om().history(q.lat, q.lon, q.start, q.end)
        if not res.ok:
            raise ProviderError("openmeteo", res.error["message"])
        return Payload(om_rows(res, q.lat), [p.model_dump() for p in res.provenance],
                       [{"code": "eu", "message": w} for w in res.warnings],
                       {"station": {"network": "Open-Meteo ERA5-Land", "id": f"{q.lat:.2f},{q.lon:.2f}",
                                    "name": "ERA5-Land grid cell (Open-Meteo)", "lat": round(q.lat, 2),
                                    "lon": round(q.lon, 2), "distanceKm": None}})

    def om_forecast(q: Query) -> Payload:
        n = (q.end - q.start).days + 1
        res = om().forecast(q.lat, q.lon, n + 1)
        if not res.ok:
            raise ProviderError("openmeteo", res.error["message"])
        rows = [r for r in om_rows(res, q.lat) if r["date"] >= q.start][:n]
        return Payload(rows, [p.model_dump() for p in res.provenance], [{"code": "eu", "message": w} for w in res.warnings])

    def om_elevation(q: Query) -> Payload:
        res = om().elevation(q.lat, q.lon)
        if not res.ok:
            raise ProviderError("openmeteo", res.error["message"])
        return Payload({"elevationM": res.data["elevationM"]}, [p.model_dump() for p in res.provenance])

    # ------------------------------------------------------------------ CDS family
    def seasonal(q: Query) -> Payload:
        from data_sources.eu.cds_family import SeasonalOutlook
        clients.setdefault("seasonal", SeasonalOutlook())
        res = clients["seasonal"].outlook(q.lat, q.lon)
        if not res.ok:
            raise ProviderError("c3s_seasonal", res.error["message"])
        return Payload(res.data, [p.model_dump() for p in res.provenance], [{"code": "eu", "message": w} for w in res.warnings])

    def glofas(q: Query) -> Payload:
        from data_sources.eu.cds_family import GlofasDischarge
        clients.setdefault("glofas", GlofasDischarge())
        res = clients["glofas"].forecast(q.lat, q.lon, days=int(q.param("days", 10)))
        if not res.ok:
            raise ProviderError("glofas", res.error["message"])
        return Payload(res.data, [p.model_dump() for p in res.provenance], [{"code": "eu", "message": w} for w in res.warnings])

    def store_ready(env: str, *modules: str):
        def ready() -> Optional[str]:
            import importlib.util
            if not os.getenv(env):
                return f"missing credentials: {env}"
            for m in modules:
                if importlib.util.find_spec(m) is None:
                    return f"missing Python package '{m}'"
            return None
        return ready

    in_fi = lambda la, lo: 59.3 <= la <= 70.2 and 19.0 <= lo <= 31.7  # noqa: E731
    fmi_m = dict(institute="Finnish Meteorological Institute", licence="CC BY 4.0", coverage=cov,
                 rate=RateSpec(600, 300), docs="https://en.ilmatieteenlaitos.fi/open-data")
    om_m = dict(institute="Open-Meteo (ECMWF and Copernicus data)", licence="CC BY 4.0, free API non-commercial only",
                coverage=in_fi, rate=RateSpec(500, 60), docs="https://open-meteo.com/en/docs")
    return [
        Capability("fmi", "climate.monthly", Tier.NATIONAL, "observed", fmi_climate,
                   label="FMI 1991-2020 station normals and observed monthly totals", quality=0.95, **fmi_m),
        Capability("fmi", "weather.radiation", Tier.NATIONAL, "observed", fmi_radiation,
                   label="FMI global radiation stations", quality=0.95, **fmi_m),
        Capability("fmi", "weather.lightning", Tier.NATIONAL, "observed", plain(lightning),
                   label="FMI lightning locations", quality=0.95, **fmi_m),
        Capability("fmi", "soil.station", Tier.NATIONAL, "observed", plain(soil_station),
                   label="FMI soil stations (hourly)", quality=0.9, **fmi_m),
        Capability("digitraffic", "weather.road_station", Tier.NATIONAL, "observed", plain(road),
                   label="Digitraffic road weather stations", institute="Fintraffic", licence="CC BY 4.0",
                   quality=0.85, coverage=cov, docs="https://www.digitraffic.fi/en/road-traffic/"),
        Capability("mml", "terrain.elevation", Tier.NATIONAL, "mapped", plain(mml_terrain),
                   label="MML elevation model", institute="National Land Survey of Finland", licence="CC BY 4.0",
                   quality=0.95, coverage=cov, credentials=("MML_API_KEY",),
                   docs="https://www.maanmittauslaitos.fi/en/maps-and-spatial-data/datasets-and-interfaces"),
        Capability("mml", "land.property", Tier.NATIONAL, "mapped", plain(mml_property),
                   label="MML cadastral property parcels", institute="National Land Survey of Finland",
                   licence="CC BY 4.0", quality=0.95, coverage=cov, credentials=("MML_API_KEY",)),
        Capability("openmeteo", "weather.daily", Tier.EUROPEAN, "reanalysis", om_history,
                   label="ERA5-Land through Open-Meteo", quality=0.7, **om_m),
        Capability("openmeteo", "weather.forecast", Tier.EUROPEAN, "forecast", om_forecast,
                   label="ECMWF IFS through Open-Meteo", quality=0.8, **om_m),
        Capability("openmeteo", "terrain.elevation", Tier.EUROPEAN, "modelled", om_elevation,
                   label="Copernicus DEM GLO-90 through Open-Meteo", quality=0.7, **om_m),
        Capability("cams", "weather.radiation", Tier.EUROPEAN, "modelled", cams_radiation,
                   label="CAMS satellite radiation (Heliosat-4)", institute="Copernicus Atmosphere Monitoring Service",
                   licence="Copernicus licence", quality=0.8, slow=True,
                   coverage=lambda la, lo: in_fi(la, lo) and la <= 65.0, ready=store_ready("ADSAPI_KEY", "cdsapi"),
                   docs="https://ads.atmosphere.copernicus.eu/"),
        Capability("c3s_seasonal", "climate.seasonal", Tier.EUROPEAN, "forecast", seasonal,
                   label="C3S seasonal anomalies (ECMWF SEAS5)", institute="Copernicus Climate Change Service",
                   licence="Copernicus licence", quality=0.6, slow=True, coverage=in_fi,
                   ready=store_ready("CDSAPI_KEY", "cdsapi", "xarray"), docs="https://cds.climate.copernicus.eu/"),
        Capability("glofas", "hydrology.discharge_forecast", Tier.EUROPEAN, "forecast", glofas,
                   label="GloFAS river discharge forecast", institute="Copernicus Emergency Management Service",
                   licence="Copernicus licence", quality=0.6, slow=True, coverage=in_fi,
                   ready=store_ready("EWDSAPI_KEY", "cdsapi", "xarray"), docs="https://ewds.climate.copernicus.eu/"),
    ]
