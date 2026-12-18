"""European Environment Agency: Natura 2000 sites at or near a field (ArcGIS REST, no account).

Why it matters for advice: spraying, drainage, ditch clearing and fertilising next to a Natura
2000 site can need an impact assessment in Finland. The app only flags it; the ELY Centre decides.
Finland's own SYKE layers are more current; this is the EU-wide fallback and cross-check.
"""
from __future__ import annotations

from typing import Any

from ._http import HttpClient, ProviderError
from .models import Provenance, SourceResult

SOURCE = "eea"
NATURA_LAYER = "https://bio.discomap.eea.europa.eu/arcgis/rest/services/ProtectedSites/Natura2000Sites/MapServer/2"
SITE_TYPES = {"A": "Birds Directive (SPA)", "B": "Habitats Directive (SCI/SAC)", "C": "Both directives"}


def _field(attrs: dict[str, Any], *names: str) -> Any:
    low = {k.lower(): v for k, v in attrs.items()}
    return next((low[n.lower()] for n in names if n.lower() in low), None)


def parse_sites(payload: dict) -> list[dict[str, Any]]:
    if "error" in payload:
        err = payload["error"]
        raise ProviderError(SOURCE, f"eea: {err.get('code')} {err.get('message')} {err.get('details', '')}")
    sites = []
    for f in payload.get("features", []):
        a = f.get("attributes", {})
        t = _field(a, "SITETYPE", "SITE_TYPE")
        sites.append({"code": _field(a, "SITECODE", "SITE_CODE"), "name": _field(a, "SITENAME", "SITE_NAME"),
                      "type": t, "typeLabel": SITE_TYPES.get(t, t), "country": _field(a, "MS", "COUNTRY_CODE")})
    return [s for s in sites if s["code"]]


class EeaClient:
    def __init__(self, http: HttpClient | None = None):
        self.http = http or HttpClient(SOURCE, timeout=30)

    def natura2000(self, lat: float, lon: float, buffer_m: float = 0) -> SourceResult:
        """Sites containing the point, or within `buffer_m` metres of it."""
        params = {"geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint", "inSR": "4326",
                  "spatialRel": "esriSpatialRelIntersects", "outFields": "*", "returnGeometry": "false", "f": "json"}
        if buffer_m > 0:
            params.update({"distance": str(buffer_m), "units": "esriSRUnit_Meter"})
        try:
            sites = parse_sites(self.http.get_json(f"{NATURA_LAYER}/query", params=params))
            return SourceResult(data={"inside" if buffer_m == 0 else "nearby": bool(sites), "bufferM": buffer_m,
                                      "sites": sites},
                                provenance=[Provenance(source=SOURCE, dataset="Natura 2000 sites (EEA)",
                                                       url=NATURA_LAYER, license="EEA standard reuse policy (CC BY 4.0)",
                                                       attribution="European Environment Agency (EEA), Natura 2000",
                                                       notes=["Site boundaries as reported by member states; "
                                                              "SYKE holds the current Finnish boundaries"])])
        except ProviderError as e:
            return SourceResult(error=e.to_error())
