"""Copernicus Data Space Ecosystem (CDSE): Sentinel-2, Sentinel-1 and CLMS HR-VPP over a field.

Analogy: the STAC catalogue is the library card index (which scenes exist, anonymous), and the
Statistical API is the librarian who reads the pages for you and hands back one number per day
(mean NDVI over your field polygon) instead of shipping whole 100 km tiles.

Credentials: create an OAuth client in the CDSE Sentinel Hub dashboard, then set
CDSE_CLIENT_ID and CDSE_CLIENT_SECRET.
"""
from __future__ import annotations

import math
import time
from datetime import date, datetime, timedelta
from typing import Any, Optional

from ._http import HttpClient, MissingCredentials, ProviderError, env, log
from .models import BBox, IndexObservation, Point, Provenance, SourceResult, in_finland

SOURCE = "cdse"
TOKEN_URL = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
STAC_URL = "https://stac.dataspace.copernicus.eu/v1"
STATS_URL = "https://sh.dataspace.copernicus.eu/api/v1/statistics"
LICENCE = "Copernicus data policy: free, full and open (Reg. (EU) 1159/2013)"

# CLMS HR-VPP "Vegetation Phenology and Productivity Parameters, season 1" (Sentinel Hub BYOC).
HRVPP_SEASON1_BYOC = "67c73156-095d-4f53-8a09-9ddf3848fbb6"

# Sentinel-2 scene classification classes kept as "clear field": 4 vegetation, 5 not vegetated.
# 3 shadow, 8-10 cloud, 11 snow are dropped. ASSUMPTION: water (6) is not part of a field.
EVAL_S2 = """//VERSION=3
function setup() {
  return {
    input: [{bands: ["B04", "B08", "B11", "SCL", "dataMask"]}],
    output: [
      {id: "ndvi", bands: 1, sampleType: "FLOAT32"},
      {id: "ndmi", bands: 1, sampleType: "FLOAT32"},
      {id: "dataMask", bands: 1}
    ]
  };
}
function evaluatePixel(s) {
  var clear = (s.SCL == 4 || s.SCL == 5) ? 1 : 0;
  var ndvi = (s.B08 + s.B04) == 0 ? 0 : (s.B08 - s.B04) / (s.B08 + s.B04);
  var ndmi = (s.B08 + s.B11) == 0 ? 0 : (s.B08 - s.B11) / (s.B08 + s.B11);
  return {ndvi: [ndvi], ndmi: [ndmi], dataMask: [s.dataMask * clear]};
}"""

EVAL_S1 = """//VERSION=3
function setup() {
  return {
    input: [{bands: ["VV", "VH", "dataMask"]}],
    output: [
      {id: "VV", bands: 1, sampleType: "FLOAT32"},
      {id: "VH", bands: 1, sampleType: "FLOAT32"},
      {id: "dataMask", bands: 1}
    ]
  };
}
function evaluatePixel(s) {
  return {VV: [s.VV], VH: [s.VH], dataMask: [s.dataMask]};
}"""

HRVPP_BANDS = ["SOSD", "EOSD", "MAXD", "MAXV", "LENGTH", "TPROD", "SPROD", "QFLAG"]
EVAL_HRVPP = """//VERSION=3
function setup() {
  return {
    input: [{bands: %s}],
    output: [%s, {id: "dataMask", bands: 1}]
  };
}
function evaluatePixel(s) {
  return {%s, dataMask: [s.dataMask]};
}""" % (
    str(HRVPP_BANDS + ["dataMask"]).replace("'", '"'),
    ", ".join(f'{{id: "{b}", bands: 1, sampleType: "FLOAT32"}}' for b in HRVPP_BANDS),
    ", ".join(f"{b}: [s.{b}]" for b in HRVPP_BANDS),
)


# CLMS Soil Water Index 12.5 km 10-daily v4 (Sentinel Hub BYOC on CDSE). Bands UINT8, value / 2 = %.
SWI_12KM_BYOC = "d0413fe0-46dc-4c2c-96a2-437e726d89a3"
EVAL_SWI = """//VERSION=3
function setup() {
  return {input: [{bands: ["SWI005", "SWI020", "SWI060", "dataMask"]}],
          output: [{id: "SWI005", bands: 1, sampleType: "FLOAT32"}, {id: "SWI020", bands: 1, sampleType: "FLOAT32"},
                   {id: "SWI060", bands: 1, sampleType: "FLOAT32"}, {id: "dataMask", bands: 1}]};
}
function evaluatePixel(s) {
  var ok = (s.SWI020 <= 200) ? 1 : 0;   // 201-255 are flags
  return {SWI005: [s.SWI005 / 2], SWI020: [s.SWI020 / 2], SWI060: [s.SWI060 / 2], dataMask: [s.dataMask * ok]};
}"""

