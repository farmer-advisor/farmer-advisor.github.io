"""Routes for the national Finnish sources: field parcels, drone zones, river levels, regional yields, input prices.

These sources have no synthetic stand-in. With FIELD_DATA=sample the routes answer ``status: "sample_mode"``
and say how to turn on live data, so the app and tests never touch the network by accident. With
FIELD_DATA=live each route asks the unified data layer (engine/data_sources/hub), which calls the connector
with caching, rate limits and a circuit breaker, and falls back where another source exists (Eurostat for
yields). A failing provider gives ``status: "error"`` with the provider's message; FIELD_DEBUG=1 adds the
traceback to the attempt trail in ``quality.attempts``.
"""
from __future__ import annotations

import logging
from dataclasses import asdict, is_dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Optional

from fastapi import APIRouter, Query

import datasource
from data_sources.fi import luke
from data_sources.fi._shared import SourceResult

router = APIRouter()
log = logging.getLogger("national")
Lat, Lon = Query(ge=-90, le=90), Query(ge=-180, le=180)
SAMPLE_MODE = {"code": "sample_mode", "message": "This source has no sample data. Set FIELD_DATA=live to use it."}

# One connector per provider, created on first use so stations and zone files are cached between requests.
_connectors: dict[str, Any] = {}


def connector(name: str, factory: Callable[[], Any]) -> Any:
    if name not in _connectors:
        _connectors[name] = factory()
    return _connectors[name]


def _plain(x: Any) -> Any:
    if is_dataclass(x):
        return {k: _plain(v) for k, v in asdict(x).items()}
    if isinstance(x, list):
        return [_plain(v) for v in x]
    if isinstance(x, dict):
        return {k: _plain(v) for k, v in x.items()}
    return x


def answer(results: list[SourceResult], data: Any, warnings: list[dict] | None = None) -> dict:
    now = datetime.now(timezone.utc).isoformat()
    errors = [r.error for r in results if r.error]
    status = "ok" if not errors else ("partial" if data else "error")
    return {"status": status, "data": _plain(data), "errors": errors, "warnings": warnings or [],
            "provenance": [r.provenance.as_dict() for r in results if r.provenance], "generatedAt": now}


def from_hub(*answers, data: Any = None, warnings: list[dict] | None = None) -> dict:
    """Hub answers (cached, rate limited, with fallbacks) in this module's response shape."""
    now = datetime.now(timezone.utc).isoformat()
    errors = [e for a in answers for e in a.errors()]
    if data is None and len(answers) == 1 and answers[0].ok:
        data = answers[0].data
    good = [a for a in answers if a.ok]
    status = "ok" if len(good) == len(answers) else ("partial" if good and data else "error")
    warn = list(warnings or [])
    for a in answers:
        warn += [w for w in a.warnings if w not in warn]
    return {"status": status, "data": _plain(data), "errors": errors, "warnings": warn,
            "provenance": [p for a in answers for p in a.provenance],
            "quality": [datasource.summary(a) for a in answers] if len(answers) > 1 else datasource.summary(answers[0]),
            "generatedAt": now}


def gate(lat: float | None = None, lon: float | None = None) -> Optional[dict]:
    """Common checks: sample mode and coverage. Returns a finished answer, or None to go on."""
    now = datetime.now(timezone.utc).isoformat()
    src = datasource.current()
    if lat is not None and lon is not None and not src.covered(lat, lon):
        return {"status": "out_of_coverage", "data": None, "errors": [], "warnings": [], "provenance": [],
                "generatedAt": now}
    if src.mode != "live":
        return {"status": "sample_mode", "data": None, "errors": [], "warnings": [SAMPLE_MODE], "provenance": [],
                "generatedAt": now}
    return None


@router.get("/api/explorer/parcel")
def parcel(lat: float = Lat, lon: float = Lon, year: Optional[int] = Query(None, ge=2020, le=2100)):
    """The declared crop parcel at a point (Ruokavirasto), with its boundary in WGS84 for the advisor form."""
    if (early := gate(lat, lon)) is not None:
        return early
    return from_hub(datasource.current().answer("land.parcel", lat, lon, year=year))


@router.get("/api/explorer/drone-zones")
def drone_zones(lat: float = Lat, lon: float = Lon, heightM: float = Query(120, gt=0, le=500)):
    """UAS geographical zones over a point (Traficom). Information only, not a flight permission."""
    if (early := gate(lat, lon)) is not None:
        return early
    return from_hub(datasource.current().answer("airspace.uas_zones", lat, lon, heightM=heightM))


@router.get("/api/explorer/hydrology")
def hydrology(lat: float = Lat, lon: float = Lon, days: int = Query(30, ge=1, le=365)):
    """Nearest discharge and water-level stations (Syke) with their recent values, fetched in parallel."""
    if (early := gate(lat, lon)) is not None:
        return early
    src = datasource.current()
    end = date.today()
    start = end - timedelta(days=days)
    found = src.hub.get_many({key: src.hub_query(var, lat, lon, start, end) for key, var in
                              (("discharge", "hydrology.discharge"), ("waterLevel", "hydrology.water_level"))})
    out = {k: (a.data if a.ok else None) for k, a in found.items()}
    return from_hub(*found.values(), data=out if any(out.values()) else None)


