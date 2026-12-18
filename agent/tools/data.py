"""get_field_data and check_data_sources: the unified data layer as agent tools.

get_field_data asks for any variable the hub knows (weather, forecast, soil, hydrology, parcel, drone zones,
vegetation index, statistics...) and returns the data with its quality: which source answered, how confident
the answer is, which values were filled from another source, and which sources were tried and why they failed.
"""
import logging
from datetime import date, timedelta
from typing import Any, Literal, Optional

from pydantic import Field

from data_sources.hub import VARIABLES

from ..contract import Tool, ToolInput, ToolResult, error, refused

log = logging.getLogger("agent.tools.data")
MAX_ROWS = 60  # keep tool output small for the model; the API has the full series

VariableId = Literal["weather.daily", "weather.forecast", "soil.class", "climate.monthly", "groundwater.level",
                     "context.areas", "drought.index", "hydrology.discharge", "hydrology.water_level", "land.parcel",
                     "airspace.uas_zones", "vegetation.index", "stats.crop_yield", "stats.input_prices"]


def _trim(data: Any) -> Any:
    if isinstance(data, list) and len(data) > MAX_ROWS:
        return data[-MAX_ROWS:]
    return data


class GetFieldData(Tool):
    name = "get_field_data"
    title = "Field data"
    description = ("Read one kind of data for a point in Finland from the best available source, national first and "
                   "European as fallback: daily weather, forecast, soil class, monthly climate, groundwater, protected "
                   "areas, drought, river discharge or water level, the declared field parcel, drone zones, "
                   "vegetation index, or regional statistics. The answer names its source, kind (observed, modelled, "
                   "forecast, sample), confidence and any gap filling. Say so when the data is sample or modelled.")

    class Input(ToolInput):
        variable: VariableId = Field(description="What to read.")
        lat: Optional[float] = Field(default=None, ge=-90, le=90, description="Latitude (not needed for statistics).")
        lon: Optional[float] = Field(default=None, ge=-180, le=180, description="Longitude, east positive.")
        start: Optional[date] = Field(default=None, description="First day, for series. Default 30 days ago.")
        end: Optional[date] = Field(default=None, description="Last day, for series. Default yesterday (forecast: +6 days).")
        region: Optional[str] = Field(default=None, max_length=40, description="Region for statistics, e.g. MK17.")
        year: Optional[int] = Field(default=None, ge=2020, le=2100, description="Year for the field parcel.")

    def run(self, args, services):
        var = VARIABLES[args.variable]
        if var.point:
            if args.lat is None or args.lon is None:
                return refused(f"{var.label} needs a location (lat and lon).")
            if not services.covered(args.lat, args.lon):
                return refused("This location is outside Finland, the covered region.")
        start, end = args.start, args.end
        today = services.today()
        if var.shape == "daily_series":
            if args.variable == "weather.forecast":
                start, end = start or today, end or today + timedelta(days=6)
            else:
                end = end or today - timedelta(days=1)
                start = start or end - timedelta(days=29)
            if start > end or (end - start).days > 366:
                return refused("Choose a period of 1 to 367 days.")
        params = {k: v for k, v in (("region", args.region), ("year", args.year)) if v is not None}
        if args.variable in ("climate.monthly", "groundwater.level", "drought.index", "context.areas"):
            params["today"] = today
        ans = services.data(args.variable, args.lat, args.lon, start, end, **params)
        q = ans["quality"]
        if ans["status"] == "unavailable":
            tried = ", ".join(f"{a['provider']} ({a['reason']})" for a in ans["attempts"]) or "none"
            return error("provider_data", f"No source could provide {var.label.lower()}. Tried: {tried}.")
        summary = f"{var.label} from {q['provider']} ({q['kind']}, confidence {q['confidence']:.2f})."
        if q["flags"]:
            summary += f" Flags: {', '.join(q['flags'])}."
        if len(q["contributors"]) > 1:
            summary += f" Gaps filled from {', '.join(q['contributors'][1:])}."
        return ToolResult(status="partial" if ans["status"] == "partial" else "ok", summary=summary,
                          data={"variable": args.variable, "data": _trim(ans["data"]), "quality": q,
                                "sources": [{"source": p.get("source"), "dataset": p.get("dataset"),
                                             "license": p.get("license")} for p in ans["provenance"]],
                                "tried": [{k: a[k] for k in ("provider", "outcome", "reason")} for a in ans["attempts"]]},
                          warnings=[w for w in ans["warnings"] if "code" in w and "message" in w])


class CheckDataSources(Tool):
    name = "check_data_sources"
    title = "Data source status"
    description = ("Which data sources this advisor can use right now, in the order they are asked for each kind of "
                   "data, and whether each is working, down, rate limited or missing credentials. Use it when data "
                   "looks wrong or missing, or when asked where the data comes from.")

    class Input(ToolInput):
        variable: Optional[VariableId] = Field(default=None, description="Only this kind of data.")

    def run(self, args, services):
        info = services.data_sources()
        health = info["health"]["providers"]
        rows = []
        for v in info["variables"]:
            if args.variable and v["variable"] != args.variable:
                continue
            rows.append({"variable": v["variable"], "chain": [
                {"provider": s["provider"], "tier": s["tier"], "kind": s["kind"], "ready": s["ready"],
                 "why": s["notReadyBecause"], "state": health.get(s["provider"], {}).get("state")} for s in v["sources"]]})
        down = sorted({p for p, h in health.items() if h["state"] in ("down", "degraded")})
        summary = f"{len(rows)} kind(s) of data, mode {info['health']['mode']}."
        if down:
            summary += f" Having trouble: {', '.join(down)}."
        return ToolResult(status="ok", summary=summary, data={"chains": rows, "mode": info["health"]["mode"]})
