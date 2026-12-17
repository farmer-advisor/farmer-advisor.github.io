"""Command line checks for the European sources.

    PYTHONPATH=engine python -m data_sources.eu sources          # table of sources and terms
    PYTHONPATH=engine python -m data_sources.eu check            # which credentials and packages are set up
    PYTHONPATH=engine python -m data_sources.eu try eurostat     # one small live call (needs network)
    PYTHONPATH=engine python -m data_sources.eu try cdse-stac --lat 60.45 --lon 22.27

Add FIELD_DEBUG=1 to see every request and the full error.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
import traceback
from datetime import date, timedelta

from .catalogue import SOURCES, as_table
from .models import BBox, Point


def check() -> int:
    packages = {"cdsapi": "ERA5-Land downloads", "eccodes": "GRIB forecast decoding",
                "jwt": "CLMS login (pip install 'pyjwt[crypto]')"}
    for s in SOURCES.values():
        creds = [c.split(" ")[0] for c in s.credentials]
        missing = [c for c in creds if not os.environ.get(c)]
        if s.id == "era5land" and os.path.exists(os.path.expanduser("~/.cdsapirc")):
            missing = []
        if s.access == "free_registration_and_request":
            state = "manual download, then use the parser"
        else:
            state = "ready" if not missing else f"missing {', '.join(missing)}"
        print(f"{s.id:12s} {s.access:32s} {state}")
    for mod, why in packages.items():
        print(f"package {mod:8s} {'installed' if importlib.util.find_spec(mod) else 'not installed'} ({why})")
    return 0


def try_source(name: str, lat: float, lon: float) -> int:
    end = date.today() - timedelta(days=7)
    start = end - timedelta(days=30)
    if name == "eurostat":
        from .eurostat import EurostatClient
        r = EurostatClient().regional_crops(crops=["C1300"], last_years=3)
    elif name == "cdse-stac":
        from .cdse import CdseClient
        r = CdseClient().search_scenes(BBox.around(Point(lat=lat, lon=lon), 0.01), start, end)
    elif name == "cdse-ndvi":
        from .cdse import CdseClient
        r = CdseClient().vegetation_index_series(Point(lat=lat, lon=lon), start, end)
    elif name == "era5land":
        from .ecmwf import Era5LandClient
        r = Era5LandClient().daily(lat, lon, start, start + timedelta(days=6))
    elif name == "ecmwf-open":
        from .ecmwf import OpenForecastClient
        r = OpenForecastClient().daily(lat, lon, days=3)
    elif name == "soilgrids":
        from .soil_eu import SoilGridsClient
        r = SoilGridsClient().profile(lat, lon)
    elif name == "clms":
        from .clms import ClmsClient
        r = ClmsClient().search("vegetation phenology")
    elif name == "eumetsat":
        from .eumetsat import EumetsatClient
        r = EumetsatClient().search("ascat_soil_moisture_12km", BBox.around(Point(lat=lat, lon=lon), 0.5), start, end)
    else:
        print(f"unknown source {name}", file=sys.stderr)
        return 2
    print(json.dumps(r.model_dump(mode="json"), indent=2, default=str)[:4000])
    return 0 if r.ok else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m data_sources.eu")
    ap.add_argument("command", choices=["sources", "check", "try"])
    ap.add_argument("name", nargs="?")
    ap.add_argument("--lat", type=float, default=60.45)  # Turku region farmland
    ap.add_argument("--lon", type=float, default=22.27)
    a = ap.parse_args(argv)
    try:
        if a.command == "sources":
            print(as_table())
            return 0
        if a.command == "check":
            return check()
        return try_source(a.name or "eurostat", a.lat, a.lon)
    except Exception as e:  # last-resort guard so the CLI always explains itself
        print(f"error: {type(e).__name__}: {e}", file=sys.stderr)
        if os.environ.get("FIELD_DEBUG") == "1":
            traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
