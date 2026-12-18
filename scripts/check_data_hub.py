"""Live check of every data source through the unified data layer. Run it on a machine with internet.

    PYTHONPATH=engine:api:. python scripts/check_data_hub.py              # all providers
    PYTHONPATH=engine:api:. python scripts/check_data_hub.py fmi syke     # some providers
    FIELD_DEBUG=1 PYTHONPATH=engine:api:. python scripts/check_data_hub.py --full

It prints (1) each variable's source chain and why a source is not ready (missing credentials, package or
file), (2) one live call per ready provider at Jokioinen, and with --full (3) a full resolve of every point
variable, showing which source answered, its quality flags and the attempt trail. Credentials it looks for:
MML_API_KEY, CDSAPI_KEY (or ~/.cdsapirc), CDSE_CLIENT_ID/SECRET; local files AGRI4CAST_CSV, LUCAS_TOPSOIL_CSV.
Exit code 1 when any ready provider failed, so it can run in a scheduled job.
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import traceback
from datetime import date, timedelta

from data_sources.hub import REFERENCE_POINT, default_hub
from data_sources.hub.__main__ import _print_sources


def full_resolve(hub, lat: float, lon: float) -> None:
    today = date.today()
    print("\n=== Full resolve at", lat, lon)
    for var, start, end in [("weather.daily", today - timedelta(days=10), today - timedelta(days=1)),
                            ("weather.forecast", today, today + timedelta(days=6)),
                            ("soil.class", None, None), ("climate.monthly", None, None),
                            ("groundwater.level", None, None), ("context.areas", None, None),
                            ("drought.index", None, None), ("hydrology.discharge", None, None),
                            ("hydrology.water_level", None, None), ("land.parcel", None, None),
                            ("airspace.uas_zones", None, None)]:
        try:
            ans = hub.get(var, lat, lon, start, end)
            q = ans.quality()
            print(f"\n{var}: {ans.status} via {q['provider']} kind={q['kind']} conf={q['confidence']} flags={q['flags']}")
            for a in ans.attempts:
                print(f"   - {a.provider:<14} {a.outcome:<7} {a.reason[:150]}")
        except Exception as exc:  # debugging block: one variable must not stop the check
            print(f"\n{var}: CRASHED {type(exc).__name__}: {exc}")
            if os.getenv("FIELD_DEBUG") == "1":
                traceback.print_exc()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("providers", nargs="*")
    ap.add_argument("--lat", type=float, default=REFERENCE_POINT[0])
    ap.add_argument("--lon", type=float, default=REFERENCE_POINT[1])
    ap.add_argument("--full", action="store_true", help="also resolve every point variable end to end")
    args = ap.parse_args()
    logging.basicConfig(level=logging.DEBUG if os.getenv("FIELD_DEBUG") == "1" else logging.WARNING)
    hub = default_hub("live", os.getenv("FIELD_EU", "1") != "0")
    print("=== Source chains")
    _print_sources(hub)
    print("\n=== Live probe (one call per provider, cache bypassed)")
    failed = []
    for r in hub.probe(args.providers or None, args.lat, args.lon):
        status = r["status"].upper()
        extra = (f"{r['ms']} ms, {r['items']} item(s)" if r["status"] in ("ok", "empty")
                 else r.get("reason", ""))
        print(f"{status:<8} {r['provider']:<14} {r['variable']:<22} {extra}")
        if r.get("url"):
            print(f"         request: {r['url']}")
        if r.get("detail"):
            print(r["detail"])
        if r["status"] == "error":
            failed.append(r["provider"])
    if args.full:
        full_resolve(hub, args.lat, args.lon)
    print("\n=== Summary:", "all ready providers answered" if not failed else f"failed: {', '.join(sorted(set(failed)))}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
