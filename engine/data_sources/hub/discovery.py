"""Find capabilities that connectors declare themselves.

Any module under data_sources.fi or data_sources.eu may define::

    def hub_capabilities() -> list[Capability]: ...

and the hub picks it up at start, so adding a connector never means editing a shared registry file. A
discovered capability replaces a built-in one with the same (provider, variable).
"""
from __future__ import annotations

import importlib
import logging
import pkgutil
import traceback

from .model import Capability

log = logging.getLogger("data_sources.hub")
PACKAGES = ("data_sources.fi", "data_sources.eu")


def discover(packages: tuple[str, ...] = PACKAGES) -> tuple[list[Capability], list[dict]]:
    """Returns (capabilities, problems). A broken module is reported, never fatal."""
    caps: list[Capability] = []
    problems: list[dict] = []
    for pkg_name in packages:
        try:
            pkg = importlib.import_module(pkg_name)
        except Exception as exc:  # noqa: BLE001
            problems.append({"module": pkg_name, "error": f"{type(exc).__name__}: {exc}"})
            continue
        for info in pkgutil.iter_modules(pkg.__path__):
            if info.name.startswith("_") or info.name in ("fixtures", "tests"):
                continue
            name = f"{pkg_name}.{info.name}"
            try:
                mod = importlib.import_module(name)
                fn = getattr(mod, "hub_capabilities", None)
                if fn is None:
                    continue
                found = list(fn())
                bad = [c for c in found if not isinstance(c, Capability)]
                if bad:
                    raise TypeError(f"hub_capabilities returned {type(bad[0]).__name__}, expected Capability")
                caps += found
                log.debug("hub: %s declares %d capabilities", name, len(found))
            except Exception as exc:  # noqa: BLE001 - one broken connector must not stop the app
                log.warning("hub: could not load capabilities from %s: %s", name, exc)
                problems.append({"module": name, "error": f"{type(exc).__name__}: {exc}",
                                 "detail": traceback.format_exc()})
    return caps, problems
