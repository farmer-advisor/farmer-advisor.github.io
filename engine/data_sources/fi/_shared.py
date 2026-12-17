"""Shared pieces for the Finnish national connectors in this folder.

Domain first: every connector returns a ``SourceResult``. Think of it as a parcel with a delivery note.
``data`` is the parcel (typed records), ``provenance`` is the note that says where it came from, under which
licence and when. If a provider fails, the result carries an ``error`` instead of data, so one broken provider
never stops the others (rule 5 in spec/data/sources.md).

Transport is injected. A connector asks a ``Transport`` for JSON and never calls HTTP itself. The default
transport is the project's shared client in ``http.py`` (retries, cache, debug logs); tests pass a fake one
that replays recorded fixtures, so parsing is checked offline.

Debugging: set ``FIELD_DEBUG=1`` to log request URLs, parameters and full tracebacks.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import traceback
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Generic, Iterable, Optional, Protocol, Sequence, TypeVar

from . import http
from .http import ProviderError
from .tm35fin import from_tm35fin, to_tm35fin

log = logging.getLogger("data_sources.fi")

T = TypeVar("T")


def debug_enabled() -> bool:
    return os.environ.get("FIELD_DEBUG", "") not in ("", "0", "false", "False")


def debug(msg: str, *args: Any) -> None:
    """Log only when FIELD_DEBUG is on. Never log user values outside debug mode."""
    if debug_enabled():
        log.warning("[fi-debug] " + msg, *args)


class ConnectorError(ProviderError):
    """A provider answered in a way the connector cannot use (bad status, wrong shape, missing layer).

    ``provider`` names the source, ``url`` the request, ``hint`` a human next step. The app turns this into an
    ``error`` section of the response instead of failing the whole request.
    """

    def __init__(self, provider: str, message: str, *, url: str | None = None, hint: str | None = None,
                 cause: BaseException | None = None):
        super().__init__(provider, message, url)
        self.hint = hint
        self.cause = cause

    def as_dict(self) -> dict:
        out = {"provider": self.provider, "message": str(self), "url": self.url, "hint": self.hint}
        if debug_enabled() and self.cause is not None:
            out["cause"] = "".join(traceback.format_exception(self.cause)).strip()
        return out


# --------------------------------------------------------------------------------------------- provenance
@dataclass(frozen=True)
class Licence:
    name: str
    url: str
    attribution: str
    notes: str = ""


CC_BY_4 = "https://creativecommons.org/licenses/by/4.0/"


@dataclass
class Provenance:
    source: str
    dataset: str
    url: str
    license: str
    attribution: str
    retrievedAt: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    contentHash: Optional[str] = None
    cache: dict = field(default_factory=lambda: {"hit": False, "ageSeconds": 0})
    notes: list[str] = field(default_factory=list)

    @classmethod
    def build(cls, lic: Licence, *, source: str, dataset: str, url: str, payload: Any = None,
              notes: Iterable[str] = ()) -> "Provenance":
        digest = None
        if payload is not None:
            raw = payload if isinstance(payload, (bytes, str)) else json.dumps(payload, sort_keys=True, default=str)
            digest = "sha256:" + hashlib.sha256(raw.encode() if isinstance(raw, str) else raw).hexdigest()
        all_notes = list(notes) + ([lic.notes] if lic.notes else [])
        return cls(source=source, dataset=dataset, url=url, license=f"{lic.name} ({lic.url})",
                   attribution=lic.attribution, contentHash=digest, notes=all_notes)

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass
class SourceResult(Generic[T]):
    data: Optional[T]
    provenance: Optional[Provenance]
    error: Optional[dict] = None

    @property
    def ok(self) -> bool:
        return self.error is None


def guarded(provider: str, fn: Callable[[], SourceResult[T]]) -> SourceResult[T]:
    """Run a connector call and turn any failure into an error section.

    This is the debugging block every public connector function goes through. In debug mode the traceback is
    logged and returned; otherwise only a short message is returned.
    """
    try:
        return fn()
    except ConnectorError as exc:
        debug("%s failed: %s url=%s", provider, exc, exc.url)
        if debug_enabled():
            log.exception("connector error")
        return SourceResult(data=None, provenance=None, error=exc.as_dict())
    except Exception as exc:  # noqa: BLE001 - one provider must never break the response
        log.error("%s: unexpected %s", provider, type(exc).__name__)
        if debug_enabled():
            log.exception("unexpected connector failure")
        err = ConnectorError(provider, f"unexpected {type(exc).__name__}: {exc}", cause=exc)
        return SourceResult(data=None, provenance=None, error=err.as_dict())


# ---------------------------------------------------------------------------------------------- transport
class Transport(Protocol):
    def get_json(self, url: str, params: dict | None = None) -> Any: ...

    def post_json(self, url: str, body: dict) -> Any: ...


class HttpTransport:
    """Adapter onto the project's shared client in ``http.py`` (timeouts, retries, 15 min cache, debug logs)."""

    def __init__(self, provider: str):
        self.provider = provider

    def _wrap(self, call, url: str) -> Any:
        try:
            return call()
        except ProviderError as exc:
            raise ConnectorError(self.provider, str(exc), url=exc.url or url, cause=exc) from exc

    def get_json(self, url: str, params: dict | None = None) -> Any:
        debug("GET %s params=%s", url, params)
        return self._wrap(lambda: http.get(self.provider, url, params, as_json=True), url)

    def post_json(self, url: str, body: dict) -> Any:
        debug("POST %s body=%s", url, json.dumps(body)[:500])
        return self._wrap(lambda: http.post_json(self.provider, url, body), url)


def default_transport(provider: str = "fi") -> Transport:
    return HttpTransport(provider)


# ---------------------------------------------------------------------------------------------- geometry
Ring = Sequence[Sequence[float]]
wgs84_to_tm35fin = to_tm35fin      # (lat, lon) -> (easting, northing), EPSG:3067
tm35fin_to_wgs84 = from_tm35fin    # (easting, northing) -> (lat, lon)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p = math.pi / 180
    h = (math.sin((lat2 - lat1) * p / 2) ** 2
         + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2)
    return 12742 * math.asin(math.sqrt(h))


def point_in_ring(x: float, y: float, ring: Ring) -> bool:
    """Ray casting. Works in any planar coordinate system; ring may be open or closed."""
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-30) + xi:
            inside = not inside
        j = i
    return inside


def point_in_polygon(x: float, y: float, rings: Sequence[Ring]) -> bool:
    """GeoJSON Polygon rings: first is the shell, the rest are holes."""
    if not rings or not point_in_ring(x, y, rings[0]):
        return False
    return not any(point_in_ring(x, y, hole) for hole in rings[1:])


def ring_area(ring: Ring) -> float:
    s = 0.0
    for i in range(len(ring) - 1):
        s += ring[i][0] * ring[i + 1][1] - ring[i + 1][0] * ring[i][1]
    return abs(s) / 2


def ring_centroid(ring: Ring) -> tuple[float, float]:
    xs = [p[0] for p in ring]
    ys = [p[1] for p in ring]
    return sum(xs) / len(xs), sum(ys) / len(ys)


def in_finland(lat: float, lon: float) -> bool:
    """Loose bounding box of mainland Finland and Åland."""
    return 59.3 <= lat <= 70.2 and 19.0 <= lon <= 31.7