# Snow share of the field from Sentinel-2 scene classification (SCL 11 = snow or ice).
EVAL_S2_SNOW = """//VERSION=3
function setup() {
  return {input: [{bands: ["SCL", "dataMask"]}],
          output: [{id: "snow", bands: 1, sampleType: "FLOAT32"}, {id: "dataMask", bands: 1}]};
}
function evaluatePixel(s) {
  var seen = (s.SCL == 4 || s.SCL == 5 || s.SCL == 11) ? 1 : 0;   // clear land or snow
  return {snow: [s.SCL == 11 ? 1 : 0], dataMask: [s.dataMask * seen]};
}"""

# Sentinel-3 OLCI terrestrial chlorophyll index (OTCI) at 300 m: canopy chlorophyll, regional view.
EVAL_S3_OTCI = """//VERSION=3
function setup() {
  return {input: [{bands: ["B10", "B11", "B12", "dataMask"]}],
          output: [{id: "otci", bands: 1, sampleType: "FLOAT32"}, {id: "dataMask", bands: 1}]};
}
function evaluatePixel(s) {
  var d = s.B11 - s.B10;
  return {otci: [d == 0 ? 0 : (s.B12 - s.B11) / d], dataMask: [s.dataMask * (d == 0 ? 0 : 1)]};
}"""

EVAL_DEM = """//VERSION=3
function setup() {
  return {input: [{bands: ["DEM", "dataMask"]}],
          output: [{id: "dem", bands: 1, sampleType: "FLOAT32"}, {id: "dataMask", bands: 1}]};
}
function evaluatePixel(s) { return {dem: [s.DEM], dataMask: [s.dataMask]}; }"""

