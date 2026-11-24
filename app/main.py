"""REST API (and, once the web/ folder exists, the dashboard).

    uvicorn app.main:app --reload      # then open http://localhost:8000 and /docs

Environment variables:
    TR_DB             SQLite file (default data/trace.db)
    TR_SIMULATE       1 (default) to simulate production, advanced every TR_SIM_INTERVAL seconds
    TR_SIM_INTERVAL   seconds between simulator updates (default 60)
    TR_API_KEY        if set, POST endpoints require the header X-API-Key
"""
import asyncio
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.staticfiles import StaticFiles

from . import __version__, db, simulator, trace
from .config import (DEFECTS, LOT_STATUSES, PLANT, PRODUCTS, SHIFTS, STEP_IDS, STEPS, YIELD_BANDS,
                     shift_at)
from .models import RecordIn

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
STATUS_PATTERN = "^(" + "|".join(LOT_STATUSES) + ")$"


async def simulate_forever(interval: int) -> None:
    while True:
        await asyncio.sleep(interval)
        simulator.tick()


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    task = None
    if os.environ.get("TR_SIMULATE", "1") == "1":
        if db.count() == 0:
            simulator.backfill(hours=72)
        task = asyncio.create_task(simulate_forever(int(os.environ.get("TR_SIM_INTERVAL", "60"))))
    yield
    if task:
        task.cancel()


app = FastAPI(
    title="Electronics Assembly Traceability System",
    description="Lot traceability for a semiconductor assembly-and-test line: genealogy, yield per step, "
                "defect Pareto and alerts.",
    version=__version__,
    lifespan=lifespan,
)


def require_key(x_api_key: str | None) -> None:
    key = os.environ.get("TR_API_KEY")
    if key and x_api_key != key:
        raise HTTPException(401, "invalid or missing X-API-Key")


def check_step(step: str | None) -> None:
    if step is not None and step not in STEPS:
        raise HTTPException(404, f"unknown step '{step}'")


def now() -> datetime:
    return datetime.now(timezone.utc)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "version": __version__, "lots": db.count_lots(), "records": db.count()}


@app.get("/api/meta")
def meta() -> dict:
    """Process steps, machines, defect codes, products and colour bands, for building a UI."""
    return {"plant": PLANT, "steps": STEPS, "step_order": STEP_IDS, "defects": DEFECTS,
            "products": PRODUCTS, "shifts": SHIFTS, "lot_statuses": LOT_STATUSES, "yield_bands": YIELD_BANDS}


@app.get("/api/lots")
def lots(hours: int = Query(72, ge=1, le=24 * 30),
         status: str | None = Query(None, pattern=STATUS_PATTERN),
         step: str | None = None, q: str | None = Query(None, max_length=32)) -> list[dict]:
    """Lots released in the last `hours` plus all open lots, newest first. `q` searches lot IDs."""
    check_step(step)
    rows = db.lots(hours, status, step, q)
    ids = {r["id"] for r in rows} | {r["parent_id"] for r in rows if r["parent_id"]}
    records = db.records_for(sorted(ids))
    return [trace.lot_summary(r, records) for r in rows]


@app.get("/api/lots/{lot_id}")
def lot(lot_id: str) -> dict:
    """One lot with its full genealogy: every step, machine, shift, yield, hold and child lot."""
    row = db.get_lot(lot_id)
    if row is None:
        raise HTTPException(404, f"unknown lot '{lot_id}'")
    ancestors = []
    parent = row["parent_id"]
    while parent:
        p = db.get_lot(parent)
        if p is None:
            break
        ancestors.insert(0, p)
        parent = p["parent_id"]
    chain = [a["id"] for a in ancestors] + [lot_id]
    return trace.genealogy(row, db.records_for(chain), db.holds_for(chain), ancestors, db.children(lot_id))


@app.get("/api/steps")
def steps(hours: int = Query(24, ge=1, le=24 * 30)) -> list[dict]:
    """Yield per step and machine over the last `hours`, with lots waiting at each step."""
    return trace.step_stats(db.records_since(hours), db.lots(hours=hours))


@app.get("/api/steps/{step}/history")
def step_history(step: str, hours: int = Query(72, ge=6, le=24 * 30),
                 bucket: int = Query(6, ge=1, le=24)) -> list[dict]:
    check_step(step)
    return trace.trend(db.records_since(hours + bucket, step), step, now(), hours, bucket)


