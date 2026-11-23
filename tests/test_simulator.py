from datetime import datetime, timedelta, timezone

from app import db, simulator
from app.config import DEFECTS, MACHINES, STEP_IDS

END = datetime(2026, 10, 26, 12, tzinfo=timezone.utc)


def test_a_lot_is_released_every_45_minutes():
    state = simulator.simulate(END - timedelta(hours=24), END, seed=1)
    roots = [lot for lot in state["lots"] if lot["parent_id"] is None]
    assert 31 <= len(roots) <= 33
    assert len({lot["id"] for lot in state["lots"]}) == len(state["lots"])


def test_records_are_consistent():
    state = simulator.simulate(END - timedelta(hours=72), END, seed=2)
    assert state["records"]
    for r in state["records"]:
        assert MACHINES[r["machine"]] == r["step"]
        assert 0 <= r["qty_out"] <= r["qty_in"]
        assert sum(r["rejects"].values()) == r["qty_in"] - r["qty_out"]
        assert all(DEFECTS[c]["step"] == r["step"] for c in r["rejects"])
        assert r["track_in"] <= r["track_out"] <= END
        assert r["shift"] in {"A", "B", "C"}


def test_lots_follow_the_process_order_and_quantities_only_fall():
    state = simulator.simulate(END - timedelta(hours=72), END, seed=3)
    for lot in state["lots"]:
        own = [r for r in state["records"] if r["lot_id"] == lot["id"]]
        steps = [r["step"] for r in own]
        assert steps == sorted(steps, key=STEP_IDS.index)
        for a, b in zip(own, own[1:]):
            assert b["qty_in"] == a["qty_out"]
            assert b["track_in"] >= a["track_out"]
        if lot["status"] == "done":
            assert steps[-1] == "pack"


def test_split_lots_have_children_that_share_the_quantity():
    state = simulator.simulate(END - timedelta(hours=72), END, seed=4)
    lots = {lot["id"]: lot for lot in state["lots"]}
    split = [lot for lot in lots.values() if lot["status"] == "split"]
    assert split
    for parent in split:
        kids = [lot for lot in lots.values() if lot["parent_id"] == parent["id"]]
        assert len(kids) == 2
        assert sum(k["qty_start"] for k in kids) == parent["qty"]


def test_low_yield_puts_a_lot_on_hold():
    state = simulator.simulate(END - timedelta(hours=72), END, seed=5)
    assert state["holds"]
    for h in state["holds"]:
        assert h["yield_pct"] < h["hold_limit"]


def test_same_moment_gives_same_answer():
    a = simulator.materialize(simulator.plan_lot(9000), END)
    b = simulator.materialize(simulator.plan_lot(9000), END)
    assert a == b


def test_backfill_stores_production():
    n = simulator.backfill(hours=12)
    assert n > 0
    assert db.count() == n
    assert db.count_lots() >= 15
    simulator.tick()
    assert db.count() >= n
