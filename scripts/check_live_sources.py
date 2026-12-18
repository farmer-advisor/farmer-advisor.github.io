"""Run this on your own machine to check every live Finnish source before using FIELD_DATA=live.

    PYTHONPATH=engine:api:. python scripts/check_live_sources.py [--lat 60.81 --lon 23.49]

It prints what each provider returned, and the service's own description when a query is rejected,
so wrong parameter or layer names are easy to fix. Set MML_API_KEY first to test place search.
"""
from __future__ import annotations

import argparse
import logging
import os
import traceback
from datetime import date, timedelta

from data_sources.fi import (context_fi, digitraffic, fmi, fmi_more, gtk, http, luke, mml, mml_more, ruokavirasto,
                             statfi, syke, traficom)


def check(name, fn):
    print(f"\n=== {name}")
    try:
        out = fn()
        print("OK:", out)
        return True
    except Exception as exc:  # debugging block: show the full error and the request that caused it
        print(f"FAILED: {type(exc).__name__}: {exc}")
        if getattr(exc, "url", None):
            print("Request:", exc.url)
        if os.getenv("FIELD_DEBUG") == "1":
            traceback.print_exc()
        return False


def national(res):
    """The national connectors return a SourceResult instead of raising. Raise here so check() reports it."""
    if not res.ok:
        raise RuntimeError(f"{res.error['message']} | url={res.error.get('url')} | hint={res.error.get('hint')}")
    data = res.data
    return data[:3] if isinstance(data, list) else data


def describe(query_id: str) -> str:
    text = http.get("FMI", fmi.WFS, {"service": "WFS", "version": "2.0.0", "request": "describeStoredQueries",
                                     "storedquery_id": query_id})
    return text[:3000]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lat", type=float, default=60.81)
    ap.add_argument("--lon", type=float, default=23.49)
    a = ap.parse_args()
    logging.basicConfig(level=logging.DEBUG if os.getenv("FIELD_DEBUG") == "1" else logging.INFO)
    end = date.today() - timedelta(days=1)
    results = {
        "FMI daily observations": check("FMI daily observations", lambda: (
            lambda o: {"station": o["station"], "last days": o["days"][-3:]})(
            fmi.daily_observations(a.lat, a.lon, end - timedelta(days=6), end))),
        "FMI point forecast": check("FMI point forecast", lambda: fmi.point_forecast(a.lat, a.lon)[:3]),
        "MML geocoding": check("MML geocoding", lambda: mml.search("Jokioinen")[:3]),
        "GTK soil": check("GTK soil", lambda: gtk.soil_at(a.lat, a.lon)),
        "Ruokavirasto parcel": check("Ruokavirasto parcel", lambda: national(
            ruokavirasto.RuokavirastoConnector().parcel_at(a.lat, a.lon))),
        "Traficom UAS zones": check("Traficom UAS zones", lambda: national(
            traficom.TraficomConnector().check_point(a.lat, a.lon))),
        "Syke hydrology": check("Syke hydrology", lambda: national(
            syke.SykeConnector().nearest_stations(a.lat, a.lon, limit=3, series="Virtaama"))),
        "Luke regional yields": check("Luke regional yields", lambda: national(
            luke.LukeConnector().crop_yields("SSS", ["barley"]))),
        "Statistics Finland input prices": check("Statistics Finland input prices", lambda: national(
            statfi.StatFinConnector().input_price_index(["fertilisers"], 2))),
        "FMI soil station": check("FMI soil station", lambda: (
            lambda o: {"station": o["station"], "last hour": o["hours"][-1:]})(fmi_more.soil_observations(a.lat, a.lon))),
        "FMI radiation": check("FMI radiation", lambda: fmi_more.radiation(a.lat, a.lon, end, end)["days"]),
        "FMI lightning": check("FMI lightning", lambda: {k: v for k, v in fmi_more.lightning(a.lat, a.lon).items()
                                                         if k != "strikes"}),
        "FMI 1991-2020 normals": check("FMI 1991-2020 normals", lambda: fmi_more.monthly_normals(a.lat, a.lon)["months"][:2]),
        "Field context (Syke/GTK)": check("Field context (Syke/GTK)", lambda: context_fi.field_context(a.lat, a.lon)),
        "Digitraffic road weather": check("Digitraffic road weather", lambda: {
            k: v for k, v in digitraffic.latest_near(a.lat, a.lon).items() if k != "sensors"}),
        "MML elevation": check("MML elevation", lambda: mml_more.elevation(a.lat, a.lon)),
        "MML property parcel": check("MML property parcel", lambda: mml_more.property_at(a.lat, a.lon)),
    }
    if not results["FMI point forecast"]:
        print("\nForecast query description, to check parameter names:")
        check("describe forecast", lambda: describe(fmi.FORECAST_QUERY))
    if not results["GTK soil"]:
        print("\nGTK feature types (set GTK_SOIL_LAYER to the soil one):")
        check("GTK capabilities", lambda: [line.strip() for line in http.get("GTK", gtk.WFS, {
            "service": "WFS", "request": "GetCapabilities"}).splitlines() if "<wfs:Name>" in line or "Name>" in line][:40])
    print("\nSummary:", {k: "ok" if v else "FAILED" for k, v in results.items()})


if __name__ == "__main__":
    main()
