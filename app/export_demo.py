"""Export a static snapshot of the API for the GitHub Pages demo.

    python -m app.export_demo        # writes web/data/demo.json

The dashboard reads this file when no API is available, so the same web/
folder works both behind the FastAPI server and as a static site.
"""
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from . import config, simulator

OUT = Path(__file__).resolve().parent.parent / "web" / "data" / "demo.json"


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        config.DB_PATH = Path(tmp) / "demo.db"
        os.environ["TR_SIMULATE"] = "0"
        simulator.backfill(hours=72)
        from .main import app

        paths = ["lots", "summary", "steps?hours=24", "alerts?hours=24", "defects?hours=24"]
        paths += [f"defects?hours=24&step={s}" for s in config.STEP_IDS]
        paths += [f"steps/{s}/history?hours=72" for s in config.STEP_IDS]
        with TestClient(app) as client:
            api = {p: client.get(f"/api/{p}").json() for p in paths}
            lot_ids = {lot["id"] for lot in api["lots"]} | {lot["parent_id"] for lot in api["lots"] if lot["parent_id"]}
            for lot_id in sorted(lot_ids):
                res = client.get(f"/api/lots/{lot_id}")
                if res.status_code == 200:
                    api[f"lots/{lot_id}"] = res.json()

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                               "api": api}, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