class CdseClient:
    def __init__(self, client_id: str | None = None, client_secret: str | None = None,
                 http: HttpClient | None = None):
        self.client_id = client_id or env("CDSE_CLIENT_ID")
        self.client_secret = client_secret or env("CDSE_CLIENT_SECRET")
        self.http = http or HttpClient(SOURCE, timeout=120)
        self._token: Optional[str] = None
        self._token_expiry = 0.0

    # ---- auth -------------------------------------------------------------------------
    def token(self) -> str:
        if self._token and time.time() < self._token_expiry - 60:
            return self._token
        if not (self.client_id and self.client_secret):
            raise MissingCredentials(SOURCE, ["CDSE_CLIENT_ID", "CDSE_CLIENT_SECRET"],
                                     "Register at dataspace.copernicus.eu and create an OAuth client in the "
                                     "Sentinel Hub dashboard (User settings > OAuth clients).")
        r = self.http.request("POST", TOKEN_URL, form={
            "grant_type": "client_credentials", "client_id": self.client_id, "client_secret": self.client_secret})
        try:
            payload = r.json()
            self._token = payload["access_token"]
            self._token_expiry = time.time() + float(payload.get("expires_in", 600))
        except (ValueError, KeyError) as e:
            raise ProviderError(SOURCE, f"cdse: token response had no access_token ({e})") from e
        log.debug("cdse: new token, expires in %ss", payload.get("expires_in"))
        return self._token

    # ---- STAC search (anonymous) ------------------------------------------------------
    def search_scenes(self, bbox: BBox, start: date, end: date, collection: str = "sentinel-2-l2a",
                      max_cloud_pct: float | None = 60, limit: int = 100) -> SourceResult:
        body: dict[str, Any] = {"collections": [collection], "bbox": bbox.as_list(),
                                "datetime": f"{start.isoformat()}T00:00:00Z/{end.isoformat()}T23:59:59Z",
                                "limit": min(limit, 1000)}
        if max_cloud_pct is not None and collection.startswith("sentinel-2"):
            body["filter-lang"] = "cql2-json"
            body["filter"] = {"op": "<=", "args": [{"property": "eo:cloud_cover"}, max_cloud_pct]}
        try:
            fc = self.http.post_json(f"{STAC_URL}/search", body)
            scenes = []
            for f in fc.get("features", []):
                p = f.get("properties", {})
                cc = p.get("eo:cloud_cover")
                if max_cloud_pct is not None and cc is not None and cc > max_cloud_pct:
                    continue  # belt and braces if the server ignored the filter
                scenes.append({"id": f.get("id"), "datetime": p.get("datetime"), "cloudCoverPct": cc,
                               "platform": p.get("platform"), "tile": p.get("grid:code") or p.get("s2:mgrs_tile"),
                               "assets": sorted((f.get("assets") or {}).keys())})
            scenes.sort(key=lambda s: s["datetime"] or "")
            return SourceResult(data=scenes, provenance=[_prov(f"STAC {collection}", f"{STAC_URL}/search")])
        except ProviderError as e:
            return SourceResult(error=e.to_error())

    # ---- Statistical API --------------------------------------------------------------
    def _statistics(self, geometry: dict[str, Any], start: date, end: date, data: list[dict],
                    evalscript: str, interval: str = "P1D", res_m: float = 10) -> dict:
        lat = _geometry_lat(geometry)
        # resx/resy are in CRS units; with EPSG:4326 they must be degrees.
        resy = res_m / 111_320
        resx = res_m / (111_320 * max(0.05, math.cos(math.radians(lat))))
        body = {
            "input": {"bounds": {"geometry": geometry,
                                 "properties": {"crs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84"}},
                      "data": data},
            "aggregation": {"timeRange": {"from": f"{start.isoformat()}T00:00:00Z",
                                          "to": f"{(end + timedelta(days=1)).isoformat()}T00:00:00Z"},
                            "aggregationInterval": {"of": interval}, "evalscript": evalscript,
                            "resx": resx, "resy": resy},
        }
        return self.http.post_json(STATS_URL, body, headers={"Authorization": f"Bearer {self.token()}"})

    def vegetation_index_series(self, field: dict | BBox | Point, start: date, end: date,
                                max_cloud_pct: float = 80, min_valid_fraction: float = 0.5) -> SourceResult:
        """Daily NDVI and NDMI over the field from Sentinel-2 L2A, cloud and snow pixels masked."""
        try:
            geometry = to_geometry(field)
            data = [{"type": "sentinel-2-l2a",
                     "dataFilter": {"maxCloudCoverage": max_cloud_pct, "mosaickingOrder": "leastCC"}}]
            raw = self._statistics(geometry, start, end, data, EVAL_S2)
            obs = parse_statistics(raw, ["ndvi", "ndmi"])
            kept = [o for o in obs if o.valid_fraction >= min_valid_fraction and o.mean is not None]
            warnings = _warnings_for(geometry, len(obs), len(kept))
            return SourceResult(data=[o.model_dump(mode="json") for o in kept], warnings=warnings,
                                provenance=[_prov("Sentinel-2 L2A NDVI/NDMI (Statistical API)", STATS_URL,
                                                  [f"kept intervals with >= {min_valid_fraction:.0%} clear pixels",
                                                   "SCL classes 4 and 5 counted as clear"])])
        except ProviderError as e:
            return SourceResult(error=e.to_error())

    def backscatter_series(self, field: dict | BBox | Point, start: date, end: date) -> SourceResult:
        """Sentinel-1 GRD gamma0 (terrain corrected) VV and VH, mean converted to dB."""
        try:
            geometry = to_geometry(field)
            data = [{"type": "sentinel-1-grd",
                     "dataFilter": {"acquisitionMode": "IW", "polarization": "DV", "resolution": "HIGH"},
                     "processing": {"backCoeff": "GAMMA0_TERRAIN", "orthorectify": True,
                                    "demInstance": "COPERNICUS_30"}}]
            raw = self._statistics(geometry, start, end, data, EVAL_S1)
            obs = parse_statistics(raw, ["VV", "VH"])
            out = []
            for o in obs:
                if o.mean is None or o.mean <= 0:
                    continue
                d = o.model_dump(mode="json")
                d["mean_db"] = round(10 * math.log10(o.mean), 3)
                out.append(d)
            return SourceResult(data=out, warnings=_warnings_for(geometry, len(obs), len(out)),
                                provenance=[_prov("Sentinel-1 GRD gamma0 VV/VH (Statistical API)", STATS_URL,
                                                  ["dB = 10 log10(mean of linear gamma0)"])])
        except ProviderError as e:
            return SourceResult(error=e.to_error())

    def phenology(self, field: dict | BBox | Point, year: int) -> SourceResult:
        """CLMS HR-VPP season-1 parameters (start/end of season, peak, productivity) for one year."""
        try:
            geometry = to_geometry(field)
            data = [{"type": f"byoc-{HRVPP_SEASON1_BYOC}"}]
            raw = self._statistics(geometry, date(year, 1, 1), date(year, 12, 31), data, EVAL_HRVPP, interval="P1Y")
            obs = parse_statistics(raw, [b for b in HRVPP_BANDS])
            params: dict[str, Any] = {}
            for o in obs:
                params[o.index] = o.mean
            for k in ("SOSD", "EOSD", "MAXD"):  # stored as YYDOY, e.g. 23145 = 2023 day 145
                if params.get(k):
                    params[f"{k}_date"] = _yydoy_to_date(params[k])
            return SourceResult(data=params, provenance=[_prov(
                "CLMS HR-VPP Vegetation Phenology and Productivity, season 1", STATS_URL,
                ["SOSD/EOSD/MAXD decoded from YYDOY", "field mean of 10 m pixels"],
                attribution="European Union's Copernicus Land Monitoring Service information")])
        except ProviderError as e:
            return SourceResult(error=e.to_error())


    # ---- more collections -------------------------------------------------------------
    def _series(self, field, start, end, data, evalscript, outputs, dataset, notes, interval="P1D",
                res_m=10, min_valid=0.0, attribution=None) -> SourceResult:
        try:
            geometry = to_geometry(field)
            obs = parse_statistics(self._statistics(geometry, start, end, data, evalscript, interval, res_m), outputs)
            kept = [o for o in obs if o.mean is not None and o.valid_fraction >= min_valid]
            return SourceResult(data=[o.model_dump(mode="json") for o in kept],
                                warnings=_warnings_for(geometry, len(obs), len(kept)),
                                provenance=[_prov(dataset, STATS_URL, notes, attribution)])
        except ProviderError as e:
            return SourceResult(error=e.to_error())

    def soil_water_index(self, field, start: date, end: date) -> SourceResult:
        """CLMS Soil Water Index (%) for 5, 20 and 60 day memory (T-values), 12.5 km, 10-daily."""
        return self._series(_widen(field, 0.08), start, end, [{"type": f"byoc-{SWI_12KM_BYOC}"}], EVAL_SWI,
                            ["SWI005", "SWI020", "SWI060"], "CLMS Soil Water Index 12.5 km 10-daily v4",
                            ["value/2 -> %", "SWI020 is closest to the root zone of spring cereals"],
                            interval="P10D", res_m=12_500,
                            attribution="European Union's Copernicus Land Monitoring Service information")

    def snow_fraction(self, field, start: date, end: date) -> SourceResult:
        """Share of the field's clear pixels classified as snow (0-1) on each Sentinel-2 day."""
        return self._series(field, start, end, [{"type": "sentinel-2-l2a",
                                                 "dataFilter": {"maxCloudCoverage": 90}}],
                            EVAL_S2_SNOW, ["snow"], "Sentinel-2 L2A snow share (SCL class 11)",
                            ["mean of snow flag over clear land and snow pixels"], min_valid=0.3)

    def olci_chlorophyll(self, field, start: date, end: date) -> SourceResult:
        """Sentinel-3 OLCI OTCI at 300 m, daily. Coarse: use for regional greenness, not one parcel."""
        return self._series(_widen(field, 0.006), start, end, [{"type": "sentinel-3-olci"}], EVAL_S3_OTCI, ["otci"],
                            "Sentinel-3 OLCI terrestrial chlorophyll index", ["OTCI = (B12-B11)/(B11-B10)"],
                            res_m=300)

    def elevation(self, field) -> SourceResult:
        """Mean ground elevation (m) of the field from the Copernicus DEM GLO-30."""
        res = self._series(field, date(2020, 1, 1), date(2020, 1, 1),
                           [{"type": "dem", "dataFilter": {"demInstance": "COPERNICUS_30"}}], EVAL_DEM, ["dem"],
                           "Copernicus DEM GLO-30", ["static; interval is nominal"], res_m=30,
                           attribution="Copernicus DEM (c) DLR e.V. 2010-2014 and (c) Airbus 2014-2018, provided under COPERNICUS by the EU and ESA")
        if res.ok:
            res.data = {"elevationM": round(res.data[0]["mean"], 1)} if res.data else None
            if res.data is None:
                res.error = {"source": SOURCE, "message": "cdse: no DEM value for this field", "status": None,
                             "retryable": False}
        return res


