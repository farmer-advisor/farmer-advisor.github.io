from datetime import date, timedelta

from fastapi.testclient import TestClient

import main

client = TestClient(main.app)
Q = {"lat": 28.1, "lon": -81.7}
H = {"x-app-request": "1"}


def body(**extra):
    d = date.today()
    return {"config": {"location": Q, "crop": "bell_pepper", "plantingDate": str(d - timedelta(days=40)),
                       "irrigation": {"system": "drip", "applicationRate": {"value": 0.1, "unit": "in/h"}}},
            "events": [{"kind": "wetted", "date": str(d - timedelta(days=4))}], **extra}


def test_explorer_sections():
    for name in ("soil", "weather", "forecast", "groundwater", "context", "climate"):
        r = client.get(f"/api/explorer/{name}", params=Q)
        assert r.status_code == 200 and r.json()["status"] == "ok", name
        assert r.json()["data"]["statements"] and r.json()["provenance"]
    assert client.get("/api/explorer/soil", params={"lat": 65, "lon": 25}).json()["status"] == "out_of_coverage"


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
