"""explain_scientific_result. Spec: spec/agent/tools/15-explain-scientific-result.md"""
from pydantic import Field

from ..contract import Tool, ToolInput, ToolResult, needs_input, refused


class ExplainScientificResult(Tool):
    name = "explain_scientific_result"
    title = "Explain a receipt"
    description = ("Shows how an earlier result was made: inputs, methods, sources, assumptions and whether the record is unchanged. "
                   "Use it when the user asks why, or where a number came from.")

    class Input(ToolInput):
        receiptId: str = Field(pattern=r"^rcpt_[0-9a-z]+$", description="The receiptId returned with a result.")

    def run(self, args, services):
        receipt = services.get_receipt(args.receiptId)
        if receipt is None:
            return needs_input([{"field": "receiptId", "message": "That receipt was not found. Which result do you want explained?"}])
        if not services.receipt_intact(receipt):
            return refused("This record does not match its seal, so it may have been changed. Do not rely on it.")
        b = receipt["body"]
        return ToolResult(
            status="ok", receiptId=b["id"],
            summary=f"Made with {', '.join(b['methods'])}. The stored record matches its seal.",
            data={"createdAt": b["createdAt"], "engineVersion": b["engine"], "methods": b["methods"], "inputs": b["inputs"],
                  "sources": b["sources"], "assumptions": b["result"].get("assumptions", []), "result": b["result"],
                  "sha256": receipt["sha256"], "intact": True})
