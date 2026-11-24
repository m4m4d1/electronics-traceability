"""Yield, lot genealogy, defect Pareto and alerts.

Step yield is the share of units that leave a step good: qty_out / qty_in. The overall yield of
the line is the rolled throughput yield (RTY), the product of the step yields, which is the
chance that a unit passes every step first time. A lot's own yield is computed the same way
over the steps it has passed, so a child lot after a split inherits its parent's history.

A step is "below target" when its yield over the window is under the step target, and a
single lot is put "on hold" when its yield at a step drops under the step's hold limit.
"""
from datetime import datetime, timedelta

from .config import DEFECTS, LOT_STATUSES, STEP_IDS, STEPS, YIELD_BANDS


def pct(qty_out: int, qty_in: int) -> float | None:
    return round(100 * qty_out / qty_in, 2) if qty_in else None


def band(step: str, yield_pct: float | None) -> str:
    if yield_pct is None:
        return "none"
    spec = STEPS[step]
    if yield_pct >= spec["target"]:
        return "ok"
    return "below" if yield_pct >= spec["hold_limit"] else "hold"


def rolled(yields: list[float | None]) -> float | None:
    """Rolled throughput yield in percent from step yields in percent."""
    known = [y for y in yields if y is not None]
    if not known:
        return None
    out = 1.0
    for y in known:
        out *= y / 100
    return round(100 * out, 2)


def record_view(r: dict) -> dict:
    y = pct(r["qty_out"], r["qty_in"])
    return {**r, "yield": y, "band": band(r["step"], y), "step_label": label(r["step"])}


def label(step: str | None) -> dict | None:
    return {"en": STEPS[step]["en"], "id": STEPS[step]["id"]} if step else None


def _order(r: dict) -> int:
    return STEP_IDS.index(r["step"])


def lot_summary(lot: dict, records: list[dict]) -> dict:
    """A lot for list views: status, current step and its yield so far.

    A child lot's yield includes the steps its parent passed before the split, when the
    parent's records are in `records`.
    """
    own = [r for r in records if r["lot_id"] == lot["id"]]
    done = {r["step"] for r in own}
    if lot.get("parent_id"):
        own += [r for r in records if r["lot_id"] == lot["parent_id"] and r["step"] not in done]
    own.sort(key=_order)
    return {**lot, "status_label": LOT_STATUSES[lot["status"]], "step_label": label(lot["current_step"]),
            "yield": rolled([pct(r["qty_out"], r["qty_in"]) for r in own]),
            "steps_done": len(own)}


def genealogy(lot: dict, records: list[dict], holds: list[dict], ancestors: list[dict],
              children: list[dict]) -> dict:
    """Full history of a lot: every step (own and inherited from parents), holds and child lots.

    `records` and `holds` must cover the lot and all its `ancestors` (root first).
    """
    chain = [a["id"] for a in ancestors] + [lot["id"]]
    route = []
    for i, lot_id in enumerate(chain):
        own = [r for r in records if r["lot_id"] == lot_id]
        if i + 1 < len(chain):  # a parent only contributes the steps before the split
            child_first = min((_order(r) for r in records if r["lot_id"] == chain[i + 1]),
                              default=len(STEP_IDS))
            own = [r for r in own if _order(r) < child_first]
        route += [{**record_view(r), "inherited": lot_id != lot["id"]} for r in sorted(own, key=_order)]
    hold_views = [{**h, "open": h["released_at"] is None, "step_label": label(h["step"])}
                  for h in holds if h["lot_id"] in chain]
    return {
        **lot_summary(lot, records),
        "yield": rolled([r["yield"] for r in route]),
        "ancestors": [a["id"] for a in ancestors],
        "children": [{"id": c["id"], "qty_start": c["qty_start"], "status": c["status"],
                      "status_label": LOT_STATUSES[c["status"]]} for c in children],
        "route": route,
        "holds": hold_views,
        "machines": list(dict.fromkeys(r["machine"] for r in route)),
    }


