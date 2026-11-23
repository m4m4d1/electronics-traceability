"""Realistic simulated production for the assembly-and-test line.

A new lot is released every 45 minutes. Each lot is planned in full when it starts: queue time
before every step, the machine and shift that run it, processing time, and rejects per defect
code. On top of a normal loss rate (a bit better than each step's target) the simulator adds:

* drift days: a machine runs worse than usual for a whole day (worn capillary, dirty saw blade),
  which can pull the step's yield below target;
* excursions: a few hours where one machine produces many rejects of one defect code, which puts
  the lots it touched on hold until an engineer releases them;
* splits: some lots are split in two before final test so two testers can run them in parallel.

Everything is derived from hashes of the lot slot, machine and time, so the same moment always
gives the same answer and a running server can extend the history without contradicting it.

    python -m app.simulator --hours 72      # fill the database with 3 days of production
"""
import argparse
import random
from datetime import datetime, timedelta, timezone

from . import db
from .config import DEFECTS, PRODUCTS, STEP_IDS, STEPS, WIB, shift_at

SEED = 42
LOT_INTERVAL = timedelta(minutes=45)
EPOCH = datetime(2026, 1, 1, tzinfo=WIB)  # slot 0; 32 slots per day, aligned to local midnight
SLOTS_PER_DAY = int(timedelta(days=1) / LOT_INTERVAL)
MAX_LOT_AGE = timedelta(hours=60)  # a lot is finished (or long split) well within this
BASE_LOSS_SHARE = 0.65  # normal loss as a share of each step's allowed loss (1 - target)
QUEUE_MEAN_HOURS = 0.8
DRIFT_CHANCE = 0.08  # per machine per day
DRIFT_FACTOR = 2.8
EXCURSION_CHANCE = 0.008  # per machine per hour
SPLIT_CHANCE = 0.2
RELEASE_HOURS = (2.0, 9.0)  # engineering disposition time for a lot on hold


