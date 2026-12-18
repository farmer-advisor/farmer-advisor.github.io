"""get_field_environment. Spec: spec/agent/tools/03-get-field-environment.md"""
import logging
from concurrent.futures import ThreadPoolExecutor

from pydantic import Field

from ..contract import Tool, ToolInput, ToolResult, error, refused

log = logging.getLogger("agent.tools.overview")


def key_values(section: str, d: dict) -> dict:
    """Headline numbers per section. Units are in the names."""
    if section == "soil":
        if not d["soilClass"]:
            return {"soilClass": None}
        return {"soilClass": d["soilClass"]["label"], "rootZoneDepthCm": d["rootZone"]["depthCm"],
                "rootZoneWaterMm": d["rootZone"]["availableWaterMm"]["rep"]}
    if section == "weather":
        t = d["totals"]
        return {"periodDays": t["daysInPeriod"], "rainMm": t["rainMm"], "referenceEtMm": t["etoFao56Mm"],
                "station": d["primaryStation"]["name"], "effectiveTemperatureSumDegC": d["season"]["effectiveTemperatureSumDegC"]}
    if section == "forecast":
        return {"days": len(d["days"]), "expectedRainMm": round(sum(x["qpfMm"] for x in d["days"]), 1),
                "frostNights": len(d["frost"])}
    if section == "groundwater":
        w = d["wells"][0] if d["wells"] else None
        return {"nearestWell": w and w["site"]["name"], "depthToWaterM": w and w["latest"]["depthToWaterM"]}
    if section == "context":
        return {"inGroundwaterArea": d["groundwaterArea"]["inside"], "inNatura2000": d["natura2000"]["inside"],
                "inFloodRiskArea": d["floodRisk"]["inside"], "droughtLevel": d["drought"]["level"]}
    return {"rainThisYearMm": d["yearToDate"]["thisYearMm"], "percentOfNormal": d["yearToDate"]["pctOfNormal"]}


class GetFieldEnvironment(Tool):
    name = "get_field_environment"
    title = "Field overview"
    description = ("One overview of a point in Finland: soil class, recent weather and temperature sum, forecast with frost "
                   "nights, nearest groundwater tube, protected and groundwater areas, drought and climate. "
                   "Use it for broad questions about a place. Each statement names its kind and basis.")

    class Input(ToolInput):
        lat: float = Field(ge=-90, le=90, description="Latitude in decimal degrees.")
        lon: float = Field(ge=-180, le=180, description="Longitude in decimal degrees, east positive (Finland is 19 to 32).")

    def run(self, args, services):
        if not services.covered(args.lat, args.lon):
            return refused("This location is outside the covered region.")
        values, statements, sources, warnings = {}, [], [], {}
        sections = services.explorer_sections(args.lat, args.lon)
        # Sections load in parallel: each one waits on a different provider.
        with ThreadPoolExecutor(max_workers=len(sections) or 1) as pool:
            futures = {name: pool.submit(load) for name, load in sections.items()}
        for name, fut in futures.items():
            try:
                s = fut.result()
                if not s["data"]:
                    raise LookupError(s["status"])
                values[name] = key_values(name, s["data"])
                statements += [{"section": name, "text": x["text"], "kind": x["kind"], "basis": x["basis"]} for x in s["data"]["statements"]]
                sources += [{"section": name, "source": p.get("source"), "dataset": p["dataset"],
                             "retrievedAt": p.get("retrievedAt")} for p in s["provenance"]]
                q = s.get("quality")
                if isinstance(q, dict) and "flags" in q:
                    values[name]["dataQuality"] = {"provider": q["provider"], "confidence": q["confidence"],
                                                   "flags": q["flags"]}
                warnings.update({w["code"]: w["message"] for w in s["warnings"]})
            except Exception as exc:
                log.warning("section=%s failed: %s", name, type(exc).__name__)
                values.pop(name, None)
                warnings[f"{name}_unavailable"] = f"The {name} data could not be loaded."
        if not values:
            return error("provider_data", "No data could be loaded for this point.")
        lost = [c for c in warnings if c.endswith("_unavailable")]
        return ToolResult(status="partial" if lost else "ok",
                          summary=f"Loaded {', '.join(values)} for this point." + (f" {len(lost)} part(s) could not be loaded." if lost else ""),
                          data={"location": {"lat": args.lat, "lon": args.lon}, "values": values, "statements": statements, "sources": sources},
                          warnings=[{"code": c, "message": m} for c, m in warnings.items()])
