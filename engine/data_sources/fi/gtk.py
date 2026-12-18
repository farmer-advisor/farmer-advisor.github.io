"""Geological Survey of Finland (GTK) soil map (maaperäkartta), via WFS.

Service: https://gtkdata.gtk.fi/arcgis/services/Rajapinnat/GTK_Maapera_WFS/MapServer/WFSServer
Licence: GTK open licence (CC BY 4.0 for open layers). Check the layer's own terms.

Layer names were read from the live GetCapabilities on 2026-12-17: maapera_20k_maalajit (1:20 000, best
detail, not everywhere), maapera_50k_maalajit, maapera_100k_maalajit and maapera_200k_maalajit (whole
country). soil_at tries them from finest to coarsest; GTK_SOIL_LAYER pins one. Areas the 1:20 000 map does not
cover come back as "Kartoittamaton" (unmapped), which matches no soil class, so the next scale is tried.
The map describes the soil below the plough layer and is coarse for single fields, so the grower's
own soil test class (viljavuustutkimus) is always preferred when given.
"""
from __future__ import annotations

import os

from defusedxml import ElementTree as ET

from fieldwater.soils import class_from_gtk_name

from . import http
from .tm35fin import to_tm35fin

WFS = "https://gtkdata.gtk.fi/arcgis/services/Rajapinnat/GTK_Maapera_WFS/MapServer/WFSServer"
LAYERS = tuple(f"Rajapinnat_GTK_Maapera_WFS:maapera_{scale}_maalajit" for scale in ("20k", "50k", "200k"))
DEFAULT_LAYER = LAYERS[-1]


def parse_soil_names(xml_text: str) -> list[str]:
    """Every text value in the answer that names a known soil type, in document order."""
    try:
        root = ET.fromstring(xml_text.encode())
    except ET.ParseError as exc:
        raise http.ProviderError("GTK", f"unreadable XML: {exc}") from exc
    if root.tag.endswith("ExceptionReport"):
        raise http.ProviderError("GTK", " ".join(root.itertext()).strip()[:400])
    names = []
    for el in root.iter():
        text = (el.text or "").strip()
        if 2 < len(text) < 60 and class_from_gtk_name(text):
            names.append(text)
    return names


def soil_at(lat: float, lon: float) -> dict:
    """{"gtkName": ..., "soilClass": ..., "layer": ...} for the finest map polygon at the point."""
    e, n = to_tm35fin(lat, lon)
    pinned = os.getenv("GTK_SOIL_LAYER")
    errors = []
    for layer in ((pinned,) if pinned else LAYERS):
        try:
            text = http.get("GTK", WFS, {
                "service": "WFS", "version": "2.0.0", "request": "GetFeature", "typeNames": layer, "count": "3",
                "bbox": f"{e - 25:.0f},{n - 25:.0f},{e + 25:.0f},{n + 25:.0f},urn:ogc:def:crs:EPSG::3067"},
                ttl_s=86400)
            names = parse_soil_names(text)
        except http.ProviderError as exc:  # debugging aid: keep every layer's error for the final message
            errors.append(f"{layer.split(':')[-1]}: {exc}")
            continue
        if names:
            return {"gtkName": names[0], "soilClass": class_from_gtk_name(names[0]), "layer": layer}
        errors.append(f"{layer.split(':')[-1]}: no soil type at this point")
    raise http.ProviderError("GTK", "; ".join(errors)[:500] or "no soil type found at this point")
