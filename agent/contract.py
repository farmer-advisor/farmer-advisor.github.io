"""The one result format every tool returns, and how failures map to it."""
from __future__ import annotations

from datetime import date
from typing import Any, Callable, Literal, Protocol

from pydantic import BaseModel, ConfigDict, ValidationError

from fieldwater.domain import FieldConfig, NeedsInput, Options, Refused

Status = Literal["ok", "partial", "needs_input", "refused", "error"]


class MissingInput(BaseModel):
    field: str
    message: str


class Warning_(BaseModel):
    code: str
    message: str


class ToolResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Status
    summary: str
    data: dict[str, Any] | None = None
    receiptId: str | None = None
    missingInputs: list[MissingInput] = []
    warnings: list[Warning_] = []


class ToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Services(Protocol):
    """What tools may ask for. Tools never import a provider, a database or the web framework."""
    today: Callable[[], date]

    def covered(self, lat: float, lon: float) -> bool: ...
    def find_places(self, query: str) -> list[dict]: ...
    def explorer_sections(self, lat: float, lon: float) -> dict[str, Callable[[], dict]]: ...
    def prepare_field(self, config: FieldConfig, events: list, options: Options) -> Any: ...
    def season_status(self, lat: float, lon: float, crop: str | None) -> dict: ...
    def data(self, variable: str, lat: float | None = None, lon: float | None = None, start: date | None = None,
             end: date | None = None, **params: Any) -> dict: ...
    def data_sources(self, probe: bool = False) -> dict: ...
    def issue_receipt(self, inputs: dict, result: dict) -> str: ...
    def get_receipt(self, receipt_id: str) -> dict | None: ...
    def receipt_intact(self, receipt: dict) -> bool: ...


class Tool:
    """Subclass this once per tool."""
    name: str
    title: str
    description: str
    level: Literal["read", "save", "contact"] = "read"
    Input: type[ToolInput]

    def precheck(self, raw: dict, services: Services) -> ToolResult | None:
        """Runs before validation, for refusals that no extra detail can fix."""
        return None

    def also_missing(self, raw: dict, services: Services) -> list[dict]:
        """Gaps the schema cannot express, so the user is asked about everything once."""
        return []

    def run(self, args: Any, services: Services) -> ToolResult:
        raise NotImplementedError


# Questions from spec/agent/05-decision-policy.md.
QUESTIONS = {
    "field": "Tell me about the field: its location, crop, planting date and irrigation system.",
    "field.location": "Where is the field? A municipality, village, address or coordinates will do.",
    "field.crop": ("Which crop is it: potato, strawberry, carrot, onion, cabbage, spring barley, spring wheat or oats?"),
    "field.plantingDate": "When did you plant or sow?",
    "field.irrigation": "Do you use drip, a sprinkler line, a travelling gun or a centre pivot?",
    "field.irrigation.system": "Do you use drip, a sprinkler line, a travelling gun or a centre pivot?",
    "field.soil.soilClass": ("Which soil texture class does the field's soil test report (viljavuustutkimus) give, "
                             "for example fine fine sand (HHt), silt (Hs) or clay (AS)?"),
    "records": "When was the soil last thoroughly wet, or do you have a soil-moisture reading?",
    "query": "Which place do you mean? Give a municipality, village or address.",
    "receiptId": "Which result do you want explained?",
    "scenarios": "What change do you want to compare, such as waiting two days or applying less?",
}
# Engine names -> tool input names.
ENGINE_FIELDS = {"events": "records", "plantingDate": "field.plantingDate", "soil.soilClass": "field.soil.soilClass",
                 "applicationRate": "field.irrigation.applicationRate", "soil": "field.soil"}


def needs_input(missing: list[dict]) -> ToolResult:
    unique = list({m["field"]: m for m in missing}.values())
    return ToolResult(status="needs_input", summary="More information is needed: " + " ".join(m["message"] for m in unique),
                      missingInputs=unique)


def refused(reason: str) -> ToolResult:
    return ToolResult(status="refused", summary=reason)


def error(code: str, message: str) -> ToolResult:
    return ToolResult(status="error", summary=message, warnings=[{"code": code, "message": message}])


def from_validation(exc: ValidationError, extra: list[dict]) -> ToolResult:
    """Missing or out-of-range values go to the user. Badly formed calls go back to the AI."""
    missing, malformed = [], []
    for e in exc.errors(include_url=False, include_input=False):
        path = ".".join(str(p) for p in e["loc"])
        if e["type"] in ("extra_forbidden", "union_tag_invalid", "union_tag_not_found"):
            malformed.append(f"{path or 'input'}: {e['msg']}")
        elif e["type"] == "missing":
            missing.append({"field": path, "message": QUESTIONS.get(path, f"Please give a value for {path}.")})
        else:
            missing.append({"field": path, "message": f"Check {path}: {e['msg']}."})
    if malformed:
        return error("invalid_call", "The tool call was not valid. " + "; ".join(malformed))
    return needs_input(missing + [m for m in extra if m["field"] not in {x["field"] for x in missing}])


def from_domain(exc: NeedsInput | Refused) -> ToolResult:
    if isinstance(exc, Refused):
        return refused(str(exc))
    if any(m["field"] in ("weather", "forecast") for m in exc.missing):  # the user cannot supply these
        return error("provider_data", "Weather data needed for this result is not available. " + str(exc))
    return needs_input([{"field": ENGINE_FIELDS.get(m["field"], m["field"]), "message": m["message"]} for m in exc.missing])
