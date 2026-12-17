"""Finnish Food Authority (Ruokavirasto) field parcels, through its INSPIRE WFS.

What it gives the advisor: the real field (kasvulohko) a farmer stands on, its boundary, area, declared crop
and organic status. That turns "my field near Liminka" into a polygon and a crop code in one call, so the farmer
does not have to draw the boundary by hand.

Analogy: the WFS is a map drawer with one folder per year. ``typeNames`` picks the folder, ``bbox`` cuts out
the piece of map we want, and every sheet that falls inside comes back as a GeoJSON feature.

Endpoint  https://inspire.ruokavirasto-awsa.com/geoserver/wfs  (WFS 2.0.0, checked 2026-12-17)
CRS       EPSG:3067 (ETRS-TM35FIN) only. We convert points to TM35FIN before querying.
Formats   application/json works.
Licence   CC BY 4.0. Credit "Source: Finnish Food Authority (Ruokavirasto)".
Layers    inspire:LandUse.ExistingLandUse.GSAAAgriculturalParcel.<YEAR>   declared crop parcels (kasvulohkot)
          inspire:LC.LandCoverSurfaces.LPIS.<YEAR>                        reference parcels (peruslohkot)
          inspire:LandUse.ExistingLandUse.AgriculturalArea.<YEAR>          agricultural area
          inspire:LC.LandCoverSurfaces.LPISLandscapeFeature.<YEAR>         landscape features
          Years 2020-2025 were published on 2026-12-17. The year after harvest is usually added in spring.
GSAA properties seen: TUNNUS, VUOSI, PERUSLOHKOTUNNUS, LOHKONUMERO, PINTA_ALA (ha), KASVIKOODI,
          KASVIKOODI_SELITE_FI, KASVIKOODI_SELITE_SV, LUOMUVILJELY (0/1), VIRKISTYSPVM.
Privacy   The open layers carry no farmer identity. Do not join them with other data to identify a person.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Literal, Optional

from ._shared import (CC_BY_4, ConnectorError, Licence, Provenance, SourceResult, Transport, debug,
                      default_transport, guarded, in_finland, point_in_polygon, ring_area, ring_centroid,
                      tm35fin_to_wgs84, wgs84_to_tm35fin)

WFS = "https://inspire.ruokavirasto-awsa.com/geoserver/wfs"
LICENCE = Licence("CC BY 4.0", CC_BY_4, "Source: Finnish Food Authority (Ruokavirasto)")
LAYERS = {
    "crop_parcel": "inspire:LandUse.ExistingLandUse.GSAAAgriculturalParcel.{year}",
    "reference_parcel": "inspire:LC.LandCoverSurfaces.LPIS.{year}",
    "agricultural_area": "inspire:LandUse.ExistingLandUse.AgriculturalArea.{year}",
    "landscape_feature": "inspire:LC.LandCoverSurfaces.LPISLandscapeFeature.{year}",
}
FIRST_YEAR = 2020
LayerKind = Literal["crop_parcel", "reference_parcel", "agricultural_area", "landscape_feature"]
MAX_FEATURES = 500


@dataclass
class FieldParcel:
    """One declared crop parcel (kasvulohko). Geometry stays in EPSG:3067; ``centroid`` is WGS84."""
    id: str
    year: int
    referenceParcelId: Optional[str]
    parcelNumber: Optional[int]
    areaHa: Optional[float]
    cropCode: Optional[str]
    cropNameFi: Optional[str]
    cropNameSv: Optional[str]
    organic: Optional[bool]
    updated: Optional[str]
    geometry3067: dict
    centroid: tuple[float, float]
    computedAreaHa: Optional[float] = None
    properties: dict = field(default_factory=dict)

    def contains(self, easting: float, northing: float) -> bool:
        g = self.geometry3067
        if g.get("type") == "Polygon":
            return point_in_polygon(easting, northing, g["coordinates"])
        if g.get("type") == "MultiPolygon":
            return any(point_in_polygon(easting, northing, poly) for poly in g["coordinates"])
        return False

    def wgs84_polygon(self) -> dict:
        """Outer ring(s) as a GeoJSON Polygon in lon/lat, ready for the app's FieldConfig.boundary."""
        g = self.geometry3067
        polys = [g["coordinates"]] if g.get("type") == "Polygon" else g.get("coordinates", [])
        if not polys:
            return {"type": "Polygon", "coordinates": []}
        largest = max(polys, key=lambda p: ring_area(p[0]))
        ring = []
        for x, y, *_ in largest[0]:
            lat, lon = tm35fin_to_wgs84(x, y)
            ring.append((round(lon, 7), round(lat, 7)))
        return {"type": "Polygon", "coordinates": [ring]}


def _bool01(v: Any) -> Optional[bool]:
    if v in (None, ""):
        return None
    return str(v).strip() in ("1", "true", "True", "K", "k")


def _float(v: Any) -> Optional[float]:
    try:
        return None if v in (None, "") else float(v)
    except (TypeError, ValueError):
        return None


