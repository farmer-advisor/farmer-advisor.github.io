"""check_frost_and_season. Spec: spec/agent/tools/18-check-frost-and-season.md

Finland's two everyday field questions besides water: how far the season has come (effective
temperature sum) and whether a night frost is coming.
"""
from typing import Literal, Optional

from pydantic import Field

from ..contract import Tool, ToolInput, ToolResult, refused

LEVEL_ORDER = {"damaging": 0, "likely": 1, "possible": 2}


class CheckFrostAndSeason(Tool):
    name = "check_frost_and_season"
    title = "Frost and season check"
    description = ("For a point in Finland: the effective temperature sum since 1 January (degree days above 5 C), "
                   "when the thermal growing season began, and forecast nights with frost risk for the next 7 days. "
                   "Give the crop to use its damage temperature. Never turns sprinklers on; frost protection is the grower's call.")

    class Input(ToolInput):
        lat: float = Field(ge=-90, le=90, description="Latitude in decimal degrees.")
        lon: float = Field(ge=-180, le=180, description="Longitude in decimal degrees, east positive.")
        crop: Optional[Literal["potato", "strawberry", "carrot", "onion", "cabbage", "spring_barley", "spring_wheat",
                               "oats"]] = Field(default=None, description="Crop, if known.")

    def run(self, args, services):
        if not services.covered(args.lat, args.lon):
            return refused("This location is outside Finland, the covered region.")
        s = services.season_status(args.lat, args.lon, args.crop)
        frost = sorted(s["frostNights"], key=lambda r: (LEVEL_ORDER[r["level"]], r["date"]))
        text = f"Effective temperature sum this year: {s['effectiveTemperatureSumDegC']} degree days above 5 C."
        if frost:
            worst = frost[0]
            text += (f" Frost risk on {len(frost)} night(s) in the next 7 days; the most serious is {worst['level']} "
                     f"on {worst['date']} with a forecast low of {worst['tMinC']} C.")
        else:
            text += " No frost risk in the next 7 days."
        warnings = [{"code": "frost_thresholds_assumed", "message":
                     "Frost levels use general thresholds; field hollows can be several degrees colder."}]
        if s["sample"]:
            warnings.append({"code": "sample", "message": "Synthetic sample data, not measurements."})
        return ToolResult(status="ok", summary=text, data={**{k: v for k, v in s.items() if k != "sample"},
                                                         "frostNights": frost}, warnings=warnings)
