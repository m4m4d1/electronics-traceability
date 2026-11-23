"""SQLite storage for lots, step records and holds (standard library only)."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import config

LOT_COLUMNS = ["id", "parent_id", "product", "qty_start", "qty", "started_at", "status",
               "current_step", "updated_at", "source"]
RECORD_COLUMNS = ["lot_id", "step", "machine", "operator", "shift", "track_in", "track_out",
                  "qty_in", "qty_out", "rejects"]
HOLD_COLUMNS = ["lot_id", "step", "reason", "yield_pct", "hold_limit", "opened_at", "released_at"]
TIME_COLUMNS = {"started_at", "updated_at", "track_in", "track_out", "opened_at", "released_at"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS lots (
    id TEXT PRIMARY KEY,
    parent_id TEXT,
    product TEXT NOT NULL,
    qty_start INTEGER NOT NULL,
    qty INTEGER NOT NULL,
    started_at TEXT NOT NULL,
    status TEXT NOT NULL,
    current_step TEXT,
    updated_at TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'sim'
);
CREATE INDEX IF NOT EXISTS idx_lots_parent ON lots (parent_id);
CREATE TABLE IF NOT EXISTS records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lot_id TEXT NOT NULL,
    step TEXT NOT NULL,
    machine TEXT NOT NULL,
    operator TEXT,
    shift TEXT,
    track_in TEXT,
    track_out TEXT NOT NULL,
    qty_in INTEGER NOT NULL,
    qty_out INTEGER NOT NULL,
    rejects TEXT NOT NULL,
    UNIQUE (lot_id, step)
);
CREATE INDEX IF NOT EXISTS idx_records_out ON records (track_out);
CREATE TABLE IF NOT EXISTS holds (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lot_id TEXT NOT NULL,
    step TEXT NOT NULL,
    reason TEXT NOT NULL,
    yield_pct REAL,
    hold_limit REAL,
    opened_at TEXT NOT NULL,
    released_at TEXT,
    UNIQUE (lot_id, step)
);
"""


def db_path() -> Path:
    return config.DB_PATH


@contextmanager
def connect():
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)


def to_iso(ts: datetime | str | None) -> str | None:
    if ts is None or isinstance(ts, str):
        return ts
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc).isoformat(timespec="seconds")


def _values(row: dict, columns: list[str]) -> tuple:
    out = []
    for c in columns:
        v = row.get(c)
        if c in TIME_COLUMNS:
            v = to_iso(v)
        elif c == "rejects":
            v = json.dumps(v or {}, sort_keys=True)
        out.append(v)
    return tuple(out)


def _upsert(table: str, columns: list[str], rows: list[dict]) -> int:
    data = [_values(r, columns) for r in rows]
    with connect() as conn:
        conn.executemany(
            f"INSERT OR REPLACE INTO {table} ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))})",
            data)
    return len(data)


def upsert_lots(rows: list[dict]) -> int:
    return _upsert("lots", LOT_COLUMNS, [{"source": "sim", **r} for r in rows])


def insert_records(rows: list[dict]) -> int:
    """Store step records; a second record for the same lot and step replaces the first."""
    return _upsert("records", RECORD_COLUMNS, rows)


def upsert_holds(rows: list[dict]) -> int:
    return _upsert("holds", HOLD_COLUMNS, rows)


def _record(row: sqlite3.Row) -> dict:
    r = dict(row)
    r["rejects"] = json.loads(r["rejects"] or "{}")
    return r


def count() -> int:
    """Number of step records."""
    with connect() as conn:
        return conn.execute("SELECT COUNT(*) FROM records").fetchone()[0]


def count_lots() -> int:
    with connect() as conn:
        return conn.execute("SELECT COUNT(*) FROM lots").fetchone()[0]


def get_lot(lot_id: str) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM lots WHERE id = ?", (lot_id,)).fetchone()
        return dict(row) if row else None


def lots(hours: int = 72, status: str | None = None, step: str | None = None,
         q: str | None = None, limit: int = 500) -> list[dict]:
    """Lots started in the last `hours`, plus every lot still open (in process or on hold)."""
    since = to_iso(datetime.now(timezone.utc) - timedelta(hours=hours))
    sql = "SELECT * FROM lots WHERE (started_at >= ? OR status IN ('wip', 'hold'))"
    args: list = [since]
    if status:
        sql += " AND status = ?"
        args.append(status)
    if step:
        sql += " AND current_step = ?"
        args.append(step)
    if q:
        sql += " AND (id LIKE ? OR parent_id LIKE ?)"
        args += [f"%{q}%", f"%{q}%"]
    sql += " ORDER BY started_at DESC, id LIMIT ?"
    args.append(limit)
    with connect() as conn:
        return [dict(r) for r in conn.execute(sql, args)]


def children(lot_id: str) -> list[dict]:
    with connect() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM lots WHERE parent_id = ? ORDER BY id", (lot_id,))]


def records_for(lot_ids: list[str]) -> list[dict]:
    if not lot_ids:
        return []
    marks = ", ".join("?" * len(lot_ids))
    with connect() as conn:
        rows = conn.execute(f"SELECT * FROM records WHERE lot_id IN ({marks}) ORDER BY track_out", lot_ids)
        return [_record(r) for r in rows]


def records_since(hours: int = 24, step: str | None = None) -> list[dict]:
    since = to_iso(datetime.now(timezone.utc) - timedelta(hours=hours))
    sql = "SELECT * FROM records WHERE track_out >= ?"
    args: list = [since]
    if step:
        sql += " AND step = ?"
        args.append(step)
    with connect() as conn:
        return [_record(r) for r in conn.execute(sql + " ORDER BY track_out", args)]


def holds_for(lot_ids: list[str]) -> list[dict]:
    if not lot_ids:
        return []
    marks = ", ".join("?" * len(lot_ids))
    with connect() as conn:
        rows = conn.execute(f"SELECT * FROM holds WHERE lot_id IN ({marks}) ORDER BY opened_at", lot_ids)
        return [dict(r) for r in rows]


def holds_since(hours: int = 24) -> list[dict]:
    """Holds opened in the last `hours`, plus any hold that is still open."""
    since = to_iso(datetime.now(timezone.utc) - timedelta(hours=hours))
    with connect() as conn:
        rows = conn.execute("SELECT * FROM holds WHERE opened_at >= ? OR released_at IS NULL "
                            "ORDER BY opened_at DESC", (since,))
        return [dict(r) for r in rows]