# ---- helpers ------------------------------------------------------------------------------
def to_geometry(field: dict | BBox | Point) -> dict:
    """Accept a GeoJSON Polygon dict, a BBox or a Point (60 m box around it)."""
    if isinstance(field, Point):
        field = BBox.around(field, 0.0006)
    if isinstance(field, BBox):
        w, s, e, n = field.as_list()
        return {"type": "Polygon", "coordinates": [[[w, s], [e, s], [e, n], [w, n], [w, s]]]}
    if isinstance(field, dict) and field.get("type") in ("Polygon", "MultiPolygon"):
        return field
    raise ProviderError(SOURCE, f"cdse: field must be a GeoJSON Polygon, BBox or Point, got {type(field).__name__}")


def _widen(field: dict | BBox | Point, half_deg: float) -> BBox:
    """A box around the field's centre, big enough to hold whole pixels of a coarse product."""
    g = to_geometry(field)
    lat = _geometry_lat(g)
    ring = g["coordinates"][0] if g["type"] == "Polygon" else g["coordinates"][0][0]
    lon = sum(c[0] for c in ring) / len(ring)
    return BBox.around(Point(lat=lat, lon=lon), half_deg)


def _geometry_lat(geometry: dict) -> float:
    coords = geometry["coordinates"]
    while isinstance(coords[0][0], (list, tuple)):
        coords = coords[0]
    return sum(c[1] for c in coords) / len(coords)


