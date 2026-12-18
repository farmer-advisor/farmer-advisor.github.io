"""Routes of the unified data layer: one generic endpoint per variable, the source catalogue and health.

GET /api/data/sources                 every variable, its sources in the order they are asked, and readiness
GET /api/data/health                  per provider: state, calls, errors, circuit, rate tokens; cache stats
GET /api/data/probe                   calls every ready provider once (header x-app-request: 1); slow
GET /api/data/{variable}?lat=&lon=    one answer with data, quality flags, provenance and the attempt trail
    extra query parameters go to the provider (year, heightM, days, region, crops, items, periods, text)
"""
from __future__ import annotations

import logging
from datetime import date
from typing import Optional

from fastapi import APIRouter, Header, HTTPException, Query, Request

import datasource
from data_sources.hub import VARIABLES

router = APIRouter()
log = logging.getLogger("data_api")
RESERVED = {"lat", "lon", "start", "end"}


def _value(v: str):
    for cast in (int, float):
        try:
            return cast(v)
        except ValueError:
            pass
    return v


def provider_params(request: Request) -> dict:
    out = {}
    for key in {k for k in request.query_params if k not in RESERVED}:
        values = request.query_params.getlist(key)
        out[key] = [_value(v) for v in values] if len(values) > 1 or key in ("crops", "years", "items") else _value(values[0])
    return out


@router.get("/api/data/sources")
def sources():
    src = datasource.current()
    return {"mode": src.hub.mode, "european": src.hub.european, "variables": src.hub.describe()}


@router.get("/api/data/health")
def health():
    return datasource.current().hub.health()


@router.get("/api/data/probe")
def probe(provider: Optional[list[str]] = Query(None), x_app_request: Optional[str] = Header(None)):
    if x_app_request != "1":
        raise HTTPException(403, {"error": "header", "message": "Send the header x-app-request: 1."})
    return {"results": datasource.current().hub.probe(provider)}


@router.get("/api/data/{variable}")
def data(variable: str, request: Request, lat: Optional[float] = Query(None, ge=-90, le=90),
         lon: Optional[float] = Query(None, ge=-180, le=180), start: Optional[date] = None, end: Optional[date] = None):
    var = VARIABLES.get(variable)
    if var is None:
        raise HTTPException(404, {"error": "unknown_variable", "message": f"Unknown variable '{variable}'.",
                                  "known": sorted(VARIABLES)})
    src = datasource.current()
    if var.point:
        if lat is None or lon is None:
            raise HTTPException(400, {"error": "location", "message": f"{variable} needs lat and lon."})
        if not src.covered(lat, lon):
            return {"variable": variable, "status": "out_of_coverage", "data": None, "provenance": [], "warnings": []}
    if var.shape == "daily_series" and (start is None or end is None):
        raise HTTPException(400, {"error": "period", "message": f"{variable} needs start and end dates."})
    if start and end and (start > end or (end - start).days > 366):
        raise HTTPException(400, {"error": "period", "message": "Choose a period of 1 to 367 days."})
    try:
        ans = src.answer(variable, lat, lon, start, end, **provider_params(request))
    except ValueError as exc:
        raise HTTPException(400, {"error": "query", "message": str(exc)})
    return ans.as_dict()
