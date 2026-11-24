from fastapi.testclient import TestClient

from app import simulator
from app.config import STEP_IDS
from app.main import app


def client() -> TestClient:
    simulator.backfill(hours=48)
    return TestClient(app)


def test_health():
    with client() as c:
        body = c.get("/api/health").json()
        assert body["status"] == "ok"
        assert body["lots"] > 50 and body["records"] > 200


def test_lots_list_search_and_filter():
    with client() as c:
        lots = c.get("/api/lots").json()
        assert lots and all(lot["status"] in {"wip", "hold", "split", "done"} for lot in lots)
        first = lots[0]["id"]
        found = c.get(f"/api/lots?q={first[:9]}").json()
        assert first in [lot["id"] for lot in found]
        assert all(lot["status"] == "done" for lot in c.get("/api/lots?status=done").json())
        assert c.get("/api/lots?status=bogus").status_code == 422


def test_lot_genealogy():
    with client() as c:
        lots = c.get("/api/lots?status=done").json()
        body = c.get(f"/api/lots/{lots[0]['id']}").json()
        steps = [r["step"] for r in body["route"]]
        assert steps == STEP_IDS
        assert all(r["machine"] and r["shift"] in {"A", "B", "C"} for r in body["route"])
        assert 0 < body["yield"] <= 100
        assert c.get("/api/lots/NOPE-1").status_code == 404


def test_split_lot_lists_children_and_child_inherits_history():
    with client() as c:
        split = c.get("/api/lots?status=split").json()
        assert split
        parent = c.get(f"/api/lots/{split[0]['id']}").json()
        assert len(parent["children"]) == 2
        child = c.get(f"/api/lots/{parent['children'][0]['id']}").json()
        assert child["ancestors"] == [parent["id"]]
        assert any(r["inherited"] for r in child["route"])


def test_steps_history_and_defects():
    with client() as c:
        steps = c.get("/api/steps?hours=24").json()
        assert [s["id"] for s in steps] == STEP_IDS
        assert all(s["band"] in {"ok", "below", "hold", "none"} for s in steps)
        hist = c.get("/api/steps/wire_bond/history?hours=24&bucket=6").json()
        assert len(hist) == 4
        pareto = c.get("/api/defects?hours=24").json()
        assert pareto and pareto[-1]["cumulative"] == 100.0
        assert c.get("/api/defects?step=nowhere").status_code == 404


def test_summary_and_alerts():
    with client() as c:
        body = c.get("/api/summary").json()
        assert body["lots_wip"] > 0
        assert 80 < body["rty_24h"] <= 100
        alerts = c.get("/api/alerts?hours=24").json()
        assert body["alerts_24h"] == len(alerts)
        assert all(a["kind"] in {"yield", "hold"} for a in alerts)
