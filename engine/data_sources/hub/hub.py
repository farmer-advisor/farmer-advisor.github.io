"""DataHub: one front door for every data source.

    hub = default_hub()                       # sample or live, from FIELD_DATA / FIELD_EU
    ans = hub.get("weather.daily", lat=60.81, lon=23.49, start=d0, end=d1)
    ans.data          -> fused rows, each with "src" (and "filled" when patched)
    ans.quality()     -> kind, confidence, flags, contributors
    ans.attempts      -> the trail: which provider was tried, skipped or failed, and why
    hub.health()      -> per provider counters, circuit state, credentials

Order of work for one query:
 1. Rank capabilities for the variable by tier, then quality (national before European before sample).
 2. Skip those that cannot run: tier off, outside coverage, missing credentials or packages, circuit open.
 3. Ask the first that can (fresh cache first, then the provider under its rate limit).
 4. For daily series, let lower-ranked sources fill missing days or fields (never overwrite).
 5. If every provider failed, serve a stale cached copy and flag it, before giving up.

Debugging: FIELD_DEBUG=1 logs every attempt and puts tracebacks into the attempt trail.
"""
from __future__ import annotations

import copy
import logging
import os
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from typing import Any, Iterable, Mapping, Optional

from .fusion import find_gaps, label, merge_series
from .model import KIND_CONFIDENCE, Answer, Attempt, Capability, Payload, Query, Tier
from .resilience import AnswerCache, CircuitBreaker, ProviderStats, RateLimiter
from .variables import get_variable

log = logging.getLogger("data_sources.hub")
REFERENCE_POINT = (60.81, 23.49)  # Jokioinen, FMI's agrometeorological observatory: used by health probes


