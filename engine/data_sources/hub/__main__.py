"""Command line for the unified data layer.

    PYTHONPATH=engine:api:. python -m data_sources.hub sources            # chains and readiness (no network)
    PYTHONPATH=engine:api:. python -m data_sources.hub probe [provider..]  # call each ready provider once
    PYTHONPATH=engine:api:. python -m data_sources.hub get weather.daily --lat 60.81 --lon 23.49 --days 10

Add FIELD_DATA=sample to try it offline, FIELD_EU=0 to leave out European sources, FIELD_DEBUG=1 for tracebacks.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from datetime import date, timedelta

from . import REFERENCE_POINT, default_hub


def _print_sources(hub) -> None:
    for v in hub.describe():
        print(f"\n{v['variable']}  ({v['label']})")
        for i, s in enumerate(v["sources"], 1):
            state = "ready" if s["ready"] else f"NOT READY: {s['notReadyBecause']}"
            print(f"  {i}. {s['provider']:<14} {s['tier']:<9} {s['kind']:<11} conf {s['confidence']:.2f}  {state}")
    if getattr(hub, "problems", None):
        print("\nConnector modules that failed to load:")
        for p in hub.problems:
            print(f"  {p['module']}: {p['error']}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m data_sources.hub", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sources")
    pr = sub.add_parser("probe")
    pr.add_argument("providers", nargs="*")
    g = sub.add_parser("get")
    g.add_argument("variable")
    g.add_argument("--lat", type=float, default=REFERENCE_POINT[0])
    g.add_argument("--lon", type=float, default=REFERENCE_POINT[1])
    g.add_argument("--days", type=int, default=7)
    g.add_argument("--param", action="append", default=[], help="key=value passed to the provider")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if os.getenv("FIELD_DEBUG") == "1" else logging.WARNING, stream=sys.stderr)
    hub = default_hub(os.getenv("FIELD_DATA", "live"))
    print(f"mode={hub.mode} european={hub.european}", file=sys.stderr)

    if args.cmd == "sources":
        _print_sources(hub)
        return 0
    if args.cmd == "probe":
        failed = 0
        for r in hub.probe(args.providers or None):
            mark = {"ok": "OK  ", "empty": "EMPTY", "skipped": "SKIP", "error": "FAIL"}[r["status"]]
            line = f"{mark} {r['provider']:<14} {r['variable']:<22}"
            if r["status"] in ("ok", "empty"):
                line += f" {r['ms']} ms, {r['items']} item(s)  {r['preview'][:90]}"
            else:
                line += f" {r.get('reason')}"
                if r.get("url"):
                    line += f"\n      request: {r['url']}"
                if r.get("detail"):
                    line += "\n" + r["detail"]
            failed += r["status"] == "error"
            print(line)
        return 1 if failed else 0
    # get
    params = dict(p.split("=", 1) for p in args.param)
    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=args.days - 1)
    if args.variable == "weather.forecast":
        start, end = date.today(), date.today() + timedelta(days=args.days - 1)
    try:
        ans = hub.get(args.variable, args.lat, args.lon, start, end, **params)
    except Exception as exc:  # debugging block: say what was asked and why it failed
        print(f"query failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        if os.getenv("FIELD_DEBUG") == "1":
            raise
        return 2
    print(json.dumps(ans.as_dict(), indent=2, ensure_ascii=False, default=str))
    return 0 if ans.ok else 1


if __name__ == "__main__":
    sys.exit(main())
