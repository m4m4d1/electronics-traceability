from datetime import datetime, timezone

import pytest

from app import trace

NOW = datetime(2026, 10, 26, 12, tzinfo=timezone.utc)


def rec(lot, step, machine, qty_in, qty_out, rejects=None, out="2026-10-26T10:00:00+00:00"):
    return {"lot_id": lot, "step": step, "machine": machine, "operator": "A-01", "shift": "A",
            "track_in": out, "track_out": out, "qty_in": qty_in, "qty_out": qty_out,
            "rejects": rejects if rejects is not None else {}}


@pytest.mark.parametrize("y,expected", [(99.5, "ok"), (99.0, "ok"), (98.2, "below"), (97.0, "hold"), (None, "none")])
def test_wire_bond_bands(y, expected):
    # wire bond: target 99.0 %, hold limit 97.5 %
    assert trace.band("wire_bond", y) == expected


def test_rolled_throughput_yield_multiplies_step_yields():
    assert trace.rolled([99.0, 98.0]) == pytest.approx(97.02)
    assert trace.rolled([None, 50.0]) == 50.0
    assert trace.rolled([]) is None


def test_step_stats_per_step_and_machine():
    records = [rec("L1", "wire_bond", "WB-01", 1000, 995, {"NSP": 5}),
               rec("L2", "wire_bond", "WB-03", 1000, 960, {"NSP": 30, "BLF": 10})]
    lots = [{"id": "L3", "status": "wip", "current_step": "wire_bond"},
            {"id": "L4", "status": "hold", "current_step": "wire_bond"}]
    wb = next(s for s in trace.step_stats(records, lots) if s["id"] == "wire_bond")
    assert wb["qty_in"] == 2000 and wb["rejects"] == 45
    assert wb["yield"] == 97.75 and wb["band"] == "below"
    assert {m["id"]: m["band"] for m in wb["machines"]}["WB-03"] == "hold"
    assert wb["top_defect"]["code"] == "NSP"
    assert wb["wip"] == 1 and wb["hold"] == 1


def test_pareto_is_sorted_and_cumulative():
    records = [rec("L1", "wire_bond", "WB-01", 1000, 960, {"NSP": 25, "BLF": 15}),
               rec("L1", "final_test", "FT-01", 960, 900, {"PAR": 60})]
    p = trace.pareto(records)
    assert [x["code"] for x in p] == ["PAR", "NSP", "BLF"]
    assert p[-1]["cumulative"] == 100.0
    assert [x["code"] for x in trace.pareto(records, "wire_bond")] == ["NSP", "BLF"]


def test_genealogy_of_a_child_lot_includes_parent_steps():
    parent = {"id": "P", "parent_id": None, "product": "BSP-PM32", "qty_start": 1000, "qty": 980,
              "status": "split", "current_step": "final_test"}
    child = {"id": "P.1", "parent_id": "P", "product": "BSP-PM32", "qty_start": 490, "qty": 480,
             "status": "done", "current_step": None}
    records = [rec("P", "incoming", "IQC-01", 1000, 990, {"SCR": 10}),
               rec("P", "wire_bond", "WB-02", 990, 980, {"NSL": 10}),
               rec("P.1", "final_test", "FT-02", 490, 480, {"OPS": 10})]
    g = trace.genealogy(child, records, [], [parent], [])
    assert [r["step"] for r in g["route"]] == ["incoming", "wire_bond", "final_test"]
    assert [r["inherited"] for r in g["route"]] == [True, True, False]
    assert g["ancestors"] == ["P"]
    assert g["machines"] == ["IQC-01", "WB-02", "FT-02"]
    assert g["yield"] == pytest.approx(96.0, abs=0.05)
    assert trace.lot_summary(child, records)["yield"] == g["yield"]


def test_alerts_for_low_yield_and_holds():
    records = [rec("L1", "wire_bond", "WB-03", 1000, 960, {"NSP": 40})]
    holds = [{"lot_id": "L1", "step": "wire_bond", "reason": "yield", "yield_pct": 96.0, "hold_limit": 97.5,
              "opened_at": "2026-10-26T10:00:00+00:00", "released_at": None}]
    hits = trace.alerts(trace.step_stats(records), holds, NOW)
    assert {a["kind"] for a in hits} == {"yield", "hold"}
    y = next(a for a in hits if a["kind"] == "yield")
    assert y["step"] == "wire_bond" and y["machine"] == "WB-03" and y["severity"] == "high"
    assert all(a["active"] for a in hits)


def test_trend_bins_by_hours():
    records = [rec("L1", "mold", "MLD-01", 1000, 990, {"VOI": 10}, out="2026-10-26T07:30:00+00:00"),
               rec("L2", "mold", "MLD-02", 1000, 1000, {}, out="2026-10-26T08:30:00+00:00")]
    bins = trace.trend(records, "mold", NOW, hours=12, bucket=6)
    assert len(bins) == 2
    assert bins[1]["lots"] == 2 and bins[1]["yield"] == 99.5
    assert bins[0]["yield"] is None
