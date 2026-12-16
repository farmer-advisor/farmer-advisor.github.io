"""compare_irrigation_scenarios. Spec: spec/agent/tools/14-compare-irrigation-scenarios.md"""
from typing import Annotated, Literal, Optional, Union

from pydantic import Field

from fieldwater.advisor import compare
from fieldwater.domain import Depth, Options

from ..contract import ToolInput, ToolResult
from .field_input import FieldInput, FieldTool, show_depth


class Scenario(ToolInput):
    label: Optional[str] = Field(default=None, max_length=60)


class Delay(Scenario):
    kind: Literal["delay"]
    days: int = Field(ge=1, le=6)


class Scale(Scenario):
    kind: Literal["scale_irrigation"]
    factor: float = Field(ge=0, le=2, description="0.8 means 20% less.")


class RainEvent(Scenario):
    kind: Literal["rain_event"]
    dayOffset: int = Field(ge=0, le=6, description="0 is today.")
    depth: Depth


class NoForecastRain(Scenario):
    kind: Literal["no_forecast_rain"]


class ChangeSystem(Scenario):
    kind: Literal["change_system"]
    system: Literal["drip", "overhead_sprinkler", "center_pivot"]
    efficiencyPct: Optional[float] = Field(default=None, ge=30, le=100)


AnyScenario = Annotated[Union[Delay, Scale, RainEvent, NoForecastRain, ChangeSystem], Field(discriminator="kind")]


def default_label(s) -> str:
    if s.kind == "delay":
        return f"Wait {s.days} day{'s' if s.days > 1 else ''}"
    if s.kind == "scale_irrigation":
        change = round(100 * (s.factor - 1))
        return "Same amount" if change == 0 else f"Apply {abs(change)}% {'more' if change > 0 else 'less'}"
    if s.kind == "rain_event":
        return f"{s.depth.value:g} {s.depth.unit} of rain on day {s.dayOffset + 1}"
    return "No rain falls" if s.kind == "no_forecast_rain" else f"Switch to {s.system.replace('_', ' ')}"


class CompareIrrigationScenarios(FieldTool):
    name = "compare_irrigation_scenarios"
    title = "What-if comparison"
    description = ("Compares up to six changes with the recommended plan on the same simulated weather: wait, apply more or less, "
                   "a rain event, no forecast rain, or another system. The plan is always included. Reports water and stress, never yield.")

    class Input(FieldInput):
        scenarios: list[AnyScenario] = Field(min_length=1, max_length=6)

    def run(self, args, services):
        options = Options()
        prepared, early = self.prepare(args, services, options)
        if early:
            return early
        asked = [{**s.model_dump(exclude_none=True), "label": s.label or default_label(s)} for s in args.scenarios]
        rows = compare(prepared, asked, options)
        base = rows[0]
        parts = [f"{r['label']}: {show_depth(r['waterAppliedMm'], args)} of water, {r['stressDaysMean']:.1f} stress days" for r in rows]
        data = {"baseline": base, "scenarios": rows[1:], "horizonDays": len(prepared.dates), "members": options.members}
        receipt = services.issue_receipt(args.model_dump(mode="json"), data)
        return ToolResult(status="ok", summary="; ".join(parts) + ". Stress days are averages over simulated futures.", data=data, receiptId=receipt,
                          warnings=self.today_warnings(args, services) + [
                              {"code": "not_calibrated", "message": "Simulated futures, not calibrated probabilities."}])
