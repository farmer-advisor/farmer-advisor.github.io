"""Single entry point for every tool call: permission, validation, logging, one result format.

Debugging: set FIELD_DEBUG=1 to log tracebacks and show the cause in error results.
"""
from __future__ import annotations

import json
import logging
import os
import time

from pydantic import ValidationError

from fieldwater.domain import NeedsInput, Refused

from .contract import Services, Tool, ToolResult, error, from_domain, from_validation, needs_input

log = logging.getLogger("agent.registry")


class Registry:
    def __init__(self, services: Services, tools: list[Tool]):
        self.services = services
        self.tools = {t.name: t for t in tools}
        if len(self.tools) != len(tools):
            raise ValueError("Two tools share a name")

    def describe(self) -> list[dict]:
        """Tool list in the shape that MCP and most AI providers accept, apart from small key changes."""
        return [{"name": t.name, "title": t.title, "description": t.description, "inputSchema": t.Input.model_json_schema(),
                 "annotations": {"readOnlyHint": t.level == "read"}} for t in self.tools.values()]

    def run(self, name: str, arguments: dict, *, confirmed: bool = False) -> ToolResult:
        """`confirmed` must come from the chat service after the user says yes, never from the AI."""
        started = time.perf_counter()
        result = self._run(name, arguments, confirmed)
        # Keys only: values can hold contacts, tokens or a field location.
        keys = sorted(map(str, arguments)) if isinstance(arguments, dict) else type(arguments).__name__
        log.info("tool=%s keys=%s status=%s receipt=%s ms=%.0f", name, keys, result.status, result.receiptId,
                 1000 * (time.perf_counter() - started))
        return result

    def _run(self, name: str, arguments: dict, confirmed: bool) -> ToolResult:
        tool = self.tools.get(name)
        if tool is None:
            return error("unknown_tool", f"There is no tool named {name}.")
        if not isinstance(arguments, dict):
            return error("invalid_call", "The tool call was not valid. Input must be an object.")
        try:
            early = tool.precheck(arguments, self.services)
            if early is not None:
                return early
            try:
                args = tool.Input.model_validate(arguments)
            except ValidationError as exc:
                return from_validation(exc, tool.also_missing(arguments, self.services))
            if tool.level != "read" and not confirmed:
                return needs_input([{"field": "confirmation", "message": "Please confirm the details before I continue."}])
            result = tool.run(args, self.services)
            json.dumps(result.model_dump(), allow_nan=False)  # fails here, not in the chat page
            return result
        except (NeedsInput, Refused) as exc:
            return from_domain(exc)
        except Exception as exc:
            debug = os.getenv("FIELD_DEBUG") == "1"
            log.error("tool=%s failed: %s", name, type(exc).__name__, exc_info=debug)
            return error("internal", f"The tool failed. {exc!r}" if debug else "The tool failed. Try again.")
