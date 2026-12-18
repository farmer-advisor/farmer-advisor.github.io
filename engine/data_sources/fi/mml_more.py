"""More National Land Survey of Finland (MML) open services: elevation and property parcels.

What it gives the advisor:
- elevation and slope around a field from the 2 m elevation model (runoff, frost pockets, wet hollows)
- the property unit (kiinteistö) and parcel (palsta) at a point, to name the field the way the farmer knows it

Both need a free MML API key in MML_API_KEY (the same one place search uses). The key goes in the
``api-key`` URL parameter. Licence: MML open data CC BY 4.0, credit "National Land Survey of Finland".

Endpoints (from MML service pages, 2026-12-17):
  Elevation WCS 2.0.1   https://avoin-karttakuva.maanmittauslaitos.fi/ortokuvat-ja-korkeusmallit/wcs/v2
                        resolutions 2..512 m, GeoTIFF or ASCII Grid.
  Cadastral features    https://avoin-paikkatieto.maanmittauslaitos.fi/kiinteisto-avoin/simple-features/v3/
                        OGC API Features; products include "Palstan sijaintitiedot" and
                        "Kiinteistötunnuksen sijaintitiedot".
VERIFY ON FIRST LIVE RUN: the coverage id and the collection ids were not visible without a key. Both are
discovered at run time (GetCapabilities and /collections), and can be pinned with MML_DEM_COVERAGE,
MML_DEM_FORMAT and MML_PARCEL_COLLECTION. scripts/check_live_sources.py prints what it found.
"""
from __future__ import annotations

import math
import os
import re
from datetime import datetime, timezone
from typing import Optional

from defusedxml import ElementTree as ET

from . import http
from .tm35fin import to_tm35fin

WCS = "https://avoin-karttakuva.maanmittauslaitos.fi/ortokuvat-ja-korkeusmallit/wcs/v2"
FEATURES = "https://avoin-paikkatieto.maanmittauslaitos.fi/kiinteisto-avoin/simple-features/v3"


def _key() -> str:
    key = os.getenv("MML_API_KEY", "").strip()
    if not key:
        raise http.ProviderError("MML", "MML_API_KEY is not set; get a free key from the MML open data service")
    return key


def provenance(dataset: str, url: str, notes: list[str] | None = None) -> dict:
    return {"source": "MML", "dataset": dataset, "url": url, "license": "CC BY 4.0",
            "attribution": "National Land Survey of Finland", "retrievedAt": datetime.now(timezone.utc).isoformat(),
            "cache": {"hit": False, "ageSeconds": 0}, "notes": notes or []}


# ------------------------------------------------------------------------------------------ elevation
def coverage_ids(capabilities_xml: str) -> list[str]:
    root = ET.fromstring(capabilities_xml.encode())
    ids = [el.text.strip() for el in root.iter() if el.tag.endswith("CoverageId") and el.text]
    return ids


def pick_dem(ids: list[str]) -> Optional[str]:
    """Prefer the finest elevation model (korkeusmalli, 2 m) over orthophotos."""
    dem = [i for i in ids if "korkeus" in i.lower() or "dem" in i.lower() or "elev" in i.lower()]
    if not dem:
        return None
    def res(i: str) -> float:
        m = re.search(r"(\d+)\s*m", i.lower())
        return float(m.group(1)) if m else 999.0
    return min(dem, key=res)


def parse_ascii_grid(text: str) -> tuple[dict, list[list[Optional[float]]]]:
    """ESRI ASCII Grid -> (header, rows top to bottom). NODATA cells become None."""
    lines = [l for l in text.strip().splitlines() if l.strip()]
    header: dict[str, float] = {}
    i = 0
    while i < len(lines) and re.match(r"^[A-Za-z_]+\s", lines[i]):
        k, v = lines[i].split()[:2]
        header[k.lower()] = float(v)
        i += 1
    if "ncols" not in header or "nrows" not in header:
        raise http.ProviderError("MML", "elevation answer is not an ASCII grid", WCS)
    nodata = header.get("nodata_value")
    cells = [float(x) for l in lines[i:] for x in l.split()]
    ncols = int(header["ncols"])
    grid = [[None if (nodata is not None and v == nodata) else v for v in cells[r * ncols:(r + 1) * ncols]]
            for r in range(int(header["nrows"]))]
    return header, grid


