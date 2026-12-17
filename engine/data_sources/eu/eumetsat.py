"""EUMETSAT Data Store: search and download ASCAT soil moisture and land surface temperature.

Credentials: register at eoportal.eumetsat.int, open the API key page and set
EUMETSAT_CONSUMER_KEY and EUMETSAT_CONSUMER_SECRET.

The products are satellite swaths (25 or 12.5 km footprints), so think of them as a regional
weather-vane for soil wetness, not a field sensor. Decoding is left to xarray/netCDF4 or eccodes.
"""
from __future__ import annotations

import base64
import time
import urllib.parse
from datetime import date
from typing import Optional

from ._http import HttpClient, MissingCredentials, ProviderError, env, log
from .models import BBox, Provenance, SourceResult

SOURCE = "eumetsat"
TOKEN_URL = "https://api.eumetsat.int/token"
SEARCH_URL = "https://api.eumetsat.int/data/search-products/1.0.0/os"
BROWSE_URL = "https://api.eumetsat.int/data/browse/1.0.0/collections"
DOWNLOAD_URL = "https://api.eumetsat.int/data/download/1.0.0/collections"

COLLECTIONS = {
    "ascat_soil_moisture_12km": "EO:EUM:DAT:METOP:SOMO12",
    "ascat_soil_moisture_25km": "EO:EUM:DAT:METOP:SOMO25",
    "metop_daily_lst": "EO:EUM:DAT:METOP:LSA-002",
}


class EumetsatClient:
    def __init__(self, key: str | None = None, secret: str | None = None, http: HttpClient | None = None):
        self.key = key or env("EUMETSAT_CONSUMER_KEY")
        self.secret = secret or env("EUMETSAT_CONSUMER_SECRET")
        self.http = http or HttpClient(SOURCE, timeout=120)
        self._token: Optional[str] = None
        self._expiry = 0.0

    def token(self) -> str:
        if self._token and time.time() < self._expiry - 60:
            return self._token
        if not (self.key and self.secret):
            raise MissingCredentials(SOURCE, ["EUMETSAT_CONSUMER_KEY", "EUMETSAT_CONSUMER_SECRET"],
                                     "Get them from https://api.eumetsat.int/api-key/ after registering.")
        basic = base64.b64encode(f"{self.key}:{self.secret}".encode()).decode()
        r = self.http.request("POST", TOKEN_URL, form={"grant_type": "client_credentials"},
                              headers={"Authorization": f"Basic {basic}"})
        try:
            p = r.json()
            self._token, self._expiry = p["access_token"], time.time() + float(p.get("expires_in", 3600))
        except (ValueError, KeyError) as e:
            raise ProviderError(SOURCE, f"eumetsat: token response had no access_token ({e})") from e
        return self._token

    def search(self, collection: str, bbox: BBox, start: date, end: date, limit: int = 50) -> SourceResult:
        """Products intersecting the box. Search is anonymous; `collection` may be a key of COLLECTIONS."""
        pid = COLLECTIONS.get(collection, collection)
        params = {"format": "json", "pi": pid, "dtstart": f"{start.isoformat()}T00:00:00Z",
                  "dtend": f"{end.isoformat()}T23:59:59Z", "bbox": ",".join(f"{v:.4f}" for v in bbox.as_list()),
                  "c": str(limit), "si": "0"}
        try:
            fc = self.http.get_json(SEARCH_URL, params=params)
            items = []
            for f in fc.get("features", []):
                p = f.get("properties", {})
                items.append({"id": f.get("id") or p.get("identifier"), "start": (p.get("date") or "").split("/")[0],
                              "title": p.get("title"), "sizeKb": (p.get("extraInformation") or {}).get("size"),
                              "download": product_url(pid, f.get("id") or p.get("identifier", ""))})
            log.debug("eumetsat: %d of %s products", len(items), fc.get("totalResults"))
            return SourceResult(data={"collection": pid, "total": fc.get("totalResults"), "products": items},
                                provenance=[_prov(pid, SEARCH_URL)])
        except ProviderError as e:
            return SourceResult(error=e.to_error())

    def download(self, collection: str, product_id: str, target_path: str) -> SourceResult:
        pid = COLLECTIONS.get(collection, collection)
        try:
            blob = self.http.get_bytes(product_url(pid, product_id),
                                       headers={"Authorization": f"Bearer {self.token()}"})
            with open(target_path, "wb") as f:
                f.write(blob)
            return SourceResult(data={"path": target_path, "bytes": len(blob)}, provenance=[_prov(pid, DOWNLOAD_URL)])
        except (ProviderError, OSError) as e:
            err = e if isinstance(e, ProviderError) else ProviderError(SOURCE, f"eumetsat: cannot write {target_path}: {e}")
            return SourceResult(error=err.to_error())


def product_url(collection_id: str, product_id: str) -> str:
    return f"{DOWNLOAD_URL}/{urllib.parse.quote(collection_id, safe='')}/products/{urllib.parse.quote(product_id, safe='')}"


def _prov(collection: str, url: str) -> Provenance:
    return Provenance(source=SOURCE, dataset=collection, url=url, license="EUMETSAT data policy",
                      attribution=f"Contains EUMETSAT data {date.today().year}",
                      notes=["Soil moisture is flagged as unreliable over frozen or snow-covered ground"])