def step_stats(records: list[dict], lots: list[dict] | None = None) -> list[dict]:
    """Yield per step (and per machine) over the given records, with WIP counts from `lots`."""
    lots = lots or []
    out = []
    for step, spec in STEPS.items():
        recs = [r for r in records if r["step"] == step]
        qty_in = sum(r["qty_in"] for r in recs)
        qty_out = sum(r["qty_out"] for r in recs)
        y = pct(qty_out, qty_in)
        machines = []
        for m in spec["machines"]:
            mr = [r for r in recs if r["machine"] == m]
            my = pct(sum(r["qty_out"] for r in mr), sum(r["qty_in"] for r in mr))
            machines.append({"id": m, "lots": len(mr), "yield": my, "band": band(step, my)})
        codes: dict[str, int] = {}
        for r in recs:
            for c, n in r["rejects"].items():
                codes[c] = codes.get(c, 0) + n
        top = max(codes, key=codes.get) if codes else None
        out.append({
            "id": step, "order": STEP_IDS.index(step) + 1, "en": spec["en"], "label_id": spec["id"],
            "short": spec["short"], "target": spec["target"], "hold_limit": spec["hold_limit"],
            "lots": len(recs), "qty_in": qty_in, "qty_out": qty_out, "rejects": qty_in - qty_out,
            "yield": y, "band": band(step, y), "machines": machines,
            "top_defect": {"code": top, "count": codes[top], **_defect_label(top)} if top else None,
            "wip": sum(1 for lot in lots if lot["status"] == "wip" and lot["current_step"] == step),
            "hold": sum(1 for lot in lots if lot["status"] == "hold" and lot["current_step"] == step),
        })
    return out


def _defect_label(code: str) -> dict:
    return {"en": DEFECTS[code]["en"], "id": DEFECTS[code]["id"], "step": DEFECTS[code]["step"]}


def pareto(records: list[dict], step: str | None = None) -> list[dict]:
    """Defect codes by count, largest first, with their cumulative share of all rejects."""
    counts: dict[str, int] = {}
    for r in records:
        if step and r["step"] != step:
            continue
        for c, n in r["rejects"].items():
            counts[c] = counts.get(c, 0) + n
    total = sum(counts.values())
    out, running = [], 0
    for code, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
        if not n:
            continue
        running += n
        out.append({"code": code, **_defect_label(code), "count": n,
                    "share": round(100 * n / total, 1), "cumulative": round(100 * running / total, 1)})
    return out


def trend(records: list[dict], step: str, now: datetime, hours: int = 72, bucket: int = 6) -> list[dict]:
    """Yield of one step in `bucket`-hour bins over the last `hours`."""
    start = now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=hours)
    bins = []
    for i in range(0, hours, bucket):
        lo, hi = start + timedelta(hours=i), start + timedelta(hours=i + bucket)
        recs = [r for r in records if r["step"] == step and lo.isoformat() <= _iso(r["track_out"]) < hi.isoformat()]
        qty_in, qty_out = sum(r["qty_in"] for r in recs), sum(r["qty_out"] for r in recs)
        bins.append({"start": lo.isoformat(timespec="seconds"), "lots": len(recs), "qty_in": qty_in,
                     "qty_out": qty_out, "yield": pct(qty_out, qty_in)})
    return bins


def _iso(ts) -> str:
    return ts if isinstance(ts, str) else ts.isoformat(timespec="seconds")


def alerts(stats: list[dict], holds: list[dict], now: datetime) -> list[dict]:
    """Steps below their yield target and lots put on hold, newest first."""
    out = []
    for s in stats:
        if s["band"] in ("below", "hold"):
            worst = min((m for m in s["machines"] if m["yield"] is not None), key=lambda m: m["yield"])
            out.append({"kind": "yield", "severity": "high" if s["band"] == "hold" else "medium",
                        "step": s["id"], "step_label": label(s["id"]), "yield": s["yield"],
                        "target": s["target"], "machine": worst["id"], "machine_yield": worst["yield"],
                        "top_defect": s["top_defect"], "active": True,
                        "timestamp": now.isoformat(timespec="seconds")})
    for h in holds:
        out.append({"kind": "hold", "severity": "high" if h["released_at"] is None else "low",
                    "lot_id": h["lot_id"], "step": h["step"], "step_label": label(h["step"]),
                    "yield": h["yield_pct"], "hold_limit": h["hold_limit"], "reason": h["reason"],
                    "active": h["released_at"] is None, "released_at": h["released_at"],
                    "timestamp": _iso(h["opened_at"])})
    return sorted(out, key=lambda a: (a["active"], a["timestamp"]), reverse=True)