def slot_of(ts: datetime) -> int:
    return int((ts - EPOCH) // LOT_INTERVAL)


def lot_id_for(slot: int) -> str:
    local = (EPOCH + slot * LOT_INTERVAL).astimezone(WIB)
    return f"BT{local:%y%m%d}-{slot % SLOTS_PER_DAY + 1:02d}"


def machine_factor(machine: str, ts: datetime, seed: int = SEED) -> tuple[float, str | None]:
    """How much worse than normal a machine runs at `ts`, and the defect code it is producing."""
    day = ts.astimezone(WIB).date()
    step = next(s for s, spec in STEPS.items() if machine in spec["machines"])
    codes = [c for c, d in DEFECTS.items() if d["step"] == step]
    factor, code = 1.0, None
    rng = random.Random(f"{seed}:drift:{machine}:{day}")
    if rng.random() < DRIFT_CHANCE:
        factor, code = DRIFT_FACTOR, rng.choice(codes)
    hour = ts.replace(minute=0, second=0, microsecond=0)
    for back in range(6):
        r = random.Random(f"{seed}:excursion:{machine}:{(hour - timedelta(hours=back)).isoformat()}")
        if r.random() < EXCURSION_CHANCE:
            length = r.randint(2, 6)
            if back < length:
                strength = r.uniform(4.0, 8.0)
                if strength > factor:
                    factor, code = strength, r.choice(codes)
    return factor, code


def _rejects(step: str, n: int, focus: str | None, rng: random.Random) -> dict[str, int]:
    codes = [c for c, d in DEFECTS.items() if d["step"] == step]
    weights = [DEFECTS[c]["weight"] * (8 if c == focus else 1) for c in codes]
    out: dict[str, int] = {}
    for c in rng.choices(codes, weights=weights, k=n):
        out[c] = out.get(c, 0) + 1
    return out


def _run(lot: dict, first: int, t: datetime, qty: int, rng: random.Random, plan: dict, seed: int) -> None:
    """Plan `lot` from step index `first`, adding records, holds and child lots to `plan`."""
    product = PRODUCTS[lot["product"]]
    for i in range(first, len(STEP_IDS)):
        step = STEP_IDS[i]
        spec = STEPS[step]
        if step == "final_test" and lot["parent_id"] is None and rng.random() < SPLIT_CHANCE:
            lot["split_at"] = t
            half = (qty + 1) // 2
            for n, child_qty in ((1, half), (2, qty - half)):
                child = {"id": f"{lot['id']}.{n}", "parent_id": lot["id"], "product": lot["product"],
                         "qty_start": child_qty, "started_at": t}
                plan["lots"].append(child)
                _run(child, i, t, child_qty, random.Random(f"{seed}:{child['id']}"), plan, seed)
            return
        track_in = t + timedelta(hours=min(4.0, rng.expovariate(1 / QUEUE_MEAN_HOURS)))
        machine = rng.choice(spec["machines"])
        hours = spec["hours"] * (0.6 + 0.4 * qty / 12000) * rng.uniform(0.85, 1.2)
        track_out = track_in + timedelta(hours=hours)
        factor, focus = machine_factor(machine, track_in, seed)
        loss = (100 - spec["target"]) / 100 * BASE_LOSS_SHARE * factor * rng.lognormvariate(0, 0.35)
        if step == "final_test":
            loss *= product["test_factor"]
        n_rejects = min(qty, max(0, round(qty * loss + rng.gauss(0, 0.6))))
        shift = shift_at(track_in)
        plan["records"].append({
            "lot_id": lot["id"], "step": step, "machine": machine,
            "operator": f"{shift}-{rng.randint(1, 14):02d}", "shift": shift,
            "track_in": track_in, "track_out": track_out, "qty_in": qty, "qty_out": qty - n_rejects,
            "rejects": _rejects(step, n_rejects, focus, rng),
        })
        yield_pct = round(100 * (qty - n_rejects) / qty, 2)
        qty -= n_rejects
        t = track_out
        if yield_pct < spec["hold_limit"]:
            released = t + timedelta(hours=rng.uniform(*RELEASE_HOURS))
            plan["holds"].append({"lot_id": lot["id"], "step": step, "reason": "yield", "yield_pct": yield_pct,
                                  "hold_limit": spec["hold_limit"], "opened_at": t, "released_at": released})
            t = released
    lot["done_at"] = t


def plan_lot(slot: int, seed: int = SEED) -> dict:
    """The complete future of the lot released in `slot` (and of its child lots)."""
    rng = random.Random(f"{seed}:lot:{slot}")
    start = EPOCH + slot * LOT_INTERVAL + timedelta(minutes=rng.uniform(0, 8))
    names = list(PRODUCTS)
    product = rng.choices(names, weights=[PRODUCTS[p]["mix"] for p in names])[0]
    qty = rng.randint(4, 12) * PRODUCTS[product]["dies_per_wafer"]
    lot = {"id": lot_id_for(slot), "parent_id": None, "product": product, "qty_start": qty, "started_at": start}
    plan = {"lots": [lot], "records": [], "holds": []}
    _run(lot, 0, start, qty, rng, plan, seed)
    return plan


def materialize(plan: dict, now: datetime) -> dict:
    """What of a plan has happened by `now`: lots with their status, records and holds."""
    records = [r for r in plan["records"] if r["track_out"] <= now]
    holds = [{**h, "released_at": h["released_at"] if h["released_at"] <= now else None}
             for h in plan["holds"] if h["opened_at"] <= now]
    lots = []
    for lot in plan["lots"]:
        if lot["started_at"] > now:
            continue
        own = [r for r in records if r["lot_id"] == lot["id"]]
        open_hold = next((h for h in holds if h["lot_id"] == lot["id"] and h["released_at"] is None), None)
        done = [r["step"] for r in own]
        if lot.get("split_at") and lot["split_at"] <= now:
            status, step = "split", "final_test"
        elif open_hold:
            status, step = "hold", open_hold["step"]
        elif lot.get("done_at") and lot["done_at"] <= now and len(done) and done[-1] == STEP_IDS[-1]:
            status, step = "done", None
        else:
            start = STEP_IDS.index("final_test") if lot["parent_id"] else 0
            remaining = [s for s in STEP_IDS[start:] if s not in done]
            status, step = "wip", remaining[0] if remaining else None
        lots.append({
            "id": lot["id"], "parent_id": lot["parent_id"], "product": lot["product"],
            "qty_start": lot["qty_start"], "qty": own[-1]["qty_out"] if own else lot["qty_start"],
            "started_at": lot["started_at"], "status": status, "current_step": step,
            "updated_at": own[-1]["track_out"] if own else lot["started_at"],
        })
    return {"lots": lots, "records": records, "holds": holds}


def simulate(start: datetime, end: datetime, seed: int = SEED) -> dict:
    """State at `end` of every lot released between `start` and `end`."""
    out = {"lots": [], "records": [], "holds": []}
    for slot in range(slot_of(start) + 1, slot_of(end) + 1):
        state = materialize(plan_lot(slot, seed), end)
        for k in out:
            out[k].extend(state[k])
    return out


def store(state: dict) -> int:
    db.upsert_lots(state["lots"])
    db.upsert_holds(state["holds"])
    return db.insert_records(state["records"])


def backfill(hours: int = 72, seed: int = SEED) -> int:
    """Store `hours` of production ending now; returns the number of step records."""
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    db.init_db()
    return store(simulate(now - timedelta(hours=hours), now, seed))


def tick(now: datetime | None = None, seed: int = SEED) -> int:
    """Bring every recent simulated lot up to `now` (safe to call repeatedly)."""
    now = now or datetime.now(timezone.utc)
    return store(simulate(now - MAX_LOT_AGE, now, seed))


def main() -> None:
    parser = argparse.ArgumentParser(description="Fill the database with simulated production.")
    parser.add_argument("--hours", type=int, default=72)
    args = parser.parse_args()
    n = backfill(args.hours)
    print(f"stored {n} step records for {db.count_lots()} lots in {db.db_path()}")


if __name__ == "__main__":
    main()
