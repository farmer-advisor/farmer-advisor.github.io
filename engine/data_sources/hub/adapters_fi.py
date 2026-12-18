"""Finnish national providers as hub capabilities.

FMI (weather, forecast), GTK (soil map), MML (place search), Syke (discharge, water level), Ruokavirasto
(field parcels), Traficom (drone zones), Luke (crop yields), Statistics Finland (input prices).

The connectors in data_sources.fi are not changed. Each adapter calls one connector, turns its answer into a
Payload, and raises when the connector reports an error, so the hub can fall back.

``connector(name, factory)`` lets the API share connector instances (stations and zone files stay cached)
and lets tests inject fixture-backed connectors.
"""
from __future__ import annotations

from dataclasses import asdict, is_dataclass
from datetime import date, timedelta
from typing import Any, Callable

from data_sources.fi import fmi, gtk, luke, mml, region, ruokavirasto, statfi, syke, traficom
from data_sources.fi.http import ProviderError

from .model import Capability, Payload, Query, RateSpec, Tier

ConnectorGetter = Callable[[str, Callable[[], Any]], Any]
_own: dict[str, Any] = {}


def _default_connector(name: str, factory: Callable[[], Any]) -> Any:
    if name not in _own:
        _own[name] = factory()
    return _own[name]


def plain(x: Any) -> Any:
    if is_dataclass(x):
        return {k: plain(v) for k, v in asdict(x).items()}
    if isinstance(x, list):
        return [plain(v) for v in x]
    if isinstance(x, dict):
        return {k: plain(v) for k, v in x.items()}
    return x


def unwrap(res) -> tuple[Any, list[dict]]:
    """A national SourceResult -> (data, provenance), or raise with the connector's own error message."""
    if not res.ok:
        err = res.error or {}
        exc = ProviderError(err.get("provider", "fi"), err.get("message", "failed") +
                            (f" (hint: {err['hint']})" if err.get("hint") else ""), err.get("url"))
        raise exc
    return res.data, [res.provenance.as_dict()] if res.provenance else []


FMI_RATE = RateSpec(600, 300)  # FMI open data: 600 requests per 5 minutes (and 20k per day)
STATFI_RATE = RateSpec(30, 10)


