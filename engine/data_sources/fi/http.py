"""One small HTTP client for every adapter: timeouts, retries, a short cache and debug logging.

Set FIELD_DEBUG=1 to log every request URL (API keys are masked) and the size of each answer.
"""
from __future__ import annotations

import logging
import os
import re
import time
from typing import Any

import httpx

log = logging.getLogger("data_sources.http")
USER_AGENT = "field-advisor/0.2 (+https://github.com/getnetdemil/farmer_advisor_agentic_ai)"
_cache: dict[str, tuple[float, Any]] = {}


class ProviderError(RuntimeError):
    """A provider could not be reached or answered with something unusable."""

    def __init__(self, provider: str, message: str, url: str | None = None):
        self.provider, self.url = provider, url
        super().__init__(f"{provider}: {message}")


def _mask(url: str) -> str:
    return re.sub(r"(api-key|apikey|key)=[^&]+", r"\1=***", url)


def get(provider: str, url: str, params: dict | None = None, *, as_json: bool = False,
        ttl_s: float = 900, timeout_s: float = 20, retries: int = 2) -> Any:
    request = httpx.Request("GET", url, params=params)
    key = str(request.url)
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < ttl_s:
        log.debug("cache hit %s", _mask(key))
        return hit[1]
    last: Exception | None = None
    for attempt in range(retries + 1):
        try:
            with httpx.Client(timeout=timeout_s, headers={"User-Agent": USER_AGENT}, follow_redirects=True) as c:
                r = c.send(request)
            log.debug("%s %s -> %s (%d bytes)", provider, _mask(key), r.status_code, len(r.content))
            if r.status_code == 429 or r.status_code >= 500:
                raise ProviderError(provider, f"HTTP {r.status_code}", _mask(key))
            if r.status_code >= 400:
                # Client errors do not get better with a retry. Show the start of the body for debugging.
                raise ProviderError(provider, f"HTTP {r.status_code}: {r.text[:300]}", _mask(key))
            body = r.json() if as_json else r.text
            _cache[key] = (time.monotonic(), body)
            return body
        except ProviderError as exc:
            last = exc
            if "HTTP 4" in str(exc) and "429" not in str(exc):
                break
        except (httpx.HTTPError, ValueError) as exc:
            last = ProviderError(provider, f"{type(exc).__name__}: {exc}", _mask(key))
        if attempt < retries:
            time.sleep(1.5 * (attempt + 1))
    if os.getenv("FIELD_DEBUG") == "1":
        log.error("giving up on %s: %s", _mask(key), last)
    raise last  # type: ignore[misc]


def post_json(provider: str, url: str, body: dict, *, ttl_s: float = 900, timeout_s: float = 30,
              retries: int = 2) -> Any:
    """POST a JSON body and parse a JSON answer (PxWeb queries). Same cache, retries and debug logging as get()."""
    import json as _json

    key = url + "#" + _json.dumps(body, sort_keys=True)
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < ttl_s:
        log.debug("cache hit POST %s", _mask(url))
        return hit[1]
    last: Exception | None = None
    for attempt in range(retries + 1):
        try:
            with httpx.Client(timeout=timeout_s, headers={"User-Agent": USER_AGENT}, follow_redirects=True) as c:
                r = c.post(url, json=body)
            log.debug("%s POST %s -> %s (%d bytes)", provider, _mask(url), r.status_code, len(r.content))
            if r.status_code == 429 or r.status_code >= 500:
                raise ProviderError(provider, f"HTTP {r.status_code}", _mask(url))
            if r.status_code >= 400:
                raise ProviderError(provider, f"HTTP {r.status_code}: {r.text[:300]}", _mask(url))
            out = r.json()
            _cache[key] = (time.monotonic(), out)
            return out
        except ProviderError as exc:
            last = exc
            if "HTTP 4" in str(exc) and "429" not in str(exc):
                break
        except (httpx.HTTPError, ValueError) as exc:
            last = ProviderError(provider, f"{type(exc).__name__}: {exc}", _mask(url))
        if attempt < retries:
            time.sleep(1.5 * (attempt + 1))
    if os.getenv("FIELD_DEBUG") == "1":
        log.error("giving up on POST %s: %s", _mask(url), last)
    raise last  # type: ignore[misc]
