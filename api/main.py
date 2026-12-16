"""HTTP API. Explorer routes serve synthetic data; advisor routes run the real engine.

Run from the kit root:  PYTHONPATH=engine:api uvicorn main:app --reload --port 8000
Debug output:           set FIELD_DEBUG=1
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

import explorer
import sample_data as sample
from fieldwater import receipts
from fieldwater.advisor import compare, recommend
from fieldwater.domain import FieldConfig, FieldEvent, NeedsInput, Options, Refused
from services import LocalServices

DEBUG = os.getenv("FIELD_DEBUG") == "1"
logging.basicConfig(level=logging.DEBUG if DEBUG else logging.INFO)
log = logging.getLogger("api")
LAYERS = json.loads((Path(__file__).parent.parent / "spec/api/map-layers.json").read_text())

app = FastAPI(title="Field Advisor starter API", version="0.1.0")
app.include_router(explorer.router)
services = LocalServices()


@app.exception_handler(Exception)
async def unexpected(request: Request, exc: Exception):
    log.exception("Unhandled error on %s", request.url.path)
    return JSONResponse({"error": "internal", "message": repr(exc) if DEBUG else "Something went wrong."}, 500)


@app.exception_handler(HTTPException)
async def http_error(_: Request, exc: HTTPException):
    detail = exc.detail if isinstance(exc.detail, dict) else {"error": "request", "message": str(exc.detail)}
    return JSONResponse(detail, exc.status_code)


@app.get("/api/app-info")
def app_info():
    return {"env": "sample", "buildId": "starter", "supportedCrops": [
        {"id": "snap_bean", "label": "Snap bean"}, {"id": "bell_pepper", "label": "Bell pepper"}],
        "irrigationSystems": [{"id": "drip", "label": "Drip", "operational": True},
                              {"id": "overhead_sprinkler", "label": "Overhead sprinkler", "operational": True},
                              {"id": "center_pivot", "label": "Center pivot", "operational": True},
                              {"id": "seepage", "label": "Seepage (water table)", "operational": False}]}


@app.get("/api/geocode")
def geocode(q: str = Query(min_length=2, max_length=200)):
    hits = [p for p in sample.PLACES if q.lower() in p[0].lower()]
    return {"results": [{"label": n, "kind": "place", "lat": a, "lon": b, "source": "sample"} for n, a, b in hits]}


@app.get("/api/stations")
def stations():
    return {"stations": sample.STATIONS, "warnings": []}


@app.get("/api/layers")
def layers():
    return LAYERS


class AdviceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    config: FieldConfig
    events: list[FieldEvent] = Field(default=[], max_length=200)
    options: Options = Options()


class ScenarioRequest(AdviceRequest):
    scenarios: list[dict[str, Any]] = Field(min_length=1, max_length=6)


def _prepare(body: AdviceRequest):
    return services.prepare_field(body.config, body.events, body.options)


def _guard(header: Optional[str]):
    if header != "1":
        raise HTTPException(403, {"error": "header", "message": "Send the header x-app-request: 1."})


def _not_ready(exc: Exception) -> dict:
    if isinstance(exc, NeedsInput):
        return {"status": "needs_input", "missingInputs": exc.missing}
    return {"status": "refused", "message": str(exc)}


@app.post("/api/advisor/recommend")
def advise(body: AdviceRequest, x_app_request: Optional[str] = Header(None)):
    _guard(x_app_request)
    try:
        result = recommend(_prepare(body), body.options)
    except (NeedsInput, Refused) as exc:
        return _not_ready(exc)
    return {**result, "receiptId": services.issue_receipt(body.model_dump(mode="json"), result)}


@app.post("/api/advisor/scenarios")
def scenarios(body: ScenarioRequest, x_app_request: Optional[str] = Header(None)):
    _guard(x_app_request)
    try:
        return {"status": "ok", "results": compare(_prepare(body), body.scenarios, body.options)}
    except (NeedsInput, Refused) as exc:
        return _not_ready(exc)
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(400, {"error": "scenario", "message": f"Invalid scenario: {exc}"})


@app.get("/api/receipts/{receipt_id}")
def receipt(receipt_id: str):
    found = services.get_receipt(receipt_id)
    if not found:
        raise HTTPException(404, {"error": "not_found", "message": "Receipt not found."})
    return {**found, "intact": receipts.intact(found)}
