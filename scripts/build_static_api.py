"""Snapshot the API's sample-mode answers as static JSON, for the GitHub Pages build.

GitHub Pages serves files only, so it cannot run the Python API. This script calls the real API in
process (FIELD_DATA=sample) and writes its answers to a folder that the web app reads when it is built
without an API address (see web/src/lib/staticApi.ts).

Run from the repo root:
    PYTHONPATH=engine:api:. python scripts/build_static_api.py --out web/public/sample-api
Options:
    --as-of YYYY-MM-DD   the "today" of the snapshot (default 2026-07-10, mid season, so the advisor has work)
    --debug              print every request and its status

What it writes:
    manifest.json                         as-of date, sample sites (slug, name, lat, lon), demo field
    app-info.json, stations.json, layers.json, places.json, region.json
    explorer/<section>/<slug>.json        soil, forecast, context, climate per sample site
    explorer/weather/<slug>-<days>.json   7, 30 and 90 day periods
    explorer/groundwater/<slug>-<km>.json 10, 25 and 50 km radius
    explorer/<section>/outside.json       the answer for a point outside Finland
    advisor/demo-draft.json               the form values of the demo field
    advisor/demo-request.json             the request those values make
    advisor/recommend.json, advisor/scenarios.json, receipts/<id>.json
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import re
import sys
import traceback
import unicodedata
from datetime import date, timedelta
from pathlib import Path

os.environ["FIELD_DATA"] = "sample"  # must be set before the API modules are imported

from fastapi.testclient import TestClient  # noqa: E402

import explorer  # noqa: E402
import main  # noqa: E402
from data_sources.fi import places, region  # noqa: E402

SECTIONS = ("soil", "forecast", "context", "climate")
WEATHER_DAYS = (7, 30, 90)        # the Period choices in web/src/components/explorer/WeatherTab.tsx
RADII_KM = (10, 25, 50)           # the Search radius choices in web/src/components/explorer/ContextTabs.tsx
OUTSIDE = {"lat": 59.33, "lon": 18.07}  # Stockholm: outside the coverage polygon
# Must match PRESETS in web/src/components/advisor/ScenarioPanel.tsx
SCENARIOS = [{"kind": "delay", "days": 2, "label": "Wait 2 days"},
             {"kind": "scale_irrigation", "factor": 0.75, "label": "Apply 25% less"},
             {"kind": "no_forecast_rain", "label": "No rain falls"}]


class SnapshotError(RuntimeError):
    pass


def slugify(name: str) -> str:
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")


def demo_draft(as_of: date) -> dict:
    """Form values of the demo field, with the same keys as EMPTY in web/src/components/advisor/draft.ts."""
    return {"name": "Demo field, Jokioinen", "lat": "60.81", "lon": "23.49", "area": "2", "soilClass": "", "waterTable": "no",
            "awc": "", "rootDepth": "", "crop": "strawberry", "planted": str(as_of - timedelta(days=40)), "ends": "",
            "system": "drip", "rate": "2", "efficiency": "", "hours": "", "shortest": "", "blocked": [], "mulch": "none",
            "wetted": "", "unit": "mm", "events": [{"kind": "wetted", "date": str(as_of - timedelta(days=4))}]}


def to_request(d: dict) -> dict:
    """Python copy of toRequest() in draft.ts. Keys whose value is undefined there are left out here."""
    def num(s: str):
        return None if s.strip() == "" else float(s) if "." in s else int(s)

    def clean(obj):
        if isinstance(obj, dict):
            return {k: clean(v) for k, v in obj.items() if v is not None}
        return obj

    rate, awc, root = num(d["rate"]), num(d["awc"]), num(d["rootDepth"])
    return clean({
        "events": d["events"],
        "config": {
            "name": d["name"].strip() or None, "location": {"lat": float(d["lat"]), "lon": float(d["lon"])},
            "areaHa": num(d["area"]), "crop": d["crop"], "plantingDate": d["planted"], "expectedEndDate": d["ends"] or None,
            "irrigation": {"system": d["system"],
                           "applicationRate": None if rate is None else {"value": rate, "unit": f"{d['unit']}/h"},
                           "efficiencyPct": num(d["efficiency"]), "maxHoursPerDay": num(d["hours"]),
                           "minEventMinutes": num(d["shortest"]), "blockedWeekdays": d["blocked"], "mulch": d["mulch"],
                           "wettedPct": num(d["wetted"])},
            "soil": {"soilClass": d["soilClass"] or None,
                     "availableWater": None if awc is None else {"value": awc, "unit": "in/in"},
                     "rootDepth": None if root is None else {"value": root, "unit": d["unit"]},
                     "shallowWaterTable": None if d["waterTable"] == "unsure" else d["waterTable"] == "yes"},
        },
    })


class Snapshot:
    def __init__(self, out: Path, as_of: date, debug: bool):
        self.out, self.as_of, self.debug = out, as_of, debug
        self.client = TestClient(main.app, raise_server_exceptions=True)
        self.files = 0
        if not debug:  # the test client logs every request at INFO
            for name in ("httpx", "httpx2", "api", "services", "datasource"):
                logging.getLogger(name).setLevel(logging.WARNING)
        explorer.today = lambda: as_of
        main.services.today = lambda: as_of

    def write(self, rel: str, data) -> None:
        path = self.out / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        self.files += 1

    def call(self, method: str, url: str, **kw):
        r = self.client.request(method, url, **kw)
        if self.debug:
            print(f"[debug] {method} {url} {kw.get('params', '')} -> {r.status_code}", file=sys.stderr)
        if r.status_code != 200:
            raise SnapshotError(f"{method} {url} {kw.get('params', '')} answered {r.status_code}: {r.text[:300]}")
        return r.json()

    def run(self) -> None:
        for name in ("app-info", "stations", "layers"):
            self.write(f"{name}.json", self.call("GET", f"/api/{name}"))

        all_places = [p for p in places.find("") if region.covered(p["lat"], p["lon"])]
        if not all_places:
            raise SnapshotError("The offline gazetteer returned no places inside the coverage area.")
        sites = []
        for p in all_places:
            slug = slugify(p["name"])
            sites.append({"slug": slug, "name": p["name"], "region": p["region"], "lat": p["lat"], "lon": p["lon"]})
        if len({s["slug"] for s in sites}) != len(sites):
            raise SnapshotError("Two sample sites have the same slug.")
        self.write("places.json", [{"label": p["label"], "name": p["name"], "region": p["region"], "kind": "place",
                                    "lat": p["lat"], "lon": p["lon"], "source": p["source"]} for p in all_places])
        self.write("region.json", {"bbox": list(region.BBOX), "polygon": [list(xy) for xy in region.FINLAND]})

        for s in sites:
            q = {"lat": s["lat"], "lon": s["lon"]}
            for section in SECTIONS:
                self.write(f"explorer/{section}/{s['slug']}.json", self.call("GET", f"/api/explorer/{section}", params=q))
            for days in WEATHER_DAYS:
                params = {**q, "start": str(self.as_of - timedelta(days=days)), "end": str(self.as_of - timedelta(days=1))}
                self.write(f"explorer/weather/{s['slug']}-{days}.json", self.call("GET", "/api/explorer/weather", params=params))
            for km in RADII_KM:
                self.write(f"explorer/groundwater/{s['slug']}-{km}.json",
                           self.call("GET", "/api/explorer/groundwater", params={**q, "radiusKm": km}))
        for section in (*SECTIONS, "weather", "groundwater"):
            self.write(f"explorer/{section}/outside.json", self.call("GET", f"/api/explorer/{section}", params=OUTSIDE))

        draft = demo_draft(self.as_of)
        request = to_request(draft)
        headers = {"x-app-request": "1"}
        advice = self.call("POST", "/api/advisor/recommend", json=request, headers=headers)
        if advice.get("status") != "ok":
            raise SnapshotError(f"The demo field did not get advice on {self.as_of}: {json.dumps(advice)[:300]}")
        scenarios = self.call("POST", "/api/advisor/scenarios", json={**request, "scenarios": SCENARIOS}, headers=headers)
        receipt = self.call("GET", f"/api/receipts/{advice['receiptId']}")
        self.write("advisor/demo-draft.json", draft)
        self.write("advisor/demo-request.json", request)
        self.write("advisor/recommend.json", advice)
        self.write("advisor/scenarios.json", scenarios)
        self.write(f"receipts/{advice['receiptId']}.json", receipt)

        self.write("manifest.json", {"asOf": str(self.as_of), "sites": sites, "weatherDays": list(WEATHER_DAYS),
                                     "radiiKm": list(RADII_KM), "receiptId": advice["receiptId"]})


def main_cli(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=Path("web/public/sample-api"))
    ap.add_argument("--as-of", type=date.fromisoformat, default=date(2026, 7, 10))
    ap.add_argument("--debug", action="store_true", default=os.getenv("FIELD_DEBUG") == "1")
    args = ap.parse_args(argv)
    snap = Snapshot(args.out, args.as_of, args.debug)
    try:
        snap.run()
    except SnapshotError as exc:
        print(f"Snapshot failed: {exc}", file=sys.stderr)
        return 1
    except Exception:  # an API or engine bug: show the whole trace, it is a build log
        print("Snapshot failed with an unexpected error:", file=sys.stderr)
        traceback.print_exc()
        return 2
    size = sum(f.stat().st_size for f in args.out.rglob("*.json"))
    print(f"Wrote {snap.files} files ({size / 1e6:.1f} MB) to {args.out}, as of {args.as_of}.")
    return 0


if __name__ == "__main__":
    sys.exit(main_cli())