def parse_statistics(raw: dict, output_ids: list[str]) -> list[IndexObservation]:
    """Flatten a Statistical API response into one IndexObservation per interval and output."""
    if raw.get("status") not in (None, "OK"):
        raise ProviderError(SOURCE, f"cdse: statistics status {raw.get('status')}: {str(raw)[:300]}")
    out: list[IndexObservation] = []
    for item in raw.get("data", []):
        if "error" in item:
            log.debug("cdse: interval %s error %s", item.get("interval"), item["error"])
            continue
        iv = item["interval"]
        for oid in output_ids:
            bands = (item.get("outputs", {}).get(oid) or {}).get("bands", {})
            stats = (bands.get("B0") or next(iter(bands.values()), {})).get("stats", {}) if bands else {}
            if not stats:
                continue
            mean = stats.get("mean")
            out.append(IndexObservation(
                start=datetime.fromisoformat(iv["from"].replace("Z", "+00:00")),
                end=datetime.fromisoformat(iv["to"].replace("Z", "+00:00")),
                index=oid.upper(), mean=None if mean in (None, "NaN") or _isnan(mean) else float(mean),
                min=_num(stats.get("min")), max=_num(stats.get("max")), stdev=_num(stats.get("stDev")),
                valid_pixels=int(stats.get("sampleCount", 0)) - int(stats.get("noDataCount", 0)),
                nodata_pixels=int(stats.get("noDataCount", 0))))
    return out


def _isnan(v: Any) -> bool:
    return isinstance(v, float) and math.isnan(v)


def _num(v: Any) -> Optional[float]:
    if v is None or v == "NaN" or _isnan(v):
        return None
    return float(v)


def _yydoy_to_date(v: float) -> Optional[str]:
    try:
        v = int(round(v))
        yy, doy = divmod(v, 1000)
        if not 1 <= doy <= 366:
            return None
        return (date(2000 + yy, 1, 1) + timedelta(days=doy - 1)).isoformat()
    except (TypeError, ValueError, OverflowError):
        return None


def _warnings_for(geometry: dict, n_all: int, n_kept: int) -> list[str]:
    w = []
    lat = _geometry_lat(geometry)
    lon = geometry["coordinates"][0][0][0] if geometry["type"] == "Polygon" else 25.0
    if not in_finland(lat, lon):
        w.append("Field is outside Finland's bounding box; check the coordinates' order (lon, lat).")
    if n_all and not n_kept:
        w.append("Every interval was cloudy, snowy or empty. Widen the dates or use Sentinel-1.")
    return w