def terrain_stats(header: dict, grid: list[list[Optional[float]]]) -> dict:
    vals = [v for row in grid for v in row if v is not None]
    if not vals:
        raise http.ProviderError("MML", "elevation grid has no data at this point")
    size = header.get("cellsize", 2.0)
    slopes = []
    for r in range(1, len(grid) - 1):
        for c in range(1, len(grid[0]) - 1):
            z = [grid[r][c - 1], grid[r][c + 1], grid[r - 1][c], grid[r + 1][c]]
            if None in z:
                continue
            dzdx = (z[1] - z[0]) / (2 * size)
            dzdy = (z[3] - z[2]) / (2 * size)
            slopes.append(math.degrees(math.atan(math.hypot(dzdx, dzdy))))
    mid = grid[len(grid) // 2][len(grid[0]) // 2]
    return {"elevationM": round(mid if mid is not None else sum(vals) / len(vals), 2),
            "minM": round(min(vals), 2), "maxM": round(max(vals), 2), "reliefM": round(max(vals) - min(vals), 2),
            "meanSlopeDeg": round(sum(slopes) / len(slopes), 2) if slopes else None,
            "maxSlopeDeg": round(max(slopes), 2) if slopes else None, "cellSizeM": size}


def elevation(lat: float, lon: float, half_m: float = 50) -> dict:
    """Elevation and slope in a box of 2*half_m around the point, from the finest MML elevation model."""
    key = _key()
    coverage = os.getenv("MML_DEM_COVERAGE")
    if not coverage:
        caps = http.get("MML", WCS, {"service": "WCS", "request": "GetCapabilities", "api-key": key}, ttl_s=86400)
        coverage = pick_dem(coverage_ids(caps))
        if not coverage:
            raise http.ProviderError("MML", "no elevation coverage in WCS capabilities; set MML_DEM_COVERAGE", WCS)
    e, n = to_tm35fin(lat, lon)
    fmt = os.getenv("MML_DEM_FORMAT", "text/plain")
    text = http.get("MML", WCS, [  # repeated 'subset' keys need a list of pairs
        ("service", "WCS"), ("version", "2.0.1"), ("request", "GetCoverage"), ("coverageId", coverage),
        ("subset", f"E({e - half_m:.0f},{e + half_m:.0f})"), ("subset", f"N({n - half_m:.0f},{n + half_m:.0f})"),
        ("format", fmt), ("api-key", key)], ttl_s=86400)
    if text.lstrip().startswith("<"):
        raise http.ProviderError("MML", "WCS answered XML, probably an exception: " + text[:300], WCS)
    header, grid = parse_ascii_grid(text)
    return {**terrain_stats(header, grid), "coverage": coverage,
            "provenance": [provenance("Elevation model", WCS, [f"Coverage {coverage}, box {2 * half_m:.0f} m"])]}


# ------------------------------------------------------------------------------------------ parcels
def pick_collection(collections: dict, words: tuple[str, ...] = ("palsta",)) -> Optional[str]:
    for c in collections.get("collections", []):
        text = f"{c.get('id', '')} {c.get('title', '')}".lower()
        if any(w in text for w in words) and "projisoi" not in text:
            return c.get("id")
    return None


def property_at(lat: float, lon: float) -> dict:
    """The property parcel (palsta) containing the point: property id (kiinteistötunnus) and properties."""
    key = _key()
    coll = os.getenv("MML_PARCEL_COLLECTION")
    if not coll:
        coll = pick_collection(http.get("MML", f"{FEATURES}/collections", {"api-key": key, "f": "json"},
                                        as_json=True, ttl_s=86400))
        if not coll:
            raise http.ProviderError("MML", "no parcel (palsta) collection found; set MML_PARCEL_COLLECTION", FEATURES)
    d = 0.0002
    url = f"{FEATURES}/collections/{coll}/items"
    body = http.get("MML", url, {"api-key": key, "f": "json", "limit": "10",
                                 "bbox": f"{lon - d:.6f},{lat - d:.6f},{lon + d:.6f},{lat + d:.6f}"},
                    as_json=True, ttl_s=86400)
    feats = (body or {}).get("features") or []
    if not feats:
        return {"found": False, "provenance": [provenance("Property parcels", url)]}
    props = feats[0].get("properties") or {}
    pid = next((props[k] for k in props if "kiinteistotunnus" in k.lower()), None)
    return {"found": True, "propertyId": pid, "properties": props,
            "provenance": [provenance("Property parcels", url, ["Nearest parcel in a ~40 m box"])]}
