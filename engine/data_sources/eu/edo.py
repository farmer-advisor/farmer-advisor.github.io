"""European Drought Observatory (JRC, Copernicus Emergency Management Service).

Analogy: EDO is the regional fire-danger board for drought: a coloured level per area, updated
every ten days, built from soil moisture, rain and satellite vegetation. A field's own water
balance is the thermometer; EDO says whether the whole neighbourhood is running a fever.

Read by WMS GetFeatureInfo at the field's point. No account. JRC reuse policy (CC BY 4.0),
credit "European Drought Observatory (EDO), Copernicus Emergency Management Service".
"""
from __future__ import annotations

import json
import re
from datetime import date
from typing import Any, Optional

from ._http import HttpClient, ProviderError, log
from .models import Provenance, SourceResult

SOURCE = "edo"
WMS = "https://drought.emergency.copernicus.eu/api/wms"
LAYERS = {
    "soil_moisture_anomaly": "smian",     # EDO ensemble soil moisture anomaly (z-score like, about -4..4)
    "combined_drought_indicator": "cdiad",
    "spi_short": "spaST",                 # SPI from ERA5, short accumulation
    "fapar_anomaly": "fpanv",             # global VIIRS fAPAR anomaly
}
# CDI v4 classes as documented in the EDO factsheet. ASSUMPTION: codes 0-6 as listed there.
CDI_CLASSES = {0: "no drought", 1: "watch", 2: "warning", 3: "alert", 4: "partial recovery",
               5: "recovery", 6: "temporary soil moisture deficit", 7: "temporary fAPAR deficit"}


def feature_info_params(layer: str, lat: float, lon: float, when: Optional[date] = None,
                        fmt: str = "application/json") -> dict[str, Any]:
    """A 3x3-pixel GetFeatureInfo around the point (WMS 1.1.1, EPSG:4326, x/y = centre pixel)."""
    d = 0.01
    p = {"SERVICE": "WMS", "VERSION": "1.1.1", "REQUEST": "GetFeatureInfo", "LAYERS": layer, "QUERY_LAYERS": layer,
         "SRS": "EPSG:4326", "BBOX": f"{lon - d},{lat - d},{lon + d},{lat + d}", "WIDTH": "3", "HEIGHT": "3",
         "X": "1", "Y": "1", "INFO_FORMAT": fmt, "STYLES": "", "FORMAT": "image/png"}
    if when:
        p["TIME"] = when.isoformat()
    return p


_NUM = re.compile(r"(-?\d+(?:\.\d+)?)")


def parse_feature_info(body: str) -> Optional[float]:
    """Pull the pixel value from JSON (GeoJSON-like) or from a text/HTML answer."""
    body = body.strip()
    if not body:
        return None
    if body[0] in "{[":
        try:
            js = json.loads(body)
        except ValueError:
            js = None
        if isinstance(js, dict):
            feats = js.get("features") or []
            for f in feats:
                for k, v in (f.get("properties") or {}).items():
                    if k.lower() in ("value", "value_0", "gray_index", "pixel", "band_1", "red", "val") or len(f.get("properties")) == 1:
                        try:
                            return None if v in (None, "", "nodata") else float(v)
                        except (TypeError, ValueError):
                            continue
            if "value" in js:
                return None if js["value"] is None else float(js["value"])
    text = re.sub(r"<[^>]+>", " ", body)
    m = re.search(r"(?:value|valor|pixel)\s*[=:]\s*(-?\d+(?:\.\d+)?)", text, re.I)
    if m:
        return float(m.group(1))
    if "no data" in text.lower() or "nodata" in text.lower():
        return None
    nums = _NUM.findall(text)
    return float(nums[-1]) if len(nums) == 1 else None


def anomaly_level(sma: Optional[float]) -> Optional[str]:
    """Soil moisture anomaly -> app level. ASSUMPTION: EDO legend breaks at -1, -1.5 and -2."""
    if sma is None:
        return None
    if sma <= -2:
        return "extreme"
    if sma <= -1.5:
        return "severe"
    if sma <= -1:
        return "watch"
    return "normal"


class EdoClient:
    def __init__(self, http: HttpClient | None = None):
        self.http = http or HttpClient(SOURCE, timeout=30)

    def value(self, indicator: str, lat: float, lon: float, when: Optional[date] = None) -> Optional[float]:
        layer = LAYERS.get(indicator, indicator)
        last_error: ProviderError | None = None
        for fmt in ("application/json", "text/plain", "text/html"):
            try:
                body = self.http.request("GET", WMS, params=feature_info_params(layer, lat, lon, when, fmt)).text
            except ProviderError as e:
                last_error = e
                if e.status not in (400, 415, 501):
                    raise
                continue
            if "ServiceException" in body:
                log.debug("edo: %s rejected %s: %s", layer, fmt, body[:200])
                continue
            return parse_feature_info(body)
        if last_error:
            raise last_error
        raise ProviderError(SOURCE, f"edo: layer {layer} answered no supported GetFeatureInfo format")

    def drought(self, lat: float, lon: float, when: Optional[date] = None) -> SourceResult:
        """Soil moisture anomaly and Combined Drought Indicator at the point (latest if `when` is None)."""
        try:
            sma = self.value("soil_moisture_anomaly", lat, lon, when)
            warnings = []
            try:
                cdi_raw = self.value("combined_drought_indicator", lat, lon, when)
            except ProviderError as e:
                cdi_raw, warnings = None, [f"CDI unavailable: {e.message}"]
            cdi = int(cdi_raw) if cdi_raw is not None else None
            data = {"date": (when or date.today()).isoformat(), "soilMoistureAnomaly": sma,
                    "level": anomaly_level(sma), "cdi": cdi, "cdiLabel": CDI_CLASSES.get(cdi) if cdi is not None else None}
            if sma is None:
                warnings.append("No EDO soil moisture value here (water, frozen season or outside coverage).")
            return SourceResult(data=data, warnings=warnings, provenance=[Provenance(
                source=SOURCE, dataset="EDO soil moisture anomaly (smian) and CDI (cdiad)", url=WMS,
                license="JRC reuse policy (CC BY 4.0)",
                attribution="European Drought Observatory (EDO), Copernicus Emergency Management Service",
                notes=["10-day composites on a 5 km grid", "Regional signal, not the field's own water balance"])])
        except ProviderError as e:
            return SourceResult(error=e.to_error())
