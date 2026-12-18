"""Finnish Environment Institute (Syke) hydrology, through its OData API.

What it gives the advisor: water level and discharge of the nearest river or lake (is there water to
irrigate from, and is it legal and sensible to pump today?), runoff, pan evaporation and snow water equivalent
(how much melt water the soil will get in spring).

Analogy: OData is SQL spoken through a URL. ``$filter`` is WHERE, ``$orderby`` is ORDER BY, ``$top`` is
LIMIT, and the server hands back pages that end with a ``odata.nextLink`` bookmark to the next page.

Endpoint  https://rajapinnat.ymparisto.fi/api/Hydrologiarajapinta/1.2/odata/   (v1.2, checked 2026-12-17)
Entities  Paikka (stations), Vedenkorkeus (water level), Virtaama (discharge), Valuma (runoff),
          Haihdunta (evaporation), LumiPiste (snow course points), LumiAlue (areal snow), SadantaAlue
          (areal rain), LampoPintavesi (surface water temperature), Jaanpaksuus (ice thickness), Suure, ...
Fields    Paikka_Id, Aika (time), Arvo (value), Laatu (quality). Station coordinates KoordErTmIta /
          KoordErTmPohj are EPSG:3067.
Licence   CC BY 4.0. Credit "Source: Finnish Environment Institute (Syke)".
Not here  Groundwater levels and soil moisture are not in this API. Syke asks app builders to tell them
          about the app through the feedback link on its open web services page.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time
from typing import Any, Literal, Optional

from ._shared import (CC_BY_4, ConnectorError, Licence, Provenance, SourceResult, Transport, debug,
                      default_transport, guarded, haversine_km, tm35fin_to_wgs84)

BASE = "https://rajapinnat.ymparisto.fi/api/Hydrologiarajapinta/1.2/odata/"
LICENCE = Licence("CC BY 4.0", CC_BY_4, "Source: Finnish Environment Institute (Syke)")
Series = Literal["Vedenkorkeus", "Virtaama", "Valuma", "Haihdunta", "LumiPiste", "LampoPintavesi", "Jaanpaksuus"]
UNITS = {"Vedenkorkeus": "cm (station datum)", "Virtaama": "m3/s", "Valuma": "l/s/km2", "Haihdunta": "mm",
         "LumiPiste": "mm water equivalent", "LampoPintavesi": "degC", "Jaanpaksuus": "cm"}
MAX_PAGES = 50


@dataclass
class HydroStation:
    id: int
    number: Optional[str]
    name: str
    waterBody: Optional[str]
    lat: Optional[float]
    lon: Optional[float]
    distanceKm: Optional[float] = None
    raw: dict | None = None


@dataclass
class HydroValue:
    time: str
    value: Optional[float]
    quality: Optional[Any] = None


def parse_station(row: dict) -> HydroStation:
    e, n = row.get("KoordErTmIta"), row.get("KoordErTmPohj")
    lat = lon = None
    if e not in (None, "") and n not in (None, ""):
        try:
            lat, lon = tm35fin_to_wgs84(float(e), float(n))
        except (TypeError, ValueError):
            debug("syke: bad coordinates on station %s", row.get("Paikka_Id"))
    return HydroStation(id=int(row["Paikka_Id"]), number=row.get("Nro"), name=row.get("Nimi") or "",
                        waterBody=row.get("PaaVesalNimi"), lat=lat, lon=lon, raw=row)


def _iso(d: date | datetime, end: bool = False) -> str:
    if not isinstance(d, datetime):
        d = datetime.combine(d, time.max if end else time.min)
    return d.replace(tzinfo=None, microsecond=0).isoformat()


class SykeConnector:
    def __init__(self, transport: Transport | None = None, base: str = BASE):
        self.t = transport or default_transport("syke")
        self.base = base
        self._stations: list[HydroStation] | None = None

    def _paged(self, entity: str, params: dict) -> tuple[list[dict], str]:
        url = self.base + entity
        rows: list[dict] = []
        next_url: Optional[str] = url
        next_params: Optional[dict] = params
        for page in range(MAX_PAGES):
            payload = self.t.get_json(next_url, next_params)
            if not isinstance(payload, dict) or "value" not in payload:
                raise ConnectorError("syke", f"{entity}: response has no 'value' list", url=url)
            rows.extend(payload["value"])
            link = payload.get("odata.nextLink") or payload.get("@odata.nextLink")
            debug("syke %s page %d rows=%d next=%s", entity, page, len(payload["value"]), bool(link))
            if not link:
                return rows, url
            next_url = link if link.startswith("http") else self.base + link.lstrip("/")
            next_params = None
        raise ConnectorError("syke", f"{entity}: more than {MAX_PAGES} pages", url=url,
                             hint="Shorten the date range.")

    def stations(self) -> SourceResult[list[HydroStation]]:
        def run():
            if self._stations is None:
                rows, _ = self._paged("Paikka", {"$select": "Paikka_Id,Nro,Nimi,PaaVesalNimi,KoordErTmIta,KoordErTmPohj"})
                self._stations = [parse_station(r) for r in rows]
            return SourceResult(self._stations, Provenance.build(
                LICENCE, source="Syke", dataset="Hydrology stations (Paikka)", url=self.base + "Paikka"))
        return guarded("syke", run)

    def nearest_stations(self, lat: float, lon: float, limit: int = 5,
                         series: Series | None = None) -> SourceResult[list[HydroStation]]:
        """Nearest stations. With ``series``, keep only stations that have that series in the last year."""
        def run():
            res = self.stations()
            if not res.ok:
                return res
            rows = []
            for s in res.data or []:
                if s.lat is None or s.lon is None:
                    continue
                s.distanceKm = round(haversine_km(lat, lon, s.lat, s.lon), 1)
                rows.append(s)
            rows.sort(key=lambda s: s.distanceKm)
            if series:
                since = _iso(date(date.today().year - 1, 1, 1))
                kept = []
                for s in rows[: limit * 6]:
                    probe = self.t.get_json(self.base + series, {
                        "$filter": f"Paikka_Id eq {s.id} and Aika ge datetime'{since}'", "$top": "1"})
                    if isinstance(probe, dict) and probe.get("value"):
                        kept.append(s)
                    if len(kept) >= limit:
                        break
                rows = kept
            return SourceResult(rows[:limit], res.provenance)
        return guarded("syke", run)

    def series(self, entity: Series, station_id: int, start: date | datetime,
               end: date | datetime) -> SourceResult[list[HydroValue]]:
        def run():
            if end < start:
                raise ConnectorError("syke", "end is before start")
            flt = (f"Paikka_Id eq {int(station_id)} and Aika ge datetime'{_iso(start)}' "
                   f"and Aika le datetime'{_iso(end, end=True)}'")
            rows, url = self._paged(entity, {"$filter": flt, "$orderby": "Aika asc"})
            values = []
            for r in rows:
                v = r.get("Arvo")
                try:
                    v = None if v in (None, "") else float(v)
                except (TypeError, ValueError):
                    v = None
                values.append(HydroValue(time=str(r.get("Aika")), value=v, quality=r.get("Laatu")))
            return SourceResult(values, Provenance.build(
                LICENCE, source="Syke", dataset=f"{entity} at station {station_id}", url=url, payload=rows,
                notes=[f"Unit: {UNITS.get(entity, 'see Suure entity')}.", "Recent values may be unchecked."]))
        return guarded("syke", run)



# ------------------------------------------------------------------------------------------ data hub
def hub_capabilities():
    """Snow water equivalent (LumiPiste) and pan evaporation (Haihdunta) for the unified data layer.
    Discharge and water level are wrapped in data_sources.hub.adapters_fi."""
    from dataclasses import asdict
    from datetime import timedelta

    from data_sources.hub import Capability, Payload, Tier, Variable, register_variable

    from .region import covered

    register_variable(Variable("hydrology.snow", "Snow water equivalent", "value", "mm", ttl_s=6 * 3600,
                               description="Nearest Syke snow course: snow water equivalent series."))
    register_variable(Variable("hydrology.evaporation", "Pan evaporation", "value", "mm", ttl_s=6 * 3600,
                               description="Nearest Syke evaporation pan: daily evaporation series."))
    conn = SykeConnector()

    def series(entity: Series, default_days: int):
        def fetch(q) -> Payload:
            near = conn.nearest_stations(q.lat, q.lon, limit=1, series=entity)
            if not near.ok:
                raise ConnectorError("syke", near.error["message"], url=near.error.get("url"))
            if not near.data:
                return Payload(None, [near.provenance.as_dict()] if near.provenance else [])
            st = near.data[0]
            end = q.end or date.today()
            start = q.start or end - timedelta(days=int(q.param("days", default_days)))
            vals = conn.series(entity, st.id, start, end)
            if not vals.ok:
                raise ConnectorError("syke", vals.error["message"], url=vals.error.get("url"))
            prov = [p.as_dict() for p in (near.provenance, vals.provenance) if p]
            warn = [{"code": "station_far", "message": f"Nearest {entity} station is {st.distanceKm} km away."}] \
                if (st.distanceKm or 0) > 50 else []
            return Payload({"station": {"id": st.id, "name": st.name, "lat": st.lat, "lon": st.lon,
                                        "distanceKm": st.distanceKm}, "unit": UNITS[entity],
                            "values": [asdict(v) for v in vals.data or []]}, prov, warn)
        return fetch

    meta = dict(institute="Finnish Environment Institute (Syke)", licence="CC BY 4.0", coverage=covered, docs=BASE)
    return [
        Capability("syke", "hydrology.snow", Tier.NATIONAL, "observed", series("LumiPiste", 120),
                   label="Syke snow courses (snow water equivalent)", quality=0.85, **meta),
        Capability("syke", "hydrology.evaporation", Tier.NATIONAL, "observed", series("Haihdunta", 30),
                   label="Syke evaporation pans", quality=0.8, **meta),
    ]
