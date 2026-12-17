"""Copernicus Land Monitoring Service (CLMS) API: dataset search and clipped download requests.

Analogy: ordering from a print shop. Search the catalogue (anonymous), place an order for a
bounding box (authenticated), then come back and pick up the zip when the order says FINISHED.

Credentials: on land.copernicus.eu open Profile > API tokens, create a service key, save the JSON
file and set CLMS_SERVICE_KEY_FILE to its path. Signing the login needs PyJWT and cryptography.
"""
from __future__ import annotations

import json
import time
from datetime import date, datetime, timezone
from typing import Any, Optional

from ._http import HttpClient, MissingCredentials, MissingDependency, ProviderError, env, log
from .models import BBox, Provenance, SourceResult

SOURCE = "clms"
API = "https://land.copernicus.eu/api"


class ClmsClient:
    def __init__(self, service_key: dict | None = None, http: HttpClient | None = None):
        self.http = http or HttpClient(SOURCE, timeout=120)
        self._key = service_key
        self._token: Optional[str] = None
        self._expiry = 0.0

    # ---- auth -------------------------------------------------------------------------
    def service_key(self) -> dict:
        if self._key is None:
            path = env("CLMS_SERVICE_KEY_FILE")
            if not path:
                raise MissingCredentials(SOURCE, ["CLMS_SERVICE_KEY_FILE"],
                                         "Create a service key under Profile > API tokens on land.copernicus.eu.")
            try:
                with open(path, encoding="utf-8") as f:
                    self._key = json.load(f)
            except (OSError, ValueError) as e:
                raise ProviderError(SOURCE, f"clms: cannot read service key {path}: {e}") from e
        missing = [k for k in ("client_id", "user_id", "token_uri", "private_key") if k not in self._key]
        if missing:
            raise ProviderError(SOURCE, f"clms: service key is missing {missing}")
        return self._key

    def token(self) -> str:
        if self._token and time.time() < self._expiry - 60:
            return self._token
        key = self.service_key()
        try:
            import jwt  # type: ignore  (PyJWT)
        except ImportError as e:
            raise MissingDependency(SOURCE, "pyjwt[crypto]", "sign the CLMS login") from e
        now = int(time.time())
        claims = {"iss": key["client_id"], "sub": key["user_id"], "aud": key["token_uri"], "iat": now,
                  "exp": now + 3600}
        assertion = jwt.encode(claims, key["private_key"].encode(), algorithm="RS256")
        r = self.http.request("POST", key["token_uri"], form={
            "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assertion})
        try:
            p = r.json()
            self._token, self._expiry = p["access_token"], time.time() + float(p.get("expires_in", 3600))
        except (ValueError, KeyError) as e:
            raise ProviderError(SOURCE, f"clms: token response had no access_token ({e})") from e
        return self._token

    def _auth(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token()}", "Accept": "application/json"}

    # ---- catalogue (anonymous) --------------------------------------------------------
    def search(self, text: str, limit: int = 25) -> SourceResult:
        params = [("portal_type", "DataSet"), ("SearchableText", text), ("b_size", str(limit)),
                  ("metadata_fields", "UID"), ("metadata_fields", "dataset_download_information"),
                  ("metadata_fields", "dataset_full_format")]
        try:
            res = self.http.get_json(f"{API}/@search", params=params)
            items = []
            for it in res.get("items", []):
                dl = (it.get("dataset_download_information") or {}).get("items", [])
                items.append({"uid": it.get("UID"), "title": it.get("title"), "url": it.get("@id"),
                              "downloadOptions": [{"id": d.get("@id"), "name": d.get("name"),
                                                   "format": d.get("full_format"), "collection": d.get("collection")}
                                                  for d in dl]})
            return SourceResult(data=items, provenance=[_prov("CLMS catalogue", f"{API}/@search")])
        except ProviderError as e:
            return SourceResult(error=e.to_error())

    # ---- download --------------------------------------------------------------------
    @staticmethod
    def request_body(dataset_uid: str, download_id: str, bbox: BBox, start: date | None = None,
                     end: date | None = None, fmt: str = "Geotiff", crs: str = "EPSG:4326") -> dict:
        item: dict[str, Any] = {"DatasetID": dataset_uid, "DatasetDownloadInformationID": download_id,
                                "OutputFormat": fmt, "OutputGCS": crs,
                                "BoundingBox": [bbox.north, bbox.east, bbox.south, bbox.west]}  # N, E, S, W
        if start and end:
            ms = lambda d: int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() * 1000)
            item["TemporalFilter"] = {"StartDate": ms(start), "EndDate": ms(end)}
        return {"Datasets": [item]}

    def request_download(self, dataset_uid: str, download_id: str, bbox: BBox,
                         start: date | None = None, end: date | None = None) -> SourceResult:
        try:
            body = self.request_body(dataset_uid, download_id, bbox, start, end)
            res = self.http.post_json(f"{API}/@datarequest_post", body, headers=self._auth())
            errs = res.get("ErrorTaskIds") or []
            tasks = [t.get("TaskID") for t in res.get("TaskIds", [])]
            if not tasks:
                raise ProviderError(SOURCE, f"clms: no task created; errors {errs}")
            return SourceResult(data={"taskIds": tasks}, warnings=[str(e) for e in errs],
                                provenance=[_prov("CLMS download request", f"{API}/@datarequest_post")])
        except ProviderError as e:
            return SourceResult(error=e.to_error())

    def status(self, task_id: str) -> SourceResult:
        try:
            res = self.http.get_json(f"{API}/@datarequest_status_get", params={"TaskID": task_id},
                                     headers=self._auth())
            return SourceResult(data={"taskId": task_id, "status": res.get("Status"),
                                      "downloadUrl": res.get("DownloadURL"), "raw": res},
                                provenance=[_prov("CLMS task status", f"{API}/@datarequest_status_get")])
        except ProviderError as e:
            return SourceResult(error=e.to_error())

    def wait(self, task_id: str, timeout_s: float = 1800, every_s: float = 30) -> SourceResult:
        """Poll until FINISHED, failed or timeout. For scripts; the app should poll on its own schedule."""
        t0 = time.monotonic()
        while True:
            r = self.status(task_id)
            st = (r.data or {}).get("status") if r.ok else None
            log.debug("clms: task %s status %s", task_id, st)
            if not r.ok or st in ("Finished_ok", "FINISHED", "Finished_nok", "Rejected", "Cancelled"):
                return r
            if time.monotonic() - t0 > timeout_s:
                r.warnings.append(f"Still {st} after {timeout_s:.0f} s; poll again later")
                return r
            time.sleep(every_s)


def _prov(dataset: str, url: str) -> Provenance:
    return Provenance(source=SOURCE, dataset=dataset, url=url, license="Copernicus data policy: free, full and open",
                      attribution="European Union's Copernicus Land Monitoring Service information")
