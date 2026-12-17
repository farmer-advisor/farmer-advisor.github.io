"""Thin HTTP layer for the EU connectors.

If the shared Finnish client (data_sources.fi.http) is importable, its ProviderError is reused so
that the app catches one error type for every provider. The transport itself is a small stdlib
client with retries, so the EU package works with no extra dependency and tests can swap in a
fake transport (see FakeTransport in engine/tests/test_eu_sources.py).
"""
from __future__ import annotations

import json
import logging
import os
import random
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

log = logging.getLogger("data_sources.eu")
DEBUG = os.environ.get("FIELD_DEBUG") == "1"
if DEBUG:
    logging.basicConfig(level=logging.DEBUG)
    log.setLevel(logging.DEBUG)

try:  # Reuse the shared error type when the Finnish package is present.
    from data_sources.fi.http import ProviderError as _SharedProviderError  # type: ignore
except Exception:  # pragma: no cover - depends on the other package
    _SharedProviderError = None


_Base = _SharedProviderError or Exception


class ProviderError(_Base):  # type: ignore[misc, valid-type]
    """A provider could not deliver. Carries enough context to debug without a traceback.

    Subclasses the shared data_sources.fi.http.ProviderError when present, so code that already
    catches Finnish provider failures also catches the European ones.
    """

    def __init__(self, source: str, message: str, *, status: int | None = None,
                 url: str | None = None, retryable: bool = False):
        prefix = f"{source}: "
        bare = message[len(prefix):] if message.startswith(prefix) else message
        if _SharedProviderError is not None:
            super().__init__(source, bare, _redact(url) if url else None)
        else:
            super().__init__(prefix + bare)
        self.source, self.status, self.url, self.retryable = source, status, url, retryable
        self.provider = source
        self.message = prefix + bare

    def __str__(self) -> str:
        return self.message

    def to_error(self) -> dict[str, Any]:
        return _error_dict(self)


class MissingCredentials(ProviderError):
    """The source needs an account or key that is not configured."""

    def __init__(self, source: str, env_vars: list[str], how: str):
        super().__init__(source, f"{source}: set {', '.join(env_vars)}. {how}")
        self.env_vars = env_vars


class MissingDependency(ProviderError):
    def __init__(self, source: str, package: str, purpose: str):
        super().__init__(source, f"{source}: install '{package}' to {purpose} (pip install {package})")
        self.package = package


def _error_dict(e: "ProviderError") -> dict[str, Any]:
    out = {"source": e.source, "message": e.message, "status": e.status, "retryable": e.retryable}
    if DEBUG and e.url:
        out["url"] = _redact(e.url)
    return out


def _redact(url: str) -> str:
    """Drop query values that look like secrets before a URL reaches a log or an error."""
    parts = urllib.parse.urlsplit(url)
    q = [(k, "***" if any(s in k.lower() for s in ("key", "token", "secret", "password")) else v)
         for k, v in urllib.parse.parse_qsl(parts.query)]
    return urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(q)))


@dataclass
class Response:
    status: int
    body: bytes
    headers: dict[str, str] = field(default_factory=dict)

    def json(self) -> Any:
        return json.loads(self.body.decode("utf-8"))

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")


Transport = Callable[[str, str, dict[str, str], Optional[bytes], float], Response]


def urllib_transport(method: str, url: str, headers: dict[str, str], body: Optional[bytes],
                     timeout: float) -> Response:
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return Response(r.status, r.read(), dict(r.headers))
    except urllib.error.HTTPError as e:
        return Response(e.code, e.read() or b"", dict(e.headers or {}))


class HttpClient:
    """Retries 429 and 5xx with exponential backoff and jitter; raises ProviderError otherwise."""

    RETRY_STATUS = {429, 500, 502, 503, 504}

    def __init__(self, source: str, *, transport: Transport | None = None, timeout: float = 60,
                 retries: int = 3, backoff: float = 1.5, user_agent: str = "field-advisor-fi/0.1"):
        self.source = source
        self.transport = transport or urllib_transport
        self.timeout, self.retries, self.backoff = timeout, retries, backoff
        self.user_agent = user_agent

    def request(self, method: str, url: str, *, params: dict | list | None = None,
                headers: dict[str, str] | None = None, json_body: Any = None,
                form: dict[str, str] | None = None, ok: tuple[int, ...] = (200, 201, 202)) -> Response:
        if params:
            url = f"{url}{'&' if '?' in url else '?'}{urllib.parse.urlencode(params, doseq=True)}"
        h = {"User-Agent": self.user_agent, "Accept": "application/json, */*"}
        h.update(headers or {})
        body = None
        if json_body is not None:
            body, h["Content-Type"] = json.dumps(json_body).encode(), "application/json"
        elif form is not None:
            body = urllib.parse.urlencode(form).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded"

        last: Exception | None = None
        for attempt in range(self.retries + 1):
            t0 = time.monotonic()
            try:
                r = self.transport(method, url, h, body, self.timeout)
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                last = ProviderError(self.source, f"{self.source}: network error {type(e).__name__}: {e}",
                                     url=url, retryable=True)
                log.debug("%s %s attempt %d network error %r", method, _redact(url), attempt, e)
            else:
                log.debug("%s %s -> %s in %.2fs (%d bytes)", method, _redact(url), r.status,
                          time.monotonic() - t0, len(r.body))
                if r.status in ok:
                    return r
                snippet = r.text[:300].replace("\n", " ")
                last = ProviderError(self.source, f"{self.source}: HTTP {r.status}: {snippet}",
                                     status=r.status, url=url, retryable=r.status in self.RETRY_STATUS)
                if r.status in (401, 403):
                    last.message += " (check credentials and that your account has access to this dataset)"
                if r.status not in self.RETRY_STATUS:
                    raise last
            if attempt < self.retries:
                time.sleep(self.backoff ** attempt * (0.5 + random.random() / 2))
        assert last is not None
        raise last

    def get_json(self, url: str, **kw) -> Any:
        r = self.request("GET", url, **kw)
        try:
            return r.json()
        except ValueError as e:
            raise ProviderError(self.source, f"{self.source}: response is not JSON ({e}): {r.text[:200]}",
                                url=url) from e

    def post_json(self, url: str, body: Any, **kw) -> Any:
        r = self.request("POST", url, json_body=body, **kw)
        try:
            return r.json() if r.body else {}
        except ValueError as e:
            raise ProviderError(self.source, f"{self.source}: response is not JSON ({e})", url=url) from e

    def get_bytes(self, url: str, **kw) -> bytes:
        return self.request("GET", url, **kw).body


def env(name: str) -> str | None:
    v = os.environ.get(name)
    return v.strip() if v and v.strip() else None
