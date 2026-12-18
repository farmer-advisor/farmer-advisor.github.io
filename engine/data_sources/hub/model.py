"""Domain model of the unified data layer.

Analogy: a hospital switchboard. A question ("rain at this field, last 30 days") is a *Query* for one
*Variable*. Each provider that can answer it offers a *Capability* (a specialist with a rank, a speciality
and opening hours). The switchboard (``DataHub``) tries specialists in rank order, skips those who are off
duty (no credentials, outside coverage, rate limit reached, circuit open), lets a second specialist fill
gaps the first one left, and hands back one *Answer* whose every value says who supplied it.

Nothing here does I/O. The hub, adapters and resilience pieces build on these shapes.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from enum import IntEnum
from typing import Any, Callable, Literal, Optional


class Tier(IntEnum):
    """Lower tiers are asked first. Farm data beats national data beats European data beats sample data."""
    FARM = 0
    NATIONAL = 10
    EUROPEAN = 20
    GLOBAL = 30
    SAMPLE = 90


Kind = Literal["observed", "forecast", "reanalysis", "modelled", "mapped", "statistic", "derived", "sample"]
Shape = Literal["daily_series", "value", "features", "table"]

# How much a value of each kind is trusted before the provider's own quality is applied.
KIND_CONFIDENCE: dict[str, float] = {"observed": 1.0, "mapped": 0.85, "statistic": 0.9, "forecast": 0.8,
                                     "reanalysis": 0.75, "modelled": 0.6, "derived": 0.7, "sample": 0.0}


@dataclass(frozen=True)
class Variable:
    """Something a field advisor needs to know, independent of who measures it."""
    id: str
    label: str
    shape: Shape
    unit: str = ""
    ttl_s: float = 900                # how long an answer stays fresh in the cache
    fuse_fields: tuple[str, ...] = ()  # daily_series: fields a lower-ranked source may fill
    point: bool = True                # needs lat/lon
    sample_in_live: bool = False      # in live mode, may sample data stand in when no real source answers?
    description: str = ""


@dataclass(frozen=True)
class RateSpec:
    """Provider fair-use limit: at most ``calls`` requests per ``per_s`` seconds (token bucket)."""
    calls: int
    per_s: float
    max_wait_s: float = 2.0  # wait this long for a token, then skip the provider instead of blocking


def _jsonable(x: Any) -> Any:
    if isinstance(x, (date, datetime)):
        return x.isoformat()
    if isinstance(x, (list, tuple)):
        return [_jsonable(v) for v in x]
    if isinstance(x, dict):
        return {str(k): _jsonable(v) for k, v in sorted(x.items())}
    return x


@dataclass(frozen=True)
class Query:
    variable: str
    lat: Optional[float] = None
    lon: Optional[float] = None
    start: Optional[date] = None
    end: Optional[date] = None
    params: tuple[tuple[str, Any], ...] = ()

    @classmethod
    def make(cls, variable: str, lat: float | None = None, lon: float | None = None, start: date | None = None,
             end: date | None = None, **params: Any) -> "Query":
        frozen = tuple(sorted((k, tuple(v) if isinstance(v, list) else v) for k, v in params.items() if v is not None))
        return cls(variable, lat, lon, start, end, frozen)

    def param(self, name: str, default: Any = None) -> Any:
        return dict(self.params).get(name, default)

    def cache_key(self, provider: str, grid_deg: float = 0.001) -> str:
        """Points are snapped to about 100 m so two clicks on the same field share one cache entry."""
        snap = (lambda v: None if v is None else round(round(v / grid_deg) * grid_deg, 6))
        raw = json.dumps(_jsonable({"p": provider, "v": self.variable, "lat": snap(self.lat), "lon": snap(self.lon),
                                    "s": self.start, "e": self.end, "x": dict(self.params)}))
        return hashlib.sha1(raw.encode()).hexdigest()


@dataclass
class Payload:
    """What one provider delivers for one query: the data and its delivery note."""
    data: Any
    provenance: list[dict] = field(default_factory=list)
    warnings: list[dict] = field(default_factory=list)
    meta: dict = field(default_factory=dict)  # e.g. {"station": {...}} for weather

    def empty(self) -> bool:
        d = self.data
        if d is None:
            return True
        if isinstance(d, (list, tuple, dict)) and not d:
            return True
        if isinstance(d, dict) and set(d) >= {"soilClass"} and d.get("soilClass") is None:
            return True
        if isinstance(d, dict) and all(v is None for v in d.values()):
            return True  # a layered answer where every layer failed
        return False


Fetch = Callable[[Query], Payload]


@dataclass
class Capability:
    """One provider's offer to answer one variable."""
    provider: str
    variable: str
    tier: Tier
    kind: str
    fetch: Fetch
    label: str = ""
    institute: str = ""
    quality: float = 0.8                         # 0..1, the provider's own reliability for this variable
    credentials: tuple[str, ...] = ()            # env vars that must all be set
    coverage: Optional[Callable[[float, float], bool]] = None
    rate: Optional[RateSpec] = None
    ttl_s: Optional[float] = None                # overrides the variable's ttl
    slow: bool = False                           # minutes-long requests (CDS): never used only to fill gaps
    licence: str = ""
    docs: str = ""
    probe: Optional[Callable[[], Any]] = None    # cheap call for health checks; default is a fetch at Jokioinen
    ready: Optional[Callable[[], Optional[str]]] = None  # returns why it cannot run now (missing package...) or None

    @property
    def confidence(self) -> float:
        return round(self.quality * KIND_CONFIDENCE.get(self.kind, 0.5), 3)

    def describe(self) -> dict:
        return {"provider": self.provider, "variable": self.variable, "tier": self.tier.name.lower(),
                "kind": self.kind, "label": self.label, "institute": self.institute, "quality": self.quality,
                "confidence": self.confidence, "credentials": list(self.credentials),
                "rateLimit": None if not self.rate else {"calls": self.rate.calls, "perSeconds": self.rate.per_s},
                "slow": self.slow, "licence": self.licence, "docs": self.docs}


