"""Mapped context for a field: rules and risks that come from where the field lies.

Analogy: these layers are transparent sheets laid over the farm map. For each sheet we ask one question,
"is the field under a coloured patch?", and if yes, what the patch says.

| Check                     | Why it matters for the advice                                   | Service (checked 2026-12-17)                 |
|---------------------------|-----------------------------------------------------------------|----------------------------------------------|
| Groundwater area          | Limits on manure, fertiliser and pesticide use; water abstraction | GTK-hosted ArcGIS: TaustaAineisto/Pohjavesialueet layer 0 (Syke data) |
| Natura 2000 site          | Nature protection rules; extra permits for drainage or clearing  | GTK-hosted ArcGIS: Tukes/TUKES_UUSI layer 11 |
| Acid sulfate soils        | Deep ditching or drainage can release acidity and metals         | GTK Maapera WFS: happamat_sulfaattimaat_250k_alueet |
| Studied peat area         | Peat fields: high N mineralisation, frost, subsidence            | GTK Maapera WFS: tutkitut_turvealueet          |

Groundwater areas are Syke's classification (classes 1, 2, 1E, 2E, E); the copy we query is served by GTK.
Licences: Syke and GTK open data are CC BY 4.0.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Callable, Optional

from . import http
from .tm35fin import to_tm35fin

log = logging.getLogger("data_sources.context_fi")

ARCGIS = "https://gtkdata.gtk.fi/arcgis/rest/services"
GTK_WFS = "https://gtkdata.gtk.fi/arcgis/services/Rajapinnat/GTK_Maapera_WFS/MapServer/WFSServer"
GROUNDWATER_LAYER = f"{ARCGIS}/TaustaAineisto/Pohjavesialueet/MapServer/0/query"
NATURA_LAYER = f"{ARCGIS}/Tukes/TUKES_UUSI/MapServer/11/query"
ACID_SULFATE_TYPE = "Rajapinnat_GTK_Maapera_WFS:happamat_sulfaattimaat_250k_alueet"
PEAT_TYPE = "Rajapinnat_GTK_Maapera_WFS:tutkitut_turvealueet"

GW_CLASSES = {"1": "Important groundwater area for water supply", "2": "Groundwater area suitable for water supply",
              "1E": "Important for water supply; a surface water or terrestrial ecosystem depends on it",
              "2E": "Suitable for water supply; a surface water or terrestrial ecosystem depends on it",
              "E": "A surface water or terrestrial ecosystem depends on it"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _prov(source: str, dataset: str, url: str, attribution: str) -> dict:
    return {"source": source, "dataset": dataset, "url": url, "license": "CC BY 4.0", "attribution": attribution,
            "retrievedAt": _now(), "cache": {"hit": False, "ageSeconds": 0}, "notes": []}


def arcgis_point_query(url: str, lat: float, lon: float, out_fields: str = "*", buffer_m: float = 0,
                       provider: str = "ArcGIS") -> list[dict]:
    """Attributes of every feature of an ArcGIS MapServer layer that contains (or lies within buffer of) a point."""
    e, n = to_tm35fin(lat, lon)
    params = {"geometry": f"{e:.1f},{n:.1f}", "geometryType": "esriGeometryPoint", "inSR": "3067",
              "spatialRel": "esriSpatialRelIntersects", "outFields": out_fields, "returnGeometry": "false",
              "f": "json"}
    if buffer_m:
        params.update({"distance": str(buffer_m), "units": "esriSRUnit_Meter"})
    body = http.get(provider, url, params, as_json=True, ttl_s=86400)
    if isinstance(body, dict) and "error" in body:
        err = body["error"]
        raise http.ProviderError(provider, f"ArcGIS error {err.get('code')}: {err.get('message')} "
                                           f"{'; '.join(err.get('details') or [])}", url)
    if not isinstance(body, dict) or "features" not in body:
        raise http.ProviderError(provider, "ArcGIS answer has no 'features'", url)
    return [f.get("attributes", {}) for f in body["features"]]


def wfs_point_properties(type_name: str, lat: float, lon: float, half_m: float = 10) -> list[dict]:
    """Properties of GTK WFS features in a small box around a point (GeoJSON output)."""
    e, n = to_tm35fin(lat, lon)
    body = http.get("GTK", GTK_WFS, {
        "service": "WFS", "version": "2.0.0", "request": "GetFeature", "typeNames": type_name, "count": "5",
        "outputFormat": "GEOJSON",
        "bbox": f"{e - half_m:.0f},{n - half_m:.0f},{e + half_m:.0f},{n + half_m:.0f},urn:ogc:def:crs:EPSG::3067"},
        as_json=True, ttl_s=86400)
    if not isinstance(body, dict) or "features" not in body:
        raise http.ProviderError("GTK", f"WFS answer for {type_name} is not GeoJSON", GTK_WFS)
    return [f.get("properties") or {} for f in body["features"]]


def groundwater_area(lat: float, lon: float) -> dict:
    rows = arcgis_point_query(GROUNDWATER_LAYER, lat, lon,
                              "PvAlueNimi,PvAlueTunn,PvAlueLuok,KuntaNimi,TilaMaara,TilaKemia,RiskiArvio,URL_PovetL",
                              provider="Syke/GTK")
    if not rows:
        return {"inside": False, "name": None, "class": None}
    r = rows[0]
    cls = str(r.get("PvAlueLuok") or "").strip() or None
    return {"inside": True, "name": r.get("PvAlueNimi"), "id": r.get("PvAlueTunn"), "class": cls,
            "classText": GW_CLASSES.get(cls or "", None), "municipality": r.get("KuntaNimi"),
            "quantitativeStatus": r.get("TilaMaara"), "chemicalStatus": r.get("TilaKemia"),
            "atRisk": r.get("RiskiArvio"), "link": r.get("URL_PovetL")}


def natura_site(lat: float, lon: float, buffer_m: float = 0) -> dict:
    rows = arcgis_point_query(NATURA_LAYER, lat, lon, "NAME,CODE_NO,CATEGORY,AREA_HA", buffer_m, provider="Tukes/Syke")
    if not rows:
        return {"inside": False, "name": None}
    r = rows[0]
    return {"inside": True, "name": r.get("NAME"), "code": r.get("CODE_NO"), "category": r.get("CATEGORY"),
            "areaHa": r.get("AREA_HA"), "withinBufferM": buffer_m or None}


def acid_sulfate(lat: float, lon: float) -> dict:
    props = wfs_point_properties(ACID_SULFATE_TYPE, lat, lon)
    if not props:
        return {"mapped": False, "probability": None}
    p = props[0]
    text = next((str(v) for k, v in p.items() if "TODENN" in k.upper() or "LUOKKA" in k.upper()), None)
    return {"mapped": True, "probability": text,
            "properties": {k: v for k, v in p.items() if k not in ("SHAPE.AREA", "SHAPE.LEN", "GmlID")}}


def peat_area(lat: float, lon: float) -> dict:
    props = wfs_point_properties(PEAT_TYPE, lat, lon)
    if not props:
        return {"inside": False, "name": None}
    p = props[0]
    name = next((p[k] for k in p if k.upper() in ("NIMI", "SUON_NIMI", "SUONIMI", "NAME")), None)
    return {"inside": True, "name": name,
            "properties": {k: v for k, v in p.items() if k not in ("SHAPE.AREA", "SHAPE.LEN", "GmlID")}}


CHECKS: dict[str, tuple[Callable[[float, float], dict], tuple[str, str, str, str]]] = {
    "groundwaterArea": (groundwater_area, ("Syke (via GTK)", "Groundwater areas", GROUNDWATER_LAYER,
                                           "Finnish Environment Institute (Syke)")),
    "natura2000": (natura_site, ("Syke (via GTK/Tukes)", "Natura 2000 sites", NATURA_LAYER,
                                 "Finnish Environment Institute (Syke)")),
    "acidSulfateSoil": (acid_sulfate, ("GTK", "Acid sulfate soils 1:250 000", GTK_WFS,
                                       "Geological Survey of Finland (GTK)")),
    "peatArea": (peat_area, ("GTK", "Studied peat areas", GTK_WFS, "Geological Survey of Finland (GTK)")),
}


def field_context(lat: float, lon: float, only: Optional[list[str]] = None) -> dict:
    """Run every check; one failing service gives a warning, not an error for the whole answer."""
    data: dict[str, Any] = {}
    provenance, warnings = [], []
    for key, (fn, (src, ds, url, attr)) in CHECKS.items():
        if only and key not in only:
            continue
        try:
            data[key] = fn(lat, lon)
            provenance.append(_prov(src, ds, url, attr))
        except http.ProviderError as exc:
            log.warning("context check %s failed: %s", key, exc)
            data[key] = None
            warnings.append({"code": f"{key}_unavailable", "message": str(exc)})
    return {"data": data, "provenance": provenance, "warnings": warnings}
