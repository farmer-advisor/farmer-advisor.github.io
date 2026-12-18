"""HTTP API for the Finnish field advisor.

Run from the repo root:  PYTHONPATH=engine:api:. uvicorn main:app --reload --port 8000
Data:                    FIELD_DATA=sample (default, offline) or FIELD_DATA=live (all Finnish and European
                         sources through the unified data layer, see api/datasource.py and /api/data/sources)
Debug output:            set FIELD_DEBUG=1
Cross-origin web app:    CORS_ORIGINS=https://farmer-advisor.github.io (comma separated; unset = same origin only)
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

import data_api
import explorer
import national
import datasource
from fieldwater import receipts
from fieldwater.advisor import compare, recommend
from fieldwater.domain import SUPPORTED_SYSTEMS, FieldConfig, FieldEvent, NeedsInput, Options, Refused
from fieldwater.evapotranspiration import CROP_LABELS
from services import LocalServices

DEBUG = os.getenv("FIELD_DEBUG") == "1"
logging.basicConfig(level=logging.DEBUG if DEBUG else logging.INFO)
log = logging.getLogger("api")
LAYERS = json.loads((Path(__file__).parent.parent / "spec/finland/map-layers.json").read_text())

app = FastAPI(title="Finnish field advisor API", version="0.2.0")
CORS_ORIGINS = [o.strip().rstrip("/") for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]
if CORS_ORIGINS:  # for a web app on another host, such as the GitHub Pages site
    app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_methods=["GET", "POST"],
                       allow_headers=["Content-Type", "x-app-request"])
    log.info("CORS allowed for %s", CORS_ORIGINS)
app.include_router(explorer.router)
app.include_router(national.router)
app.include_router(data_api.router)
services = LocalServices()


@app.exception_handler(Exception)
async def unexpected(request: Request, exc: Exception):
    log.exception("Unhandled error on %s", request.url.path)
    return JSONResponse({"error": "internal", "message": repr(exc) if DEBUG else "Something went wrong."}, 500)


@app.exception_handler(HTTPException)
async def http_error(_: Request, exc: HTTPException):
    detail = exc.detail if isinstance(exc.detail, dict) else {"error": "request", "message": str(exc.detail)}
    return JSONResponse(detail, exc.status_code)


SYSTEM_LABELS = {"drip": "Drip", "overhead_sprinkler": "Sprinkler line", "traveller_gun": "Travelling gun",
                 "center_pivot": "Centre pivot", "subsurface_drainage": "Controlled drainage (sub-irrigation)"}


@app.get("/api/app-info")
def app_info():
    return {"env": datasource.current().mode, "buildId": "finland-0.2", "region": "FI", "timeZone": "Europe/Helsinki",
            "supportedCrops": [{"id": k, "label": v} for k, v in CROP_LABELS.items()],
            "soilClasses": datasource.soil_class_names(),
            "irrigationSystems": [{"id": k, "label": v, "operational": k in SUPPORTED_SYSTEMS}
                                  for k, v in SYSTEM_LABELS.items()]}


@app.get("/api/geocode")
def geocode(q: str = Query(min_length=2, max_length=200)):
    src = datasource.current()
    hits = [p for p in src.places(q) if src.covered(p["lat"], p["lon"])]
    return {"results": [{"label": p["label"], "kind": "place", "lat": p["lat"], "lon": p["lon"], "source": p["source"]}
                        for p in hits]}


@app.get("/api/stations")
def stations():
    return {"stations": datasource.current().stations(), "warnings": []}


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
