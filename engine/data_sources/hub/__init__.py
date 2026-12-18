"""Unified data layer: one registry and resolver for every Finnish and European data source.

Quick start::

    from data_sources.hub import default_hub
    hub = default_hub("live")
    ans = hub.get("weather.daily", lat=60.81, lon=23.49, start=d0, end=d1)

Plug a connector in by defining ``hub_capabilities()`` in its module (see discovery.py). Domain model in
model.py, vocabulary in variables.py, resilience (cache, rate limits, circuit breakers) in resilience.py,
series fusion in fusion.py, the resolver in hub.py. CLI: ``PYTHONPATH=engine python -m data_sources.hub``.
"""
from __future__ import annotations

import logging
import os
from typing import Any, Callable, Iterable, Optional

from .hub import REFERENCE_POINT, DataHub
from .model import Answer, Attempt, Capability, Payload, Query, RateSpec, Tier, Variable
from .resilience import AnswerCache, CircuitBreaker, RateLimiter
from .variables import VARIABLES, get_variable, register_variable

log = logging.getLogger("data_sources.hub")
__all__ = ["DataHub", "Answer", "Attempt", "Capability", "Payload", "Query", "RateSpec", "Tier", "Variable",
           "AnswerCache", "CircuitBreaker", "RateLimiter", "VARIABLES", "get_variable", "register_variable",
           "default_hub", "build_capabilities", "REFERENCE_POINT"]


def build_capabilities(*, connector: Optional[Callable[[str, Callable[[], Any]], Any]] = None, eu_data: Any = None,
                       discover: bool = True, problems: Optional[list] = None, **eu_clients: Any) -> list[Capability]:
    from . import adapters_eu, adapters_fi, adapters_sample
    caps = adapters_sample.capabilities() + adapters_fi.capabilities(connector)
    try:
        from . import adapters_more
        caps += adapters_eu.capabilities(eu_data, **eu_clients) + adapters_more.capabilities()
    except Exception as exc:  # noqa: BLE001 - the EU package needs pydantic; the app runs without it
        log.warning("hub: European adapters not loaded: %s", exc)
        if problems is not None:
            problems.append({"module": "data_sources.hub.adapters_eu", "error": f"{type(exc).__name__}: {exc}"})
    if discover:
        from .discovery import discover as _discover
        found, probs = _discover()
        caps += found
        if problems is not None:
            problems += probs
    return caps


def default_hub(mode: Optional[str] = None, european: Optional[bool] = None, *,
                extra: Iterable[Capability] = (), **kw: Any) -> DataHub:
    """Hub configured from the environment.

    FIELD_DATA=sample|live (default sample). FIELD_EU=0 switches the European tier off in live mode (default on;
    sources without credentials are skipped anyway). FIELD_CACHE_DIR keeps the cache on disk.
    """
    mode = mode or os.getenv("FIELD_DATA", "sample")
    if european is None:
        european = os.getenv("FIELD_EU", "1") != "0"
    problems: list = []
    hub = DataHub(build_capabilities(problems=problems, **kw), mode=mode, european=european)
    for c in extra:
        hub.register(c)
    hub.problems = problems  # type: ignore[attr-defined]
    return hub
