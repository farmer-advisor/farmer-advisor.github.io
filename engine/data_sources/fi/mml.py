"""National Land Survey of Finland (Maanmittauslaitos, MML) geocoding.

Docs:    https://www.maanmittauslaitos.fi/en/node/11625 (Geocoding API, Pelias based)
Licence: CC BY 4.0, attribution "National Land Survey of Finland".
Key:     free API key from the MML open data portal. Set MML_API_KEY. Without it, the offline
         gazetteer in places.py is used.

VERIFY ON FIRST LIVE RUN: the API returns GeoJSON. If it ignores the crs parameter and returns
ETRS-TM35FIN metres, coordinates are converted automatically (see _to_wgs84).
"""
from __future__ import annotations

import os

from . import http
from .tm35fin import from_tm35fin

URL = "https://avoin-paikkatieto.maanmittauslaitos.fi/geocoding/v2/pelias/search"


def _to_wgs84(x: float, y: float) -> tuple[float, float]:
    if abs(x) > 180 or abs(y) > 90:  # metres, so TM35FIN
        return from_tm35fin(x, y)
    return y, x


def parse(geojson: dict) -> list[dict]:
    out = []
    for f in geojson.get("features", []):
        x, y = f["geometry"]["coordinates"][:2]
        lat, lon = _to_wgs84(x, y)
        p = f.get("properties", {})
        label = p.get("label") or p.get("name") or "Unnamed place"
        out.append({"label": label, "name": p.get("name", label), "region": p.get("label:municipality") or
                    p.get("municipality"), "lat": round(lat, 5), "lon": round(lon, 5), "source": "MML geocoding"})
    return out


def search(text: str, size: int = 8, api_key: str | None = None) -> list[dict]:
    key = api_key or os.getenv("MML_API_KEY")
    if not key:
        raise http.ProviderError("MML", "MML_API_KEY is not set")
    data = http.get("MML", URL, {"text": text, "sources": "geographic-names,addresses", "lang": "fin",
                                 "size": size, "crs": "http://www.opengis.net/def/crs/EPSG/0/4326",
                                 "api-key": key}, as_json=True, ttl_s=86400)
    return parse(data)
