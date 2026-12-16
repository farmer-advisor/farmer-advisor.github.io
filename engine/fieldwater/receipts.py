"""Tamper-evident records. The hash detects changes; it does not prove who wrote the record."""
from __future__ import annotations

import hashlib
import json
import secrets
from datetime import datetime, timezone

ENGINE_VERSION = "0.1.0"


def canonical(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str, allow_nan=False).encode()


def seal(inputs: dict, result: dict, sources: list[dict], methods: list[str]) -> dict:
    body = json.loads(canonical({
        "id": "rcpt_" + secrets.token_hex(12), "createdAt": datetime.now(timezone.utc).isoformat(),
        "engine": ENGINE_VERSION, "inputs": inputs, "result": result, "sources": sources, "methods": methods}))
    return {"body": body, "sha256": hashlib.sha256(canonical(body)).hexdigest()}


def intact(receipt: dict) -> bool:
    return secrets.compare_digest(hashlib.sha256(canonical(receipt["body"])).hexdigest(), receipt["sha256"])