def debug_enabled() -> bool:
    return os.environ.get("FIELD_DEBUG", "") not in ("", "0", "false", "False")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class DataHub:
    def __init__(self, capabilities: Iterable[Capability] = (), *, mode: str = "live", european: bool = True,
                 cache: AnswerCache | None = None, env: Mapping[str, str] | None = None,
                 breaker_threshold: int = 3, breaker_cooldown_s: float = 120, max_workers: int = 6,
                 fill_with_slow: bool | None = None):
        if mode not in ("sample", "live"):
            raise ValueError(f"mode must be 'sample' or 'live', not {mode!r}")
        self.mode, self.european = mode, european
        self.cache = cache or AnswerCache()
        self.env = env if env is not None else os.environ
        self.max_workers = max_workers
        self.fill_with_slow = (self.env.get("FIELD_FUSE_SLOW") == "1") if fill_with_slow is None else fill_with_slow
        self._breaker_args = (breaker_threshold, breaker_cooldown_s)
        self._caps: list[Capability] = []
        self._breakers: dict[str, CircuitBreaker] = {}
        self._limiters: dict[str, RateLimiter] = {}
        self._stats: dict[str, ProviderStats] = {}
        self._lock = threading.Lock()
        self.problems: list[dict] = []  # connector modules that failed to load (see discovery.py)
        for c in capabilities:
            self.register(c)

    # ------------------------------------------------------------------------------------ registry
    def register(self, cap: Capability) -> None:
        get_variable(cap.variable)  # fail early on a typo
        with self._lock:
            self._caps = [c for c in self._caps if not (c.provider == cap.provider and c.variable == cap.variable)]
            self._caps.append(cap)
            self._breakers.setdefault(cap.provider, CircuitBreaker(*self._breaker_args))
            self._stats.setdefault(cap.provider, ProviderStats())
            if cap.rate and cap.provider not in self._limiters:
                self._limiters[cap.provider] = RateLimiter(cap.rate)

    def capabilities(self, variable: str | None = None) -> list[Capability]:
        caps = [c for c in self._caps if variable is None or c.variable == variable]
        return sorted(caps, key=lambda c: (c.tier, -c.quality, c.provider))

    def providers(self) -> list[str]:
        return sorted({c.provider for c in self._caps})

    def variables(self) -> list[str]:
        return sorted({c.variable for c in self._caps})

    def describe(self) -> list[dict]:
        """Catalogue: for each variable, its sources in the order they are asked, and whether each can run."""
        out = []
        for v in self.variables():
            var = get_variable(v)
            out.append({"variable": v, "label": var.label, "shape": var.shape, "unit": var.unit,
                        "description": var.description,
                        "sources": [{**c.describe(), "ready": self._readiness(c) is None,
                                     "notReadyBecause": self._readiness(c)} for c in self.capabilities(v)]})
        return out

    # ---------------------------------------------------------------------------------- eligibility
    def _tier_enabled(self, cap: Capability) -> bool:
        if self.mode == "sample":
            return cap.tier == Tier.SAMPLE
        if cap.tier == Tier.EUROPEAN and not self.european:
            return False
        return True

    def _readiness(self, cap: Capability) -> Optional[str]:
        missing = [k for k in cap.credentials if not self.env.get(k)]
        if missing:
            return "missing credentials: " + ", ".join(missing)
        if cap.ready is not None:
            try:
                return cap.ready()
            except Exception as exc:  # noqa: BLE001 - a broken readiness check means "not ready"
                return f"readiness check failed: {exc}"
        return None

    def _skip_reason(self, cap: Capability, q: Query) -> Optional[str]:
        if not self._tier_enabled(cap):
            return "tier switched off"
        if cap.coverage is not None and q.lat is not None and q.lon is not None:
            try:
                if not cap.coverage(q.lat, q.lon):
                    return "outside coverage"
            except Exception as exc:  # noqa: BLE001
                return f"coverage check failed: {exc}"
        ready = self._readiness(cap)
        if ready:
            return ready
        br = self._breakers[cap.provider]
        if not br.allow():
            return f"circuit open after repeated failures, retry in {br.retry_in_s():.0f} s"
        return None

    # ------------------------------------------------------------------------------------- calling
    def _ttl(self, cap: Capability) -> float:
        return cap.ttl_s if cap.ttl_s is not None else get_variable(cap.variable).ttl_s

    def _skip(self, cap: Capability, reason: str, role: str) -> Attempt:
        with self._lock:
            s = self._stats[cap.provider]
            key = reason.split(":")[0].split(",")[0]
            s.skipped[key] = s.skipped.get(key, 0) + 1
        return Attempt(cap.provider, "skipped", reason, role=role)

    def _call(self, cap: Capability, q: Query, role: str, use_cache: bool = True) -> tuple[Optional[Payload], Attempt]:
        key = q.cache_key(cap.provider)
        if use_cache:
            hit = self.cache.get(key)
            if hit is not None:
                p: Payload = copy.deepcopy(hit.value)
                for prov in p.provenance:
                    prov["cache"] = {"hit": True, "ageSeconds": round(hit.age())}
                return p, Attempt(cap.provider, "cache", f"cached {hit.age():.0f} s ago", role=role)
        lim = self._limiters.get(cap.provider)
        if lim is not None and not lim.acquire():
            return None, self._skip(cap, "rate limit reached, skipped instead of waiting", role)
        started = time.perf_counter()
        stats = self._stats[cap.provider]
        try:
            payload = cap.fetch(q)
            if not isinstance(payload, Payload):
                raise TypeError(f"{cap.provider} fetch returned {type(payload).__name__}, expected Payload")
        except Exception as exc:  # noqa: BLE001 - one provider must never break the answer
            ms = 1000 * (time.perf_counter() - started)
            msg = f"{type(exc).__name__}: {exc}"
            detail = traceback.format_exc() if debug_enabled() else None
            log.warning("hub: %s/%s failed after %.0f ms: %s", cap.provider, cap.variable, ms, msg)
            if detail:
                log.debug("hub traceback for %s:\n%s", cap.provider, detail)
            self._breakers[cap.provider].failure()
            with self._lock:
                stats.calls += 1
                stats.errors += 1
                stats.total_ms += ms
                stats.last_error, stats.last_error_at = msg[:300], _now_iso()
            return None, Attempt(cap.provider, "error", msg[:500], ms, role, detail)
        ms = 1000 * (time.perf_counter() - started)
        self._breakers[cap.provider].success()
        empty = payload.empty()
        with self._lock:
            stats.calls += 1
            stats.total_ms += ms
            stats.last_ok = _now_iso()
            if empty:
                stats.empty += 1
            else:
                stats.ok += 1
        if not payload.provenance:
            payload.provenance = [self._default_provenance(cap)]
        for prov in payload.provenance:
            prov.setdefault("source", cap.provider)
            prov.setdefault("retrievedAt", _now_iso())
            prov["cache"] = {"hit": False, "ageSeconds": 0}
        if debug_enabled():
            log.debug("hub: %s/%s ok in %.0f ms (empty=%s)", cap.provider, cap.variable, ms, empty)
        if not empty:
            self.cache.put(key, copy.deepcopy(payload), self._ttl(cap))
        return payload, Attempt(cap.provider, "empty" if empty else "ok", "no data for this query" if empty else "",
                                ms, role)

    @staticmethod
    def _default_provenance(cap: Capability) -> dict:
        return {"source": cap.provider, "dataset": cap.label or cap.variable, "url": cap.docs or None,
                "license": cap.licence, "attribution": cap.institute, "retrievedAt": _now_iso(), "notes": []}

    # ------------------------------------------------------------------------------------- resolve
    def get(self, variable: str, lat: float | None = None, lon: float | None = None, start: date | None = None,
            end: date | None = None, **params: Any) -> Answer:
        return self.resolve(Query.make(variable, lat, lon, start, end, **params))

    def resolve(self, q: Query) -> Answer:
        var = get_variable(q.variable)
        if var.point and (q.lat is None or q.lon is None):
            raise ValueError(f"{q.variable} needs lat and lon")
        attempts: list[Attempt] = []
        caps = self.capabilities(q.variable)
        primary: Optional[Payload] = None
        primary_cap: Optional[Capability] = None
        skipped_better = False
        for cap in caps:
            if cap.tier == Tier.SAMPLE and self.mode == "live":
                continue  # sample stand-ins are considered last, below
            if self.mode == "sample" and cap.tier != Tier.SAMPLE:
                continue  # sample mode never touches a provider; no need to list each one as skipped
            reason = self._skip_reason(cap, q)
            if reason:
                attempts.append(self._skip(cap, reason, "primary"))
                skipped_better = skipped_better or reason != "outside coverage"
                continue
            payload, att = self._call(cap, q, "fallback" if skipped_better else "primary")
            attempts.append(att)
            if payload is not None and not payload.empty():
                primary, primary_cap = payload, cap
                break
            skipped_better = skipped_better or att.outcome == "error"

        flags: list[str] = []
        if primary is None:  # every live provider failed: a stale copy beats nothing, and says so
            for cap in caps:
                if cap.tier == Tier.SAMPLE:
                    continue
                hit = self.cache.get(q.cache_key(cap.provider), allow_stale=True)
                if hit is not None:
                    primary, primary_cap = copy.deepcopy(hit.value), cap
                    for prov in primary.provenance:
                        prov["cache"] = {"hit": True, "ageSeconds": round(hit.age()), "stale": True}
                    attempts.append(Attempt(cap.provider, "stale", f"stale copy from {hit.age():.0f} s ago",
                                            role="fallback"))
                    flags.append("stale_cache")
                    break
        if primary is None:
            sample_ok = self.mode == "sample" or var.sample_in_live
            for cap in caps:
                if cap.tier != Tier.SAMPLE:
                    continue
                if not sample_ok:
                    attempts.append(self._skip(cap, "sample data not used for this variable in live mode", "fallback"))
                    continue
                payload, att = self._call(cap, q, "fallback" if self.mode == "live" else "primary")
                attempts.append(att)
                if payload is not None and not payload.empty():
                    primary, primary_cap = payload, cap
                    if self.mode == "live" and cap.kind == "sample":
                        payload.warnings = payload.warnings + [{
                            "code": "not_connected", "message":
                            f"No live source answered {var.label.lower()}: synthetic sample data."}]
                    break
        if primary is None or primary_cap is None:
            ans = Answer(q, "unavailable", attempts=attempts)
            ans.warnings = [{"code": "unavailable", "message": f"No source could provide {var.label.lower()}."}]
            self._trace(ans)
            return ans

        contributors = [primary_cap.provider]
        provenance = list(primary.provenance)
        warnings = list(primary.warnings)
        data = primary.data
        if primary_cap.kind == "sample":
            flags.append("sample")
        if skipped_better and primary_cap.tier != Tier.SAMPLE:
            flags.append("fallback")
        status = "ok"
        if var.shape == "daily_series" and isinstance(data, list):
            data, extra = self._fuse(q, var, primary_cap, data, caps, attempts)
            for cap, payload, filled, added in extra:
                contributors.append(cap.provider)
                provenance += payload.provenance
                warnings += [w for w in payload.warnings if w not in warnings]
                warnings.append({"code": "gap_fill", "message":
                                 f"{filled} value(s) and {added} day(s) filled from {cap.label or cap.provider}."})
            if extra:
                flags.append("gap_filled")
            if q.start and q.end and find_gaps(data, var.fuse_fields, q.start, q.end):
                flags.append("incomplete")
                status = "partial"
        elif var.shape == "value" and var.fuse_fields and isinstance(data, dict):
            data, extra, layer_src = self._fuse_layers(q, var, primary_cap, data, caps, attempts)
            for cap, payload in extra:
                contributors.append(cap.provider)
                provenance += payload.provenance
                warnings += [w for w in payload.warnings if w not in warnings]
            if extra:
                flags.append("gap_filled")
            primary.meta = {**primary.meta, "layerSources": layer_src}
            if "sample" in layer_src.values() and primary_cap.kind != "sample":
                flags.append("partly_sample")
                sampled = sorted(k for k, v in layer_src.items() if v == "sample")
                warnings.append({"code": "partly_sample", "message":
                                 f"{', '.join(sampled)}: no live source answered; sample values shown."})
            if any(data.get(k) is None for k in var.fuse_fields if k in layer_src or k in data):
                flags.append("incomplete")
        ans = Answer(q, status, data, primary_cap.provider, contributors, primary_cap.kind, flags,
                     self._confidence(primary_cap, data, flags, primary.meta.get("quality")), provenance, warnings, attempts, dict(primary.meta))
        self._trace(ans)
        return ans

    def _fuse(self, q: Query, var, primary_cap: Capability, rows: list[dict], caps: list[Capability],
              attempts: list[Attempt]) -> tuple[list[dict], list]:
        rows = label(rows, primary_cap.provider)
        if primary_cap.tier == Tier.SAMPLE or not var.fuse_fields:
            return rows, []
        gaps = find_gaps(rows, var.fuse_fields, q.start, q.end)
        tried = {a.provider for a in attempts}
        extra = []
        for cap in caps:
            if not gaps:
                break
            if cap is primary_cap or cap.tier == Tier.SAMPLE or cap.provider in tried:
                continue  # never patch real data with samples; don't re-ask a source that already failed or was skipped
            if cap.slow and not self.fill_with_slow:
                attempts.append(self._skip(cap, "slow source not used for gap filling (FIELD_FUSE_SLOW=1 allows it)", "fill"))
                continue
            reason = self._skip_reason(cap, q)
            if reason:
                attempts.append(self._skip(cap, reason, "fill"))
                continue
            sub = Query(q.variable, q.lat, q.lon, gaps[0], gaps[-1], q.params)
            payload, att = self._call(cap, sub, "fill")
            attempts.append(att)
            if payload is None or payload.empty():
                continue
            rows, filled, added = merge_series(rows, payload.data, cap.provider, var.fuse_fields, q.start, q.end)
            if filled or added:
                extra.append((cap, payload, filled, added))
            gaps = find_gaps(rows, var.fuse_fields, q.start, q.end)
        return rows, extra

    def _fuse_layers(self, q: Query, var, primary_cap: Capability, data: dict, caps: list[Capability],
                     attempts: list[Attempt]) -> tuple[dict, list, dict]:
        """Layered values (context): each missing layer may come from the next source, then from sample data."""
        data = dict(data)
        layer_src = {k: primary_cap.provider for k in var.fuse_fields if data.get(k) is not None}
        missing = [k for k in var.fuse_fields if data.get(k) is None]
        tried = {a.provider for a in attempts}
        extra = []
        sample_ok = self.mode == "sample" or var.sample_in_live
        for cap in caps:
            if not missing:
                break
            if cap is primary_cap or cap.provider in tried:
                continue
            if cap.tier == Tier.SAMPLE and (not sample_ok or primary_cap.tier == Tier.SAMPLE):
                continue
            reason = self._skip_reason(cap, q) if cap.tier != Tier.SAMPLE else None
            if reason:
                attempts.append(self._skip(cap, reason, "fill"))
                continue
            payload, att = self._call(cap, q, "fill")
            attempts.append(att)
            if payload is None or payload.empty() or not isinstance(payload.data, dict):
                continue
            got = [k for k in missing if payload.data.get(k) is not None]
            for k in got:
                data[k] = payload.data[k]
                layer_src[k] = cap.provider if cap.kind != "sample" else "sample"
            if got:
                extra.append((cap, payload))
            missing = [k for k in missing if k not in got]
        return data, extra, layer_src

    def _confidence(self, primary: Capability, data: Any, flags: list[str], meta_quality: Any = None) -> float:
        if "sample" in flags:
            return 0.0
        conf = primary.confidence
        if isinstance(meta_quality, (int, float)):  # the provider says how good this particular answer is
            conf = round(float(meta_quality) * KIND_CONFIDENCE.get(primary.kind, 0.5), 3)
        if isinstance(data, list) and data and "gap_filled" in flags:
            by_provider = {c.provider: c.confidence for c in self._caps if c.variable == primary.variable}
            scores = []
            for r in data:
                base = by_provider.get(r.get("src"), conf)
                fill = [by_provider.get(p, 0.5) for p in r.get("filled", {}).values()]
                scores.append(min([base] + fill))
            conf = sum(scores) / len(scores)
        if "stale_cache" in flags:
            conf *= 0.8
        if "incomplete" in flags:
            conf *= 0.9
        return round(conf, 3)

    def _trace(self, ans: Answer) -> None:
        if debug_enabled():
            log.debug("hub: %s -> %s via %s flags=%s trail=%s", ans.query.variable, ans.status, ans.provider, ans.flags,
                      [(a.provider, a.outcome, a.reason) for a in ans.attempts])

    def get_many(self, queries: Mapping[str, Query]) -> dict[str, Answer]:
        """Resolve several queries at once (the overview loads soil, weather, forecast... in parallel)."""
        out: dict[str, Answer] = {}
        with ThreadPoolExecutor(max_workers=min(self.max_workers, max(1, len(queries)))) as pool:
            futures = {name: pool.submit(self.resolve, q) for name, q in queries.items()}
            for name, fut in futures.items():
                try:
                    out[name] = fut.result()
                except Exception as exc:  # noqa: BLE001 - a bad query must not sink the others
                    log.error("hub: query %s failed: %s", name, exc)
                    a = Answer(queries[name], "unavailable")
                    a.warnings = [{"code": "query_error", "message": str(exc)}]
                    out[name] = a
        return out

    # -------------------------------------------------------------------------------------- health
    def health(self) -> dict:
        providers = {}
        for p in self.providers():
            caps = [c for c in self._caps if c.provider == p]
            br = self._breakers[p]
            lim = self._limiters.get(p)
            ready = self._readiness(caps[0])
            st = self._stats[p].as_dict()
            state = ("off" if not any(self._tier_enabled(c) for c in caps) else "not_ready" if ready else
                     "down" if br.state == "open" else "degraded" if st["errors"] and not st["ok"] else
                     "ok" if st["ok"] else "unknown")
            providers[p] = {"state": state, "tier": caps[0].tier.name.lower(), "variables": sorted(c.variable for c in caps),
                            "institute": caps[0].institute, "notReadyBecause": ready, "circuit": br.state,
                            "retryInS": round(br.retry_in_s()), "rateTokens": round(lim.tokens, 1) if lim else None,
                            **st}
        return {"mode": self.mode, "european": self.european, "cache": self.cache.stats(), "providers": providers,
                "problems": [{k: v for k, v in p.items() if k != "detail" or debug_enabled()} for p in self.problems],
                "checkedAt": _now_iso()}

    def probe(self, providers: Iterable[str] | None = None, lat: float = REFERENCE_POINT[0],
              lon: float = REFERENCE_POINT[1]) -> list[dict]:
        """Actively call each provider once (bypassing the cache). Used by scripts/check_data_hub.py."""
        wanted = set(providers) if providers else None
        today = date.today()
        out = []
        for cap in self.capabilities():
            if wanted is not None and cap.provider not in wanted:
                continue
            if cap.tier == Tier.SAMPLE and self.mode == "live":
                continue
            row = {"provider": cap.provider, "variable": cap.variable, "tier": cap.tier.name.lower()}
            reason = self._readiness(cap) or (None if self._tier_enabled(cap) else "tier switched off")
            if reason:
                out.append({**row, "status": "skipped", "reason": reason})
                continue
            started = time.perf_counter()
            try:
                if cap.probe is not None:
                    result = cap.probe()
                else:
                    q = Query.make(cap.variable, lat if get_variable(cap.variable).point else None,
                                   lon if get_variable(cap.variable).point else None,
                                   today - timedelta(days=4), today - timedelta(days=1))
                    result = cap.fetch(q)
                data = result.data if isinstance(result, Payload) else result
                n = len(data) if isinstance(data, (list, dict)) else (0 if data is None else 1)
                out.append({**row, "status": "ok" if n else "empty", "ms": round(1000 * (time.perf_counter() - started)),
                            "items": n, "preview": repr(data)[:200]})
            except Exception as exc:  # noqa: BLE001 - the probe reports, it never raises
                out.append({**row, "status": "error", "ms": round(1000 * (time.perf_counter() - started)),
                            "reason": f"{type(exc).__name__}: {exc}"[:500],
                            "url": getattr(exc, "url", None),
                            "detail": traceback.format_exc() if debug_enabled() else None})
        return out
