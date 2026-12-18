"""Keeping the hub fast and polite: cache, rate limits, circuit breakers and health counters.

* ``AnswerCache``: in-memory LRU with time-to-live. Expired entries are kept a while longer as *stale* copies,
  served only when every provider fails (flagged ``stale_cache``). Set FIELD_CACHE_DIR to also keep entries on
  disk between restarts.
* ``RateLimiter``: token bucket per provider. Waits briefly for a token, then skips the provider rather than
  getting it banned (FMI allows 600 requests per 5 minutes, Statistics Finland 30 per 10 s).
* ``CircuitBreaker``: after a run of failures a provider is rested for a cool-down, so a dead service does not
  add its timeout to every request. Analogy: a fuse that trips and resets itself after a pause.
"""
from __future__ import annotations

import logging
import os
import pickle
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

from .model import RateSpec

log = logging.getLogger("data_sources.hub")


@dataclass
class CacheEntry:
    value: Any
    stored: float  # time.time()
    ttl_s: float

    def age(self, now: float | None = None) -> float:
        return (now or time.time()) - self.stored

    def fresh(self, now: float | None = None) -> bool:
        return self.age(now) < self.ttl_s


class AnswerCache:
    def __init__(self, max_entries: int = 2000, stale_factor: float = 8.0, directory: str | None = None,
                 clock: Callable[[], float] = time.time):
        self.max, self.stale_factor, self.clock = max_entries, stale_factor, clock
        self._d: OrderedDict[str, CacheEntry] = OrderedDict()
        self._lock = threading.Lock()
        directory = directory if directory is not None else os.getenv("FIELD_CACHE_DIR")
        self.dir = Path(directory) if directory else None
        if self.dir:
            self.dir.mkdir(parents=True, exist_ok=True)
        self.hits = self.misses = 0

    def _disk(self, key: str) -> Optional[Path]:
        return self.dir / f"{key}.pkl" if self.dir else None

    def get(self, key: str, allow_stale: bool = False) -> Optional[CacheEntry]:
        now = self.clock()
        with self._lock:
            e = self._d.get(key)
            if e is None and self.dir:
                p = self._disk(key)
                if p and p.exists():
                    try:  # only files this app wrote itself are read
                        e = pickle.loads(p.read_bytes())
                        self._d[key] = e
                    except Exception as exc:  # noqa: BLE001 - a corrupt cache file must never break a request
                        log.warning("dropping unreadable cache file %s: %s", p.name, exc)
                        p.unlink(missing_ok=True)
                        e = None
            if e is None:
                self.misses += 1
                return None
            if e.fresh(now) or (allow_stale and e.age(now) < e.ttl_s * self.stale_factor):
                self._d.move_to_end(key)
                self.hits += 1
                return e
            if e.age(now) >= e.ttl_s * self.stale_factor:
                self._d.pop(key, None)
            self.misses += 1
            return None

    def put(self, key: str, value: Any, ttl_s: float) -> None:
        e = CacheEntry(value, self.clock(), ttl_s)
        with self._lock:
            self._d[key] = e
            self._d.move_to_end(key)
            while len(self._d) > self.max:
                self._d.popitem(last=False)
        if self.dir:
            try:
                self._disk(key).write_bytes(pickle.dumps(e))
            except Exception as exc:  # noqa: BLE001
                log.warning("could not write cache file: %s", exc)

    def clear(self) -> None:
        with self._lock:
            self._d.clear()
        if self.dir:
            for p in self.dir.glob("*.pkl"):
                p.unlink(missing_ok=True)

    def stats(self) -> dict:
        return {"entries": len(self._d), "hits": self.hits, "misses": self.misses, "disk": str(self.dir) if self.dir else None}


class RateLimiter:
    """Token bucket. ``acquire`` returns False when no token comes within ``spec.max_wait_s``."""

    def __init__(self, spec: RateSpec, clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep):
        self.spec, self.clock, self.sleep = spec, clock, sleep
        self.tokens = float(spec.calls)
        self.updated = clock()
        self._lock = threading.Lock()

    def _refill(self) -> None:
        now = self.clock()
        self.tokens = min(self.spec.calls, self.tokens + (now - self.updated) * self.spec.calls / self.spec.per_s)
        self.updated = now

    def acquire(self) -> bool:
        with self._lock:
            self._refill()
            if self.tokens >= 1:
                self.tokens -= 1
                return True
            wait = (1 - self.tokens) * self.spec.per_s / self.spec.calls
        if wait > self.spec.max_wait_s:
            return False
        self.sleep(wait)
        with self._lock:
            self._refill()
            if self.tokens >= 1:
                self.tokens -= 1
                return True
        return False


class CircuitBreaker:
    def __init__(self, threshold: int = 3, cooldown_s: float = 120, clock: Callable[[], float] = time.monotonic):
        self.threshold, self.cooldown, self.clock = threshold, cooldown_s, clock
        self.failures = 0
        self.opened_at: Optional[float] = None
        self._lock = threading.Lock()

    @property
    def state(self) -> str:
        if self.opened_at is None:
            return "closed"
        return "half_open" if self.clock() - self.opened_at >= self.cooldown else "open"

    def allow(self) -> bool:
        return self.state != "open"

    def success(self) -> None:
        with self._lock:
            self.failures, self.opened_at = 0, None

    def failure(self) -> None:
        with self._lock:
            self.failures += 1
            if self.failures >= self.threshold or self.opened_at is not None:
                self.opened_at = self.clock()  # a failed half-open trial re-opens at once

    def retry_in_s(self) -> float:
        if self.opened_at is None:
            return 0.0
        return max(0.0, self.cooldown - (self.clock() - self.opened_at))


@dataclass
class ProviderStats:
    calls: int = 0
    ok: int = 0
    empty: int = 0
    errors: int = 0
    skipped: dict = field(default_factory=dict)
    total_ms: float = 0.0
    last_ok: Optional[str] = None
    last_error: Optional[str] = None
    last_error_at: Optional[str] = None

    def as_dict(self) -> dict:
        return {"calls": self.calls, "ok": self.ok, "empty": self.empty, "errors": self.errors,
                "skipped": dict(self.skipped), "avgMs": round(self.total_ms / self.calls, 1) if self.calls else None,
                "lastOk": self.last_ok, "lastError": self.last_error, "lastErrorAt": self.last_error_at}
