from fastapi.testclient import TestClient

from app.main import app

GOOD = {"lot_id": "TEST-001", "product": "BSP-PM32", "step": "incoming", "machine": "IQC-01",
        "operator": "A-03", "qty_in": 10000, "qty_out": 9990, "rejects": {"SCR": 6, "WCR": 4}}


def test_ingest_starts_a_lot_and_moves_it_on():
    with TestClient(app) as c:
        res = c.post("/api/records", json=GOOD)
        assert res.status_code == 201
        body = res.json()
        assert body["yield"] == 99.9 and body["band"] == "ok"
        assert body["lot_status"] == "wip" and body["current_step"] == "saw"
        lot = c.get("/api/lots/TEST-001").json()
        assert lot["qty"] == 9990 and [r["step"] for r in lot["route"]] == ["incoming"]


def test_low_yield_puts_the_lot_on_hold_and_release_frees_it():
    with TestClient(app) as c:
        c.post("/api/records", json=GOOD)
        res = c.post("/api/records", json={"lot_id": "TEST-001", "step": "saw", "machine": "SAW-02",
                                            "qty_in": 9990, "qty_out": 9600, "rejects": {"CHP": 390}})
        body = res.json()
        assert body["on_hold"] is True and body["band"] == "hold"
        assert c.get("/api/lots?status=hold").json()[0]["id"] == "TEST-001"
        alerts = c.get("/api/alerts").json()
        assert any(a["kind"] == "hold" and a["lot_id"] == "TEST-001" and a["active"] for a in alerts)
        released = c.post("/api/lots/TEST-001/release").json()
        assert released["status"] == "wip" and released["current_step"] == "die_attach"
        assert c.post("/api/lots/TEST-001/release").status_code == 409


def test_ingest_validates_input():
    with TestClient(app) as c:
        assert c.post("/api/records", json={**GOOD, "step": "polish"}).status_code == 422
        assert c.post("/api/records", json={**GOOD, "machine": "WB-01"}).status_code == 422
        assert c.post("/api/records", json={**GOOD, "rejects": {"SCR": 3}}).status_code == 422
        assert c.post("/api/records", json={**GOOD, "rejects": {"NSP": 10}}).status_code == 422
        assert c.post("/api/records", json={**GOOD, "qty_out": 10001}).status_code == 422
        assert c.post("/api/records", json={**GOOD, "product": None}).status_code == 422


def test_api_key_is_enforced_when_set(monkeypatch):
    monkeypatch.setenv("TR_API_KEY", "secret")
    with TestClient(app) as c:
        assert c.post("/api/records", json=GOOD).status_code == 401
        assert c.post("/api/records", json=GOOD, headers={"X-API-Key": "secret"}).status_code == 201
        assert c.post("/api/lots/TEST-001/release").status_code == 401