Outcome = Literal["ok", "empty", "error", "skipped", "cache", "stale"]


@dataclass
class Attempt:
    """One line of the trail: what the hub tried and why it moved on."""
    provider: str
    outcome: Outcome
    reason: str = ""
    ms: float = 0.0
    role: Literal["primary", "fill", "fallback"] = "primary"
    detail: Optional[str] = None  # traceback, only with FIELD_DEBUG=1

    def as_dict(self) -> dict:
        d = {"provider": self.provider, "outcome": self.outcome, "reason": self.reason, "ms": round(self.ms, 1),
             "role": self.role}
        if self.detail:
            d["detail"] = self.detail
        return d


@dataclass
class Answer:
    """The single, explained answer to a Query."""
    query: Query
    status: Literal["ok", "partial", "unavailable"]
    data: Any = None
    provider: Optional[str] = None            # primary provider
    contributors: list[str] = field(default_factory=list)
    kind: Optional[str] = None
    flags: list[str] = field(default_factory=list)  # quality flags: sample, gap_filled, fallback, stale_cache...
    confidence: float = 0.0
    provenance: list[dict] = field(default_factory=list)
    warnings: list[dict] = field(default_factory=list)
    attempts: list[Attempt] = field(default_factory=list)
    meta: dict = field(default_factory=dict)
    generated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    @property
    def ok(self) -> bool:
        return self.status != "unavailable"

    def errors(self) -> list[dict]:
        return [{"provider": a.provider, "message": a.reason} for a in self.attempts if a.outcome == "error"]

    def quality(self) -> dict:
        return {"kind": self.kind, "confidence": self.confidence, "flags": self.flags,
                "provider": self.provider, "contributors": self.contributors}

    def as_dict(self, include_data: bool = True) -> dict:
        out = {"variable": self.query.variable, "status": self.status, "quality": self.quality(),
               "provenance": self.provenance, "warnings": self.warnings,
               "attempts": [a.as_dict() for a in self.attempts], "meta": _jsonable(self.meta),
               "generatedAt": self.generated_at}
        if include_data:
            out["data"] = _jsonable(self.data)
        return out
