"""generate_irrigation_advice. Spec: spec/agent/tools/10-generate-irrigation-advice.md"""
from fieldwater.advisor import recommend
from fieldwater.domain import Options

from ..contract import ToolResult
from .field_input import FieldInput, FieldTool, show_depth, show_hours


class GenerateIrrigationAdvice(FieldTool):
    name = "generate_irrigation_advice"
    title = "Today's irrigation decision"
    description = ("Says whether to irrigate today, how much and for how long, with a 7-day plan, uncertainty and a receipt. "
                   "Supports potato, strawberry, carrot, onion, cabbage, spring barley, spring wheat and oats in Finland, "
                   "under drip, sprinkler line, travelling gun or centre pivot, from 15 April to 15 October. "
                   "Returns needs_input if the soil-water state is unknown, and refused outside its scope.")
    Input = FieldInput

    def run(self, args, services):
        options = Options()
        prepared, early = self.prepare(args, services, options)
        if early:
            return early
        result = recommend(prepared, options)
        d, zone = result["decision"], result["rootZone"]
        text = {"irrigate": f"Irrigate {show_depth(d['grossMm'], args)} today", "skip": "Skip irrigation today",
                "monitor": "No irrigation is planned today, but the soil is close to the stress threshold"}[d["action"]]
        if d["action"] == "irrigate" and d["durationHours"] is not None:
            text += f", about {show_hours(d['durationHours'])} of run time"
        text += f". The root zone holds {zone['percentAvailable']:.0f}% of its available water. This advice is for today only."
        warnings = self.today_warnings(args, services)
        if d["durationHours"] is None:
            warnings.append({"code": "no_run_time", "message": "No application rate was given, so run time is not calculated."})
        warnings.append({"code": "not_calibrated", "message": result["uncertainty"]["label"]})
        receipt = services.issue_receipt(args.model_dump(mode="json"), result)
        return ToolResult(status="ok", summary=text, receiptId=receipt, warnings=warnings,
                          data={k: v for k, v in result.items() if k != "status"})
