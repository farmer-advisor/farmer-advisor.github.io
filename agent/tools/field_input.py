"""Checks shared by every tool that takes a field setup."""
from pydantic import Field, TypeAdapter, ValidationError

from fieldwater.domain import SUPPORTED_SYSTEMS, FieldConfig, FieldEvent, Location

from ..contract import QUESTIONS, Tool, ToolInput, needs_input, refused

CROPS = set(FieldConfig.model_json_schema()["properties"]["crop"]["enum"])
MM_PER_INCH = 25.4


class FieldInput(ToolInput):
    field: FieldConfig = Field(description="The field setup as the grower described it. Never guess a value.")
    records: list[FieldEvent] = Field(default=[], max_length=120, description=(
        "Events the grower confirmed: irrigation, own rain gauge, soil moisture, or a day the soil was thoroughly wet. "
        "Never include recommended or planned irrigation."))


class FieldTool(Tool):
    def precheck(self, raw, services):
        """Refuse out-of-scope fields before asking for details that would not help."""
        f = raw.get("field")
        if not isinstance(f, dict):
            return None
        crop, irrigation, soil = f.get("crop"), f.get("irrigation"), f.get("soil")
        system = irrigation.get("system") if isinstance(irrigation, dict) else None
        if isinstance(crop, str) and crop not in CROPS:
            return refused(f"Irrigation advice for {crop.replace('_', ' ')} is not supported. Supported crops: "
                           f"{', '.join(sorted(c.replace('_', ' ') for c in CROPS))}.")
        if isinstance(system, str) and system not in SUPPORTED_SYSTEMS:
            return refused(f"Irrigation system {system.replace('_', ' ')} is not supported. Supported systems: "
                           f"{', '.join(sorted(s.replace('_', ' ') for s in SUPPORTED_SYSTEMS))}.")
        if isinstance(soil, dict) and soil.get("shallowWaterTable") is True:
            return refused("Fields with a shallow water table in season are not supported.")
        try:
            loc = TypeAdapter(Location).validate_python(f.get("location"))
        except ValidationError:
            return None
        return None if services.covered(loc.lat, loc.lon) else refused("This location is outside the covered region.")

    def also_missing(self, raw, services):
        records = raw.get("records") or []
        known = isinstance(records, list) and any(isinstance(r, dict) and r.get("kind") in ("wetted", "soil_moisture") for r in records)
        return [] if known else [{"field": "records", "message": QUESTIONS["records"]}]

    def prepare(self, args, services, options):
        """Returns (prepared, None) or (None, result to send back)."""
        today = services.today()
        if any(r.date > today for r in args.records):
            return None, needs_input([{"field": "records", "message":
                                       "A record has a future date. Only events that already happened can be used. Which date is right?"}])
        return services.prepare_field(args.field, args.records, options), None

    @staticmethod
    def today_warnings(args, services) -> list[dict]:
        """The engine starts today from this morning, so these records count from tomorrow."""
        late = {r.kind for r in args.records if r.date == services.today() and r.kind != "irrigation"}
        return [{"code": "record_today_not_used", "message": f"Today's {k.replace('_', ' ')} record is used from tomorrow."} for k in sorted(late)]


def show_depth(mm: float, args) -> str:
    """Depth in the unit the grower used."""
    rate = args.field.irrigation.applicationRate
    unit = rate.unit[:2] if rate else next((r.depth.unit for r in args.records if getattr(r, "depth", None)), "mm")
    return f"{mm / MM_PER_INCH:.2f} in" if unit == "in" else f"{mm:.1f} mm"


def show_hours(hours: float) -> str:
    minutes = round(hours * 60)
    return f"{minutes // 60} h {minutes % 60} min"