def parse_parcel(feature: dict) -> FieldParcel:
    p = feature.get("properties") or {}
    geom = feature.get("geometry") or {}
    if geom.get("type") == "Polygon":
        shell = geom["coordinates"][0]
        area_m2 = ring_area(shell) - sum(ring_area(h) for h in geom["coordinates"][1:])
    elif geom.get("type") == "MultiPolygon":
        shell = max((poly[0] for poly in geom["coordinates"]), key=ring_area)
        area_m2 = sum(ring_area(poly[0]) - sum(ring_area(h) for h in poly[1:]) for poly in geom["coordinates"])
    else:
        raise ConnectorError("ruokavirasto", f"unexpected geometry {geom.get('type')!r} in {feature.get('id')}")
    cx, cy = ring_centroid(shell[:-1] if shell[0] == shell[-1] else shell)
    lat, lon = tm35fin_to_wgs84(cx, cy)
    code = p.get("KASVIKOODI")
    return FieldParcel(
        id=str(feature.get("id")), year=int(p.get("VUOSI") or 0),
        referenceParcelId=(str(p["PERUSLOHKOTUNNUS"]) if p.get("PERUSLOHKOTUNNUS") is not None else None),
        parcelNumber=(int(p["LOHKONUMERO"]) if p.get("LOHKONUMERO") not in (None, "") else None),
        areaHa=_float(p.get("PINTA_ALA")), cropCode=(str(code) if code is not None else None),
        cropNameFi=p.get("KASVIKOODI_SELITE_FI"), cropNameSv=p.get("KASVIKOODI_SELITE_SV"),
        organic=_bool01(p.get("LUOMUVILJELY")), updated=p.get("VIRKISTYSPVM"), geometry3067=geom,
        centroid=(round(lat, 6), round(lon, 6)), computedAreaHa=round(area_m2 / 10_000, 3), properties=p)


class RuokavirastoConnector:
    def __init__(self, transport: Transport | None = None):
        self.t = transport or default_transport("ruokavirasto")

    @staticmethod
    def latest_year(today: date | None = None) -> int:
        """Parcel data of year Y is normally published in spring of Y+1."""
        today = today or date.today()
        return today.year - 1 if today.month >= 6 else today.year - 2

    def _get_features(self, layer: str, bbox: tuple[float, float, float, float], limit: int) -> tuple[dict, str]:
        params = {"service": "WFS", "version": "2.0.0", "request": "GetFeature", "typeNames": layer,
                  "outputFormat": "application/json", "count": str(min(limit, MAX_FEATURES)),
                  "bbox": ",".join(f"{v:.1f}" for v in bbox) + ",urn:ogc:def:crs:EPSG::3067"}
        debug("ruokavirasto GetFeature %s", params)
        payload = self.t.get_json(WFS, params)
        if not isinstance(payload, dict) or payload.get("type") != "FeatureCollection":
            raise ConnectorError("ruokavirasto", "response is not a GeoJSON FeatureCollection", url=WFS,
                                 hint=f"Check that layer {layer} exists (GetCapabilities).")
        return payload, WFS

    def parcels_in_bbox(self, bbox3067: tuple[float, float, float, float], year: int | None = None,
                        limit: int = 200) -> SourceResult[list[FieldParcel]]:
        """Crop parcels intersecting a TM35FIN box (minE, minN, maxE, maxN)."""
        def run():
            y = year or self.latest_year()
            if y < FIRST_YEAR:
                raise ConnectorError("ruokavirasto", f"no open parcel layer before {FIRST_YEAR}")
            payload, url = self._get_features(LAYERS["crop_parcel"].format(year=y), bbox3067, limit)
            parcels = [parse_parcel(f) for f in payload.get("features", [])]
            notes = [f"Parcels declared for {y}.", "Areas in hectares; geometry in EPSG:3067."]
            if len(parcels) >= limit:
                notes.append(f"Result capped at {limit} parcels; narrow the box for a complete list.")
            return SourceResult(parcels, Provenance.build(LICENCE, source="Ruokavirasto",
                                dataset=f"GSAA agricultural parcels {y}", url=url, payload=payload, notes=notes))
        return guarded("ruokavirasto", run)

    def parcel_at(self, lat: float, lon: float, year: int | None = None,
                  search_m: float = 150) -> SourceResult[Optional[FieldParcel]]:
        """The crop parcel containing a point, or the nearest one within ``search_m`` metres."""
        def run():
            if not in_finland(lat, lon):
                raise ConnectorError("ruokavirasto", "point is outside Finland")
            e, n = wgs84_to_tm35fin(lat, lon)
            res = self.parcels_in_bbox((e - search_m, n - search_m, e + search_m, n + search_m), year, limit=100)
            if not res.ok:
                return res
            parcels = res.data or []
            hit = next((p for p in parcels if p.contains(e, n)), None)
            note = "Point lies inside the parcel."
            if hit is None and parcels:
                def dist(p: FieldParcel) -> float:
                    pe, pn = wgs84_to_tm35fin(*p.centroid)
                    return ((pe - e) ** 2 + (pn - n) ** 2) ** 0.5
                hit = min(parcels, key=dist)
                note = f"No parcel contains the point; nearest parcel centre is {dist(hit):.0f} m away."
            elif hit is None:
                note = f"No declared parcel within {search_m:.0f} m."
            prov = res.provenance
            if prov:
                prov.notes.append(note)
            return SourceResult(hit, prov)
        return guarded("ruokavirasto", run)