@app.get("/api/defects")
def defects(hours: int = Query(24, ge=1, le=24 * 30), step: str | None = None) -> list[dict]:
    """Defect Pareto: reject counts per defect code, largest first."""
    check_step(step)
    return trace.pareto(db.records_since(hours, step), step)


@app.get("/api/summary")
def summary() -> dict:
    records = db.records_since(24)
    open_lots = db.lots(hours=24)
    stats = trace.step_stats(records, open_lots)
    packed = [r for r in records if r["step"] == STEP_IDS[-1]]
    below = [s for s in stats if s["band"] in ("below", "hold")]
    worst = min((s for s in stats if s["yield"] is not None),
                key=lambda s: s["yield"] - s["target"], default=None)
    return {
        "lots_wip": sum(1 for lot in open_lots if lot["status"] == "wip"),
        "lots_hold": sum(1 for lot in open_lots if lot["status"] == "hold"),
        "lots_packed_24h": len(packed),
        "units_packed_24h": sum(r["qty_out"] for r in packed),
        "rty_24h": trace.rolled([s["yield"] for s in stats]),
        "steps_below_target": len(below),
        "worst_step": {"step": worst["id"], "yield": worst["yield"], "target": worst["target"]} if worst else None,
        "alerts_24h": len(trace.alerts(stats, db.holds_since(24), now())),
    }


@app.get("/api/alerts")
def alerts(hours: int = Query(24, ge=1, le=24 * 30)) -> list[dict]:
    stats = trace.step_stats(db.records_since(hours))
    return trace.alerts(stats, db.holds_since(hours), now())[:200]


@app.post("/api/records", status_code=201)
def ingest(record: RecordIn, x_api_key: str | None = Header(None)) -> dict:
    """Store a track-out from the MES or a station. A new lot needs `product`."""
    require_key(x_api_key)
    row = record.model_dump()
    row["track_out"] = row["track_out"] or now()
    row["track_in"] = row["track_in"] or row["track_out"]
    row["shift"] = row["shift"] or shift_at(row["track_out"])
    lot_row = db.get_lot(record.lot_id)
    if lot_row is None:
        if not record.product:
            raise HTTPException(422, f"unknown lot '{record.lot_id}': give 'product' to start a new lot")
        lot_row = {"id": record.lot_id, "parent_id": None, "product": record.product, "qty_start": record.qty_in,
                   "started_at": db.to_iso(row["track_in"]), "source": "api"}
    view = trace.record_view({**row, "track_in": db.to_iso(row["track_in"]),
                              "track_out": db.to_iso(row["track_out"])})
    spec = STEPS[record.step]
    on_hold = view["yield"] < spec["hold_limit"]
    nxt = STEP_IDS.index(record.step) + 1
    if on_hold:
        status, current = "hold", record.step
        db.upsert_holds([{"lot_id": record.lot_id, "step": record.step, "reason": "yield",
                          "yield_pct": view["yield"], "hold_limit": spec["hold_limit"],
                          "opened_at": row["track_out"], "released_at": None}])
    elif nxt >= len(STEP_IDS):
        status, current = "done", None
    else:
        status, current = "wip", STEP_IDS[nxt]
    db.insert_records([row])
    db.upsert_lots([{**lot_row, "qty": record.qty_out, "status": status, "current_step": current,
                     "updated_at": row["track_out"]}])
    return {**view, "lot_status": status, "current_step": current, "on_hold": on_hold}


@app.post("/api/lots/{lot_id}/release")
def release(lot_id: str, x_api_key: str | None = Header(None)) -> dict:
    """Release a lot from hold after engineering disposition; it continues at the next step."""
    require_key(x_api_key)
    row = db.get_lot(lot_id)
    if row is None:
        raise HTTPException(404, f"unknown lot '{lot_id}'")
    if row["status"] != "hold":
        raise HTTPException(409, f"lot '{lot_id}' is not on hold")
    open_holds = [h for h in db.holds_for([lot_id]) if h["released_at"] is None]
    for h in open_holds:
        db.upsert_holds([{**h, "released_at": now()}])
    nxt = STEP_IDS.index(row["current_step"]) + 1
    status, current = ("done", None) if nxt >= len(STEP_IDS) else ("wip", STEP_IDS[nxt])
    db.upsert_lots([{**row, "status": status, "current_step": current, "updated_at": now()}])
    return {"id": lot_id, "status": status, "current_step": current, "released": len(open_holds)}


if WEB_DIR.exists():
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
