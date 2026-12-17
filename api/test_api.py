from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

import explorer
import main

client = TestClient(main.app)
Q = {"lat": 60.81, "lon": 23.49}  # Jokioinen
H = {"x-app-request": "1"}
TODAY = date(2026, 7, 10)


@pytest.fixture(autouse=True)
def summer(monkeypatch):
    monkeypatch.setattr(main.services, "today", lambda: TODAY)
    monkeypatch.setattr(explorer, "today", lambda: TODAY)


def body(**extra):
    d = TODAY
    return {"config": {"location": Q, "crop": "strawberry", "plantingDate": str(d - timedelta(days=40)),
                       "irrigation": {"system": "drip", "applicationRate": {"value": 2, "unit": "mm/h"}}},
            "events": [{"kind": "wetted", "date": str(d - timedelta(days=4))}], **extra}


def test_app_info_is_finnish():
    info = client.get("/api/app-info").json()
    assert info["region"] == "FI" and "potato" in [c["id"] for c in info["supportedCrops"]]
    assert {"id": "clay"}.items() <= info["soilClasses"][5].items()


def test_explorer_sections():
    for name in ("soil", "weather", "forecast", "groundwater", "context", "climate"):
        r = client.get(f"/api/explorer/{name}", params=Q)
        assert r.status_code == 200 and r.json()["status"] == "ok", name
        assert r.json()["data"]["statements"] and r.json()["provenance"]
    w = client.get("/api/explorer/weather", params=Q).json()["data"]
    assert w["season"]["effectiveTemperatureSumDegC"] > 300  # July in southern Finland
    assert client.get("/api/explorer/soil", params={"lat": 59.33, "lon": 18.07}).json()["status"] == "out_of_coverage"


def test_geocode_finnish_places():
    labels = [r["label"] for r in client.get("/api/geocode", params={"q": "seinä"}).json()["results"]]
    assert labels == ["Seinäjoki, Etelä-Pohjanmaa"]


def test_advice_receipt_and_tampering():
    assert client.post("/api/advisor/recommend", json=body()).status_code == 403
    r = client.post("/api/advisor/recommend", json=body(), headers=H).json()
    assert r["status"] == "ok" and len(r["plan"]) == 7
    url = f"/api/receipts/{r['receiptId']}"
    assert client.get(url).json()["intact"] is True
    main.services.receipts[r["receiptId"]]["body"]["engine"] = "edited"
    assert client.get(url).json()["intact"] is False


def test_needs_input_and_scenarios():
    assert client.post("/api/advisor/recommend", json=body(events=[]), headers=H).json()["status"] == "needs_input"
    ok = client.post("/api/advisor/scenarios", json=body(scenarios=[{"kind": "delay", "days": 2}]), headers=H)
    assert len(ok.json()["results"]) == 2
    bad = client.post("/api/advisor/scenarios", json=body(scenarios=[{"kind": "nope"}]), headers=H)
    assert bad.status_code == 400


def test_cors_is_off_unless_configured():
    r = client.options("/api/app-info", headers={"Origin": "https://farmer-advisor.github.io", "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in r.headers
