"""Geological Survey of Finland (GTK) soil map (maaperäkartta), via WFS.

Service: https://gtkdata.gtk.fi/arcgis/services/Rajapinnat/GTK_Maapera_WFS/MapServer/WFSServer
Licence: GTK open licence (CC BY 4.0 for open layers). Check the layer's own terms.

VERIFY ON FIRST LIVE RUN: the feature type name differs between the 1:20 000 and 1:200 000 maps.
Run scripts/check_live_sources.py, which lists the feature types; then set GTK_SOIL_LAYER.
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
DEFAULT_LAYER = "Rajapinnat_GTK_Maapera_WFS:Maapera_200k_pintamaalajit"  # ASSUMPTION, see VERIFY above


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
    """{"gtkName": ..., "soilClass": ...} for the map polygon at the point."""
    e, n = to_tm35fin(lat, lon)
    text = http.get("GTK", WFS, {
        "service": "WFS", "version": "2.0.0", "request": "GetFeature",
        "typeNames": os.getenv("GTK_SOIL_LAYER", DEFAULT_LAYER), "count": "3",
        "bbox": f"{e - 25:.0f},{n - 25:.0f},{e + 25:.0f},{n + 25:.0f},urn:ogc:def:crs:EPSG::3067"}, ttl_s=86400)
    names = parse_soil_names(text)
    if not names:
        raise http.ProviderError("GTK", "no soil type found at this point")
    return {"gtkName": names[0], "soilClass": class_from_gtk_name(names[0])}
