"""get_crop_guidance and check_fertiliser_plan. Spec: spec/agent/tools/19-get-crop-guidance.md, 20-check-fertiliser-plan.md

Finnish agronomy reference answers (calendar, pests, rules, real cases) from engine/fieldwater/data/finland.
Both tools are read-only and need no services: the knowledge base ships with the engine.
"""
from datetime import date
from typing import Literal, Optional

from pydantic import Field

from fieldwater import agronomy_fi as kb

from ..contract import Tool, ToolInput, ToolResult, needs_input, refused

CROP_IDS = Literal["spring_barley", "oats", "spring_wheat", "winter_wheat", "winter_rye", "spring_turnip_rape",
                   "spring_rapeseed", "potato", "grass_silage"]
ZONES = Literal["I", "II", "III", "IV", "V", "VI"]


def _zone(args) -> tuple[Optional[str], list[dict]]:
    if args.zone:
        return args.zone, []
    if args.lat is None:
        return None, []
    zone = kb.zone_for_latitude(args.lat)
    return zone.id, [{"code": "zone_from_latitude", "message":
                      f"Zone {zone.id} was guessed from latitude; ask the farmer if the field is near a zone edge."}]


class GetCropGuidance(Tool):
    name = "get_crop_guidance"
    title = "Finnish crop guidance"
    description = ("Reference knowledge for a Finnish field crop: growing zone suitability, sowing and harvest windows, "
                   "pests and diseases to watch this month, rules active on the date, and real Finnish cases. "
                   "Every item names its sources. Give a zone (I-VI) or a latitude. Never invents products or doses.")

    class Input(ToolInput):
        crop: CROP_IDS = Field(description="Crop id.")
        zone: Optional[ZONES] = Field(default=None, description="Finnish growing zone I (south coast) to VI (north).")
        lat: Optional[float] = Field(default=None, ge=59.5, le=70.2, description="Latitude, used to guess the zone.")
        on: Optional[date] = Field(default=None, description="Date the question is about; default today.")

    def run(self, args, services):
        zone, warnings = _zone(args)
        if zone is None:
            return needs_input([{"field": "zone", "message": "Which growing zone (I-VI) is the field in, or where is it?"}])
        day = args.on or services.today()
        crop = kb.get_crop(args.crop)
        calendar = kb.crop_calendar(crop.id, zone, day.year)
        pests = kb.pests_for(crop.id, day.month)
        rules = kb.rules_active_on(day)
        cases = kb.cases_for(crop.id)
        used = crop.sources + [s for p in pests for s in p.sources] + [s for r in rules for s in r.sources] \
            + [s for c in cases for s in c.sources] + kb.load().zones[zone].sources
        text = f"{crop.names['en'].capitalize()} in zone {zone}: "
        text += (f"sow {calendar['sow'][0]} to {calendar['sow'][1]}, harvest {calendar['harvest'][0]} to "
                 f"{calendar['harvest'][1]}." if calendar["suited"] else
                 f"not a reliable crop in this zone (suited zones: {', '.join(crop.zones)}).")
        if pests:
            text += f" Watch now: {', '.join(p.names['en'] for p in pests)}."
        if rules:
            text += f" Rules active on {day.isoformat()}: {', '.join(r.title for r in rules)}."
        warnings.append({"code": "estimates", "message": "Calendars and temperature sums are estimates; items marked "
                         "'checked' were read from the cited source."})
        if not calendar["suited"]:
            warnings.append({"code": "zone_unsuited", "message": f"{crop.names['en']} is not normally grown in zone {zone}."})
        data = {
            "crop": crop.model_dump(include={"id", "names", "eppo", "kind", "zones", "ets_to_maturity_cd",
                                             "soluble_n_max_kg_ha", "frost_tolerance", "typical_yield_t_ha"}),
            "calendar": calendar,
            "pests": [p.model_dump(include={"id", "names", "type", "favoured_by", "action", "confidence"}) for p in pests],
            "activeRules": [r.model_dump(include={"id", "title", "rule", "reference", "confidence"}) for r in rules],
            "cases": [c.model_dump(include={"id", "title", "facts", "lesson"}) for c in cases],
            "sources": kb.cite(used),
        }
        return ToolResult(status="ok", summary=text, data=data, warnings=warnings)


class CheckFertiliserPlan(Tool):
    name = "check_fertiliser_plan"
    title = "Check a fertiliser plan"
    description = ("Checks one planned fertiliser or manure application in Finland against the Nitrates Decree "
                   "(1250/2014): winter ban, frozen or wet ground, water buffers, nitrogen caps and autumn limits. "
                   "Returns problems with the legal reference. A summary, not legal advice.")

    class Input(ToolInput):
        kind: Literal["manure", "organic_fertiliser", "mineral_fertiliser"]
        on: date = Field(description="Planned application date.")
        crop: CROP_IDS
        solubleNKgHa: float = Field(ge=0, le=500, description="Soluble nitrogen this year incl. this application, kg/ha.")
        soil: Literal["mineral_soil", "organic_soil"] = "mineral_soil"
        manureTotalNKgHa: float = Field(default=0, ge=0, le=1000, description="Total N from manure this year, kg/ha.")
        ground: list[Literal["snow_cover", "frozen_soil", "saturated_soil"]] = Field(default=[], description="Ground state on the day.")
        distanceToWaterM: Optional[float] = Field(default=None, ge=0, le=10000, description="Distance to nearest water body, m.")

    def precheck(self, raw, services):
        if isinstance(raw, dict) and raw.get("kind") == "plant_protection_product":
            return refused("This check covers fertilisers only. Spraying must follow the product label and Tukes authorisation.")
        return None

    def run(self, args, services):
        r = kb.check_fertiliser_plan(kind=args.kind, day=args.on, crop_id=args.crop, soluble_n_kg_ha=args.solubleNKgHa,
                                     soil=args.soil, manure_total_n_kg_ha=args.manureTotalNKgHa, ground=list(args.ground),
                                     distance_to_water_m=args.distanceToWaterM)
        if r["allowed"]:
            text = f"No breach found for {args.kind.replace('_', ' ')} on {args.on.isoformat()}."
        else:
            text = f"{len(r['problems'])} problem(s): " + " ".join(p["message"] for p in r["problems"])
        r["sources"] = kb.cite(["vna_1250_2014"])
        return ToolResult(status="ok", summary=text, data=r, warnings=[{"code": "not_legal_advice", "message":
                          "Summary of the decree; the Finnish and Swedish texts are binding."}])
