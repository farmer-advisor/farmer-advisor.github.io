"""European providers as hub capabilities. They rank below the Finnish ones and fill gaps or stand in.

ERA5-Land (history, climate normals), ECMWF open data (forecast), JRC AGRI4CAST (gridded weather, local file),
SoilGrids and LUCAS (soil), Copernicus Sentinel-2 via CDSE (vegetation index), Eurostat (regional yields).

Each capability declares what it needs (credentials, Python packages, local files) so the hub can skip it with
a clear reason instead of failing at request time.
"""
from __future__ import annotations

import importlib.util
import os
from datetime import date
from pathlib import Path
from typing import Any, Optional

from data_sources.eu.models import FINLAND_NUTS2, in_finland
from data_sources.eu.source import EuData, texture_to_soil_class

from .model import Capability, Payload, Query, RateSpec, Tier


def _has_module(name: str) -> Optional[str]:
    return None if importlib.util.find_spec(name) is not None else f"missing Python package '{name}'"


def _cds_ready() -> Optional[str]:
    if not (os.getenv("CDSAPI_KEY") or Path("~/.cdsapirc").expanduser().exists()):
        return "missing credentials: CDSAPI_KEY (or ~/.cdsapirc)"
    return _has_module("cdsapi")


def _file_ready(env: str) -> Optional[str]:
    path = os.getenv(env)
    if not path:
        return f"missing local file: set {env}"
    return None if Path(path).exists() else f"{env} points to a missing file: {path}"


def _err(res) -> Exception:
    from data_sources.eu._http import ProviderError
    err = res.error or {}
    return ProviderError(err.get("source", "eu"), err.get("message", "failed"))


def _provs(res) -> list[dict]:
    return [p.model_dump() if hasattr(p, "model_dump") else dict(p) for p in res.provenance]


def _warns(res) -> list[dict]:
    return [{"code": "eu", "message": w} for w in res.warnings]