@router.get("/api/explorer/regional-yields")
def regional_yields(region: str = Query("SSS", max_length=40), crop: Optional[list[str]] = Query(None),
                    year: Optional[list[int]] = Query(None)):
    """Luke yield statistics for a region (maakunta code like MK17 or a name like Pohjois-Pohjanmaa).
    Eurostat NUTS 2 statistics stand in when Luke is down."""
    if (early := gate()) is not None:
        return early
    try:
        luke.region_code(region)
    except ValueError as exc:
        return {"status": "error", "data": None, "errors": [{"provider": "luke", "message": str(exc)}],
                "warnings": [], "provenance": [], "generatedAt": datetime.now(timezone.utc).isoformat()}
    return from_hub(datasource.current().answer("stats.crop_yield", region=region, crops=crop, years=year))


@router.get("/api/explorer/input-prices")
def input_prices(item: Optional[list[str]] = Query(None), periods: int = Query(8, ge=1, le=40)):
    """Statistics Finland index of purchase prices of farm inputs (2000=100)."""
    if (early := gate()) is not None:
        return early
    return from_hub(datasource.current().answer("stats.input_prices", items=item or ["fertilisers"], periods=periods))


# ---------------------------------------------------------------------------------------- second round
def _plain_call(provider: str, fn: Callable[[], dict]) -> dict:
    """Wrap a module-level connector that returns {"provenance": [...], ...} and raises ProviderError."""
    from data_sources.fi.http import ProviderError
    now = datetime.now(timezone.utc).isoformat()
    try:
        out = dict(fn())
    except ProviderError as exc:
        log.warning("%s failed: %s", provider, exc)
        err = {"provider": provider, "message": str(exc), "url": getattr(exc, "url", None)}
        if logging.getLogger().isEnabledFor(logging.DEBUG):
            import traceback
            err["cause"] = traceback.format_exc()
        return {"status": "error", "data": None, "errors": [err], "warnings": [], "provenance": [], "generatedAt": now}
    prov = out.pop("provenance", [])
    return {"status": "ok", "data": _plain(out), "errors": [], "warnings": [], "provenance": prov, "generatedAt": now}


@router.get("/api/explorer/road-weather")
def road_weather(lat: float = Lat, lon: float = Lon):
    """Current readings of the nearest Digitraffic road weather station."""
    if (early := gate(lat, lon)) is not None:
        return early
    from data_sources.fi import digitraffic
    return _plain_call("Digitraffic", lambda: digitraffic.latest_near(lat, lon))


@router.get("/api/explorer/terrain")
def terrain(lat: float = Lat, lon: float = Lon, halfM: float = Query(50, ge=10, le=500)):
    """Elevation and slope around the point from the MML elevation model (needs MML_API_KEY)."""
    if (early := gate(lat, lon)) is not None:
        return early
    from data_sources.fi import mml_more
    return _plain_call("MML", lambda: mml_more.elevation(lat, lon, halfM))


@router.get("/api/explorer/property")
def property_parcel(lat: float = Lat, lon: float = Lon):
    """MML property parcel (palsta) and property id at the point (needs MML_API_KEY)."""
    if (early := gate(lat, lon)) is not None:
        return early
    from data_sources.fi import mml_more
    return _plain_call("MML", lambda: mml_more.property_at(lat, lon))


@router.get("/api/explorer/lightning")
def lightning(lat: float = Lat, lon: float = Lon, hours: int = Query(24, ge=1, le=168),
              radiusKm: float = Query(30, ge=1, le=200)):
    """FMI lightning strikes near the point."""
    if (early := gate(lat, lon)) is not None:
        return early
    from data_sources.fi import fmi_more
    return _plain_call("FMI", lambda: fmi_more.lightning(lat, lon, hours, radiusKm))


@router.get("/api/explorer/soil-station")
def soil_station(lat: float = Lat, lon: float = Lon, hours: int = Query(48, ge=1, le=168)):
    """Hourly soil temperature and moisture at the nearest FMI soil station."""
    if (early := gate(lat, lon)) is not None:
        return early
    from data_sources.fi import fmi_more
    return _plain_call("FMI", lambda: fmi_more.soil_observations(lat, lon, hours))


@router.get("/api/explorer/normals")
def normals(lat: float = Lat, lon: float = Lon):
    """FMI 1991-2020 monthly normals at the nearest climate station."""
    if (early := gate(lat, lon)) is not None:
        return early
    from data_sources.fi import fmi_more
    return _plain_call("FMI", lambda: fmi_more.monthly_normals(lat, lon))