def capabilities(connector: ConnectorGetter | None = None) -> list[Capability]:
    get = connector or _default_connector
    cov = region.covered

    # ---------------------------------------------------------------------- FMI
    def fmi_daily(q: Query) -> Payload:
        obs = fmi.daily_observations(q.lat, q.lon, q.start, q.end)
        fmi.add_et0(obs["days"], q.lat, q.lon)
        return Payload(obs["days"], [fmi.provenance("Daily weather observations")],
                       [{"code": "et0_estimated", "message":
                         "Reference ET uses FAO-56's method for missing radiation, humidity and wind."}],
                       {"station": obs["station"]})

    def fmi_forecast(q: Query) -> Payload:
        n = (q.end - q.start).days + 1
        rows = [r for r in fmi.point_forecast(q.lat, q.lon, n + 1) if r["date"] >= q.start][:n]
        fmi.add_et0(rows, q.lat, q.lon)
        return Payload(rows, [fmi.provenance("Point forecast")],
                       [{"code": "pop_estimated", "message": "Chance of rain is estimated from wet hours."}])

    # ---------------------------------------------------------------------- GTK, MML
    def gtk_soil(q: Query) -> Payload:
        hit = gtk.soil_at(q.lat, q.lon)  # finest map first: 1:20 000, then 1:50 000, then 1:200 000
        layer = hit.get("layer") or ""
        scale = next((s for s in ("20k", "50k", "200k") if f"_{s}_" in layer or layer.endswith(s)), None)
        label = {"20k": "1:20 000", "50k": "1:50 000", "200k": "1:200 000"}.get(scale, "map")
        warn = [] if scale in ("20k", "50k") else [{"code": "soil_map_coarse", "message":
                "The soil map describes the subsoil roughly. The farm's soil test class is better."}]
        return Payload({"soilClass": hit["soilClass"], "basis": f"GTK soil map {label}: {hit['gtkName']}",
                        "gtkName": hit["gtkName"], "layer": layer or None},
                       [{"source": "GTK", "dataset": f"Soil map (maaperäkartta) {label}", "license": "CC BY 4.0",
                         "attribution": "Geological Survey of Finland", "url": gtk.WFS, "notes": []}],
                       warn, {"quality": {"20k": 0.85, "50k": 0.8}.get(scale, 0.7)})

    def mml_places(q: Query) -> Payload:
        return Payload(mml.search(q.param("text", "")), [{
            "source": "MML", "dataset": "Geocoding (place names and addresses)", "url": mml.URL,
            "license": "CC BY 4.0", "attribution": "National Land Survey of Finland", "notes": []}])

    # ---------------------------------------------------------------------- Syke hydrology
    def syke_series(entity: str):
        def fetch(q: Query) -> Payload:
            conn = get("syke", syke.SykeConnector)
            near_data, prov = unwrap(conn.nearest_stations(q.lat, q.lon, limit=1, series=entity))
            if not near_data:
                return Payload(None, prov)
            st = near_data[0]
            end = q.end or date.today()
            start = q.start or end - timedelta(days=int(q.param("days", 30)))
            values, prov2 = unwrap(conn.series(entity, st.id, start, end))
            return Payload({"station": {"id": st.id, "name": st.name, "waterBody": st.waterBody, "lat": st.lat,
                                        "lon": st.lon, "distanceKm": st.distanceKm},
                            "unit": syke.UNITS[entity], "values": plain(values)}, prov + prov2)
        return fetch

    # ---------------------------------------------------------------------- Ruokavirasto, Traficom
    def parcel(q: Query) -> Payload:
        data, prov = unwrap(get("ruokavirasto", ruokavirasto.RuokavirastoConnector)
                            .parcel_at(q.lat, q.lon, q.param("year")))
        if data is None:
            return Payload(None, prov)
        p = data
        return Payload({"id": p.id, "year": p.year, "referenceParcelId": p.referenceParcelId, "areaHa": p.areaHa,
                        "cropCode": p.cropCode, "cropNameFi": p.cropNameFi, "cropNameSv": p.cropNameSv,
                        "organic": p.organic, "centroid": {"lat": p.centroid[0], "lon": p.centroid[1]},
                        "boundary": p.wgs84_polygon()}, prov)

    def drone(q: Query) -> Payload:
        data, prov = unwrap(get("traficom", traficom.TraficomConnector)
                            .check_point(q.lat, q.lon, q.param("heightM", 120)))
        return Payload(plain(data), prov, [{"code": "not_authorisation",
                                            "message": "Check Droneinfo and NOTAMs before every flight."}])

    # ---------------------------------------------------------------------- statistics
    def luke_yields(q: Query) -> Payload:
        crops, years = q.param("crops"), q.param("years")
        data, prov = unwrap(get("luke", luke.LukeConnector).crop_yields(
            q.param("region", "SSS"), list(crops) if crops else None, list(years) if years else None))
        return Payload(plain(data), prov)

    def statfi_prices(q: Query) -> Payload:
        items = q.param("items")
        data, prov = unwrap(get("statfi", statfi.StatFinConnector).input_price_index(
            list(items) if items else ["fertilisers"], q.param("periods", 8)))
        return Payload(plain(data), prov)

    # ---------------------------------------------------------------------- map layers (Syke, GTK)
    def field_context(q: Query) -> Payload:
        from data_sources.fi import context_fi
        out = context_fi.field_context(q.lat, q.lon)
        return Payload(out["data"], out["provenance"], out["warnings"])

    fmi_meta = dict(institute="Finnish Meteorological Institute", licence="CC BY 4.0", rate=FMI_RATE,
                    coverage=cov, docs="https://en.ilmatieteenlaitos.fi/open-data")
    syke_meta = dict(institute="Finnish Environment Institute (Syke)", licence="CC BY 4.0", coverage=cov,
                     docs=syke.BASE)
    return [
        Capability("fmi", "weather.daily", Tier.NATIONAL, "observed", fmi_daily, label="FMI daily station observations",
                   quality=0.95, **fmi_meta),
        Capability("fmi", "weather.forecast", Tier.NATIONAL, "forecast", fmi_forecast, label="FMI point forecast",
                   quality=0.95, **fmi_meta),
        Capability("gtk", "soil.class", Tier.NATIONAL, "mapped", gtk_soil, label="GTK soil map (finest of 1:20 000, 1:50 000, 1:200 000)",
                   institute="Geological Survey of Finland", licence="CC BY 4.0", quality=0.7, coverage=cov,
                   docs=gtk.WFS),
        Capability("mml", "place.search", Tier.NATIONAL, "mapped", mml_places, label="MML geocoding",
                   institute="National Land Survey of Finland", licence="CC BY 4.0", quality=0.95,
                   credentials=("MML_API_KEY",), docs=mml.URL),
        Capability("syke_gtk_layers", "context.areas", Tier.NATIONAL, "mapped", field_context,
                   label="Syke groundwater areas, Natura 2000, GTK acid sulfate soils and peat areas",
                   institute="Syke and GTK", licence="CC BY 4.0", quality=0.95, coverage=cov,
                   docs="https://gtkdata.gtk.fi/arcgis/rest/services"),
        Capability("syke", "hydrology.discharge", Tier.NATIONAL, "observed", syke_series("Virtaama"),
                   label="Syke discharge stations", quality=0.9, **syke_meta),
        Capability("syke", "hydrology.water_level", Tier.NATIONAL, "observed", syke_series("Vedenkorkeus"),
                   label="Syke water level stations", quality=0.9, **syke_meta),
        Capability("ruokavirasto", "land.parcel", Tier.NATIONAL, "mapped", parcel, label="Declared crop parcels (GSAA)",
                   institute="Finnish Food Authority", licence="CC BY 4.0", quality=0.95, coverage=cov,
                   docs="https://inspire.ruokavirasto-awsa.com/geoserver/wfs"),
        Capability("traficom", "airspace.uas_zones", Tier.NATIONAL, "mapped", drone, label="UAS geographical zones",
                   institute="Traficom", licence="No open licence stated", quality=0.95, coverage=cov,
                   docs="https://eservices.traficom.fi/Ilmatilasovellus/"),
        Capability("luke", "stats.crop_yield", Tier.NATIONAL, "statistic", luke_yields, label="Luke crop production statistics",
                   institute="Natural Resources Institute Finland", licence="CC BY 4.0", quality=0.95,
                   docs="https://statdb.luke.fi/PxWeb/"),
        Capability("statfi", "stats.input_prices", Tier.NATIONAL, "statistic", statfi_prices,
                   label="Index of purchase prices of farm inputs", institute="Statistics Finland",
                   licence="CC BY 4.0", quality=0.95, rate=STATFI_RATE, docs="https://pxdata.stat.fi/PxWeb/"),
    ]