def capabilities(eu_data: EuData | None = None, *, cdse: Any = None, eurostat: Any = None,
                 agri4cast: Any = None, lucas: Any = None) -> list[Capability]:
    eu = eu_data or EuData()
    from data_sources.eu.ecmwf import Era5LandClient

    def era5_ready() -> Optional[str]:
        # An injected client (tests, a mirrored archive) needs no CDS credentials.
        if not isinstance(eu.era5, Era5LandClient) or getattr(eu.era5, "_cds", None) is not None:
            return None
        return _cds_ready()

    def ecmwf_ready() -> Optional[str]:
        from data_sources.eu.ecmwf import OpenForecastClient, eccodes_decoder
        if not isinstance(eu.open, OpenForecastClient) or eu.open.decoder is not eccodes_decoder:
            return None
        return _has_module("eccodes")
    state: dict[str, Any] = {"cdse": cdse, "eurostat": eurostat, "agri4cast": agri4cast, "lucas": lucas}

    def era5_daily(q: Query) -> Payload:
        out = eu.daily(q.lat, q.lon, q.start, q.end)
        return Payload(out["days"], out["provenance"], out["warnings"],
                       {"station": {"network": "ERA5-Land", "id": f"{q.lat:.1f},{q.lon:.1f}", "name": "ERA5-Land grid cell",
                                    "lat": round(q.lat, 1), "lon": round(q.lon, 1), "distanceKm": None}})

    def ecmwf_forecast(q: Query) -> Payload:
        out = eu.forecast(q.lat, q.lon, q.start, (q.end - q.start).days + 1)
        return Payload(out["days"], out["provenance"], out["warnings"])

    def soilgrids(q: Query) -> Payload:
        out = eu.soil(q.lat, q.lon)
        return Payload({"soilClass": out["soilClass"], "basis": out["basis"], "profile": out.get("profile")},
                       out["provenance"], out["warnings"])

    def era5_climate(q: Query) -> Payload:
        out = eu.climate(q.lat, q.lon, q.param("today") or date.today())
        return Payload(out, [{"source": "era5land", "dataset": "ERA5-Land 1991-2020 and recent years",
                              "url": "https://cds.climate.copernicus.eu/datasets/reanalysis-era5-land-timeseries",
                              "license": "CC-BY 4.0", "attribution": "Contains modified Copernicus Climate Change "
                              "Service information", "notes": []}],
                       [{"code": "reanalysis", "message":
                         "Reanalysis, not a station record; FMI normals are better where a station is near."}])

    def agri4cast_daily(q: Query) -> Payload:
        from data_sources.eu.jrc_mars import Agri4CastGrid
        from data_sources.eu.source import met_to_row
        if state["agri4cast"] is None:
            state["agri4cast"] = Agri4CastGrid.from_csv(os.environ["AGRI4CAST_CSV"])
        res = state["agri4cast"].daily(q.lat, q.lon, q.start, q.end)
        if not res.ok:
            raise _err(res)
        return Payload([met_to_row(d, q.lat) for d in res.data], _provs(res), _warns(res))

    def lucas_soil(q: Query) -> Payload:
        from data_sources.eu.soil_eu import LucasTopsoil
        if state["lucas"] is None:
            pts = os.getenv("LUCAS_POINTS_CSV")
            state["lucas"] = LucasTopsoil.from_csv(Path(os.environ["LUCAS_TOPSOIL_CSV"]).read_text(errors="replace"),
                                                   Path(pts).read_text(errors="replace") if pts else None)
        res = state["lucas"].nearest(q.lat, q.lon)
        if not res.ok:
            raise _err(res)
        if not res.data:
            return Payload(None, _provs(res), _warns(res))
        near = res.data[0]
        cls = texture_to_soil_class(near.get("sand_pct"), near.get("clay_pct"), near.get("oc_g_kg"))
        return Payload({"soilClass": cls, "basis": f"LUCAS topsoil sample {near['distanceKm']} km away",
                        "samples": res.data}, _provs(res), _warns(res) + [{
                            "code": "soil_point_sample", "message": "Soil class from a LUCAS sample near, not in, the field."}])

    def cdse_index(q: Query) -> Payload:
        from data_sources.eu.cdse import CdseClient
        from data_sources.eu.models import Point
        if state["cdse"] is None:
            state["cdse"] = CdseClient()
        field = q.param("field") or Point(lat=q.lat, lon=q.lon)
        res = state["cdse"].vegetation_index_series(field, q.start, q.end)
        if not res.ok:
            raise _err(res)
        return Payload(res.data, _provs(res), _warns(res))

    def eurostat_yields(q: Query) -> Payload:
        from data_sources.eu.eurostat import EurostatClient
        if state["eurostat"] is None:
            state["eurostat"] = EurostatClient()
        res = state["eurostat"].regional_crops()
        if not res.ok:
            raise _err(res)
        return Payload(res.data, _provs(res), _warns(res) + [{
            "code": "eu_statistics", "message": f"Eurostat NUTS 2 statistics ({', '.join(FINLAND_NUTS2)})."}])

    def eea_natura(q: Query) -> Payload:
        from data_sources.eu.eea import EeaClient
        if state.get("eea") is None:
            state["eea"] = EeaClient()
        res = state["eea"].natura2000(q.lat, q.lon)
        if not res.ok:
            raise _err(res)
        sites = res.data["sites"]
        return Payload({"natura2000": {"inside": bool(sites), "name": sites[0]["name"] if sites else None,
                                       "code": sites[0]["code"] if sites else None}}, _provs(res), _warns(res))

    def edo_drought(q: Query) -> Payload:
        from data_sources.eu.edo import EdoClient
        if state.get("edo") is None:
            state["edo"] = EdoClient()
        res = state["edo"].drought(q.lat, q.lon)
        if not res.ok:
            raise _err(res)
        if res.data.get("soilMoistureAnomaly") is None and res.data.get("cdi") is None:
            return Payload(None, _provs(res), _warns(res))
        return Payload(res.data, _provs(res), _warns(res))

    cop = dict(institute="Copernicus / ECMWF", licence="CC-BY 4.0", coverage=in_finland)
    return [
        Capability("era5land", "weather.daily", Tier.EUROPEAN, "reanalysis", era5_daily, label="ERA5-Land reanalysis",
                   quality=0.8, ready=era5_ready, ttl_s=6 * 3600,
                   docs="https://cds.climate.copernicus.eu/datasets/reanalysis-era5-land-timeseries", **cop),
        Capability("agri4cast", "weather.daily", Tier.EUROPEAN, "modelled", agri4cast_daily,
                   label="JRC AGRI4CAST gridded agro-meteorology", institute="European Commission JRC",
                   licence="AGRI4CAST portal terms", quality=0.75, coverage=in_finland,
                   ready=lambda: _file_ready("AGRI4CAST_CSV"), docs="https://agri4cast.jrc.ec.europa.eu/DataPortal/"),
        Capability("ecmwf_open", "weather.forecast", Tier.EUROPEAN, "forecast", ecmwf_forecast,
                   label="ECMWF IFS open data", quality=0.85, ready=ecmwf_ready,
                   docs="https://www.ecmwf.int/en/forecasts/datasets/open-data", **cop),
        Capability("soilgrids", "soil.class", Tier.EUROPEAN, "modelled", soilgrids, label="ISRIC SoilGrids 2.0",
                   institute="ISRIC World Soil Information", licence="CC-BY 4.0", quality=0.6, coverage=in_finland,
                   rate=RateSpec(5, 60), docs="https://rest.isric.org/soilgrids/v2.0/docs"),
        Capability("lucas_soil", "soil.class", Tier.EUROPEAN, "observed", lucas_soil, label="LUCAS 2018 topsoil",
                   institute="European Commission JRC (ESDAC)", licence="ESDAC personal licence", quality=0.5,
                   coverage=in_finland, ready=lambda: _file_ready("LUCAS_TOPSOIL_CSV"),
                   docs="https://esdac.jrc.ec.europa.eu/content/lucas-2018-topsoil-data"),
        Capability("era5land", "climate.monthly", Tier.EUROPEAN, "reanalysis", era5_climate,
                   label="ERA5-Land monthly precipitation and 1991-2020 normal", quality=0.8, slow=True,
                   ready=era5_ready, docs="https://cds.climate.copernicus.eu/", **cop),
        Capability("eea", "context.areas", Tier.EUROPEAN, "mapped", eea_natura, label="EEA Natura 2000 sites",
                   institute="European Environment Agency", licence="CC BY 4.0", quality=0.8, coverage=in_finland,
                   docs="https://www.eea.europa.eu/en/datahub"),
        Capability("edo", "drought.index", Tier.EUROPEAN, "modelled", edo_drought,
                   label="European Drought Observatory soil moisture anomaly and CDI",
                   institute="European Commission JRC (Copernicus EMS)", licence="CC BY 4.0", quality=0.8,
                   coverage=in_finland, docs="https://edo.jrc.ec.europa.eu/"),
        Capability("cdse", "vegetation.index", Tier.EUROPEAN, "observed", cdse_index,
                   label="Sentinel-2 NDVI/NDMI (Copernicus Data Space)", institute="European Commission / ESA",
                   licence="Copernicus data policy (free, full and open)", quality=0.85, coverage=in_finland,
                   credentials=("CDSE_CLIENT_ID", "CDSE_CLIENT_SECRET"),
                   docs="https://documentation.dataspace.copernicus.eu/"),
        Capability("eurostat", "stats.crop_yield", Tier.EUROPEAN, "statistic", eurostat_yields,
                   label="Eurostat crop statistics by NUTS 2 (apro_cpnh1)", institute="Eurostat",
                   licence="CC BY 4.0", quality=0.8, docs="https://ec.europa.eu/eurostat/web/agriculture"),
    ]