def _prov(dataset: str, url: str, notes: list[str] | None = None, attribution: str | None = None) -> Provenance:
    return Provenance(source=SOURCE, dataset=dataset, url=url, license=LICENCE,
                      attribution=attribution or
                      f"Contains modified Copernicus Sentinel data {datetime.now().year}, processed via CDSE",
                      notes=notes or [])


# ---- data hub ----------------------------------------------------------------------------
def hub_capabilities():
    """Copernicus layers the hub does not wrap elsewhere: soil water, snow, chlorophyll, radar, phenology."""
    from data_sources.hub import Capability, Payload, RateSpec, Tier, Variable, register_variable

    register_variable(Variable("soil.moisture", "Soil moisture index", "value", "%", ttl_s=12 * 3600,
                               description="CLMS Soil Water Index (5, 20, 60 day memory), 10-daily, 12.5 km"))
    register_variable(Variable("snow.cover", "Snow share of the field", "value", "0-1", ttl_s=12 * 3600,
                               description="Share of clear Sentinel-2 pixels classified as snow, per overpass"))
    register_variable(Variable("vegetation.chlorophyll", "Canopy chlorophyll index", "value", "OTCI", ttl_s=12 * 3600,
                               description="Sentinel-3 OLCI terrestrial chlorophyll index, 300 m"))
    register_variable(Variable("vegetation.backscatter", "Radar backscatter series", "value", "dB", ttl_s=12 * 3600,
                               description="Sentinel-1 VV/VH gamma0; sees through cloud and polar night"))
    register_variable(Variable("vegetation.phenology", "Season start, peak and end", "value", "date",
                               ttl_s=30 * 86400, description="CLMS HR-VPP season 1 parameters for one year"))

    state: dict[str, Any] = {}

    def client() -> "CdseClient":
        if "c" not in state:
            state["c"] = CdseClient()
        return state["c"]

    def field(q):
        return q.param("field") or Point(lat=q.lat, lon=q.lon)

    def period(q, days: int):
        end = q.end or date.today()
        return q.start or end - timedelta(days=days), end

    def wrap(res: SourceResult):
        if not res.ok:
            raise ProviderError(res.error.get("source", SOURCE), res.error.get("message", "failed"))
        return Payload(res.data, [p.model_dump() for p in res.provenance],
                       [{"code": "eu", "message": w} for w in res.warnings])

    def swi(q):
        return wrap(client().soil_water_index(field(q), *period(q, 60)))

    def snow(q):
        return wrap(client().snow_fraction(field(q), *period(q, 45)))

    def otci(q):
        return wrap(client().olci_chlorophyll(field(q), *period(q, 30)))

    def radar(q):
        return wrap(client().backscatter_series(field(q), *period(q, 60)))

    def pheno(q):
        year = int(q.param("year") or ((q.end or date.today()).year - 1))  # HR-VPP appears after the season
        return wrap(client().phenology(field(q), year))

    common = dict(tier=Tier.EUROPEAN, credentials=("CDSE_CLIENT_ID", "CDSE_CLIENT_SECRET"),
                  institute="Copernicus Data Space Ecosystem", rate=RateSpec(5, 1.0),
                  licence="Copernicus data policy: free, full and open",
                  docs="https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Statistical.html")
    return [
        Capability(provider="cdse_swi", variable="soil.moisture", kind="observed", fetch=swi, quality=0.6,
                   label="CLMS Soil Water Index (12.5 km)", **common),
        Capability(provider="cdse_snow", variable="snow.cover", kind="observed", fetch=snow, quality=0.8,
                   label="Sentinel-2 snow share", **common),
        Capability(provider="cdse_olci", variable="vegetation.chlorophyll", kind="observed", fetch=otci, quality=0.5,
                   label="Sentinel-3 OLCI chlorophyll (300 m)", **common),
        Capability(provider="cdse_s1", variable="vegetation.backscatter", kind="observed", fetch=radar, quality=0.7,
                   label="Sentinel-1 backscatter", **common),
        Capability(provider="cdse_hrvpp", variable="vegetation.phenology", kind="modelled", fetch=pheno, quality=0.7,
                   label="CLMS HR-VPP phenology", **common),
    ]
