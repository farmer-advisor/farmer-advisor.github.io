# Tool contract

**Evidence:** Reference site for the six keys and the rules for `needs_input` and `refused`. Our design for the other status values and inner types.

Every tool returns these keys, even when empty:

| Key | Type | Purpose |
|---|---|---|
| `status` | Text | Tells the agent what to do next |
| `summary` | Text | One or two sentences, safe to show |
| `data` | Object or null | Values with units in their names |
| `receiptId` | Text or null | Link to the sealed record |
| `missingInputs` | List | `field` and `message` for each gap |
| `warnings` | List | `code` and `message` |

## Status and next action

| Status | Meaning | The agent must |
|---|---|---|
| `ok` | Complete | Answer from the result |
| `partial` | Some sources failed | Answer and say what is missing |
| `needs_input` | Cannot start | Ask only for the listed inputs |
| `refused` | Out of scope | Explain why, with no substitute estimate |
| `error` | Technical failure | Retry once, then say it failed |

## Rules

1. Validate input before any work. An invalid input returns `needs_input` with a readable message.
2. Put the unit in the name, such as `depthMm`.
3. Give each statement its kind (observed, mapped, estimated, derived, forecast, modeled or interpretation) and its basis.
4. Keep depths in the unit the grower used until the engine converts them.
5. Never put a secret or a full contact in `summary`, `data` or `warnings`.
6. Mark each tool as read-only or not.

## Example

```json
{
  "status": "needs_input",
  "summary": "The soil-water state is unknown, so advice cannot start yet.",
  "data": null,
  "receiptId": null,
  "missingInputs": [{"field": "records", "message": "When was the soil last thoroughly wet, or do you have a soil-moisture reading?"}],
  "warnings": []
}
```

## Python shape

```python
import logging
from typing import Any, Literal

from pydantic import BaseModel

log = logging.getLogger("agent.tools")


class ToolResult(BaseModel):
    status: Literal["ok", "partial", "needs_input", "refused", "error"]
    summary: str
    data: dict[str, Any] | None = None
    receiptId: str | None = None
    missingInputs: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []


def run_tool(tool, arguments: dict) -> ToolResult:
    """One entry point, so every failure has the same shape."""
    log.debug("start %s keys=%s", tool.name, sorted(arguments))  # keys only, never contacts or tokens
    try:
        result = tool.run(**tool.Input.model_validate(arguments).model_dump())
    except Exception as exc:
        log.exception("failed %s", tool.name)
        return tool.describe_failure(exc)  # maps known errors to needs_input or refused
    log.debug("done %s status=%s", tool.name, result.status)
    return result
```

`NeedsInput` and `Refused` already exist in `engine/fieldwater/domain.py`. Map them in `describe_failure`.

## What is built

`agent/contract.py` and `agent/registry.py` implement this module. Three choices go beyond the sketch:

- Out-of-scope fields are refused before any question is asked.
- All missing details are reported in one result.
- Malformed calls return `error` with the code `invalid_call`, so the AI corrects itself and the user is not bothered.
