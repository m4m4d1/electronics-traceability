# Electronics Assembly Traceability System

**Sistem Ketertelusuran Perakitan Elektronik** for chip assembly-and-test lines.

Traces production lots through the back-end steps of a semiconductor assembly-and-test plant in
Batam: which machine, shift and operator handled each lot, how many units went in and out, which
defects were rejected, and how lots were split. It computes yield per step and overall, a defect
Pareto, and raises alerts when a step falls below its yield target or a lot is put on hold.

> Week 5 of Nusantara Intel: one new open-source
> information system for Indonesia every week, built in public one step per day.

**Live demo:** https://m4m4d1.github.io/electronics-traceability/ (simulated data)

## Features

- **Lot genealogy**: every step a lot passed, with machine, shift, operator, track-out time,
  units in and out, rejects per defect code, holds, and the parent and child lots of a split.
  A child lot carries its parent's history, so a reel can be traced back to its wafer lot.
- **Yield per step and per machine**, with the rolled throughput yield of the whole line.
- **Defect Pareto** for the whole line or one step.
- **Lot search** by ID (or parent ID) and filter by status.
- **Alerts** when a step's 24-hour yield drops below target (naming the worst machine and top
  defect), and when a lot is put on hold because its yield at a step fell under the hold limit.
- **Bilingual dashboard** (English / Bahasa Indonesia): summary, lot table and genealogy, yield
  by step with trend, Pareto chart, a process flow map coloured by yield, and alerts.
- **REST API** with interactive docs at `/docs`, including endpoints for track-outs from an MES
  and for releasing a lot from hold.
- **Simulator** with drift days, short machine excursions, holds and lot splits, so the system
  runs out of the box.

## Run it

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open http://localhost:8000 for the dashboard and http://localhost:8000/docs for the API.
On first start the database is filled with 72 hours of simulated production (a new lot every 45
minutes), and the simulator keeps moving lots forward every minute.

With Docker:

```bash
docker build -t electronics-traceability .
docker run -p 8000:8000 -v tr-data:/data electronics-traceability
```

## Configuration

| Variable | Default | Meaning |
|----------|---------|---------|
| `TR_DB` | `data/trace.db` | SQLite database file |
| `TR_SIMULATE` | `1` | `0` turns the simulator off (use with a real MES feed) |
| `TR_SIM_INTERVAL` | `60` | Seconds between simulator updates |
| `TR_API_KEY` | not set | If set, `POST` endpoints need the header `X-API-Key` |

Steps, machines, defect codes, products, yield targets and hold limits live in `app/config.py`.

## API

| Method | Path | Returns |
|--------|------|---------|
| GET | `/api/lots?hours=72&status=&step=&q=` | Lots released in the window plus all open lots; `q` searches IDs |
| GET | `/api/lots/{id}` | Full genealogy of one lot |
| GET | `/api/steps?hours=24` | Yield per step and machine, top defect, lots waiting and on hold |
| GET | `/api/steps/{step}/history?hours=72&bucket=6` | Yield of one step in time bins |
| GET | `/api/defects?hours=24&step=` | Defect Pareto |
| GET | `/api/summary` | Lots in process, on hold and packed, rolled yield, worst step |
| GET | `/api/alerts?hours=24` | Steps below target and lots put on hold |
| GET | `/api/meta` | Steps, machines, defect codes, products and colour bands |
| POST | `/api/records` | Store a track-out; starts a new lot if `product` is given |
| POST | `/api/lots/{id}/release` | Release a lot from hold |

Send a track-out from a station:

```bash
curl -X POST http://localhost:8000/api/records \
  -H "Content-Type: application/json" \
  -d '{"lot_id": "BT261030-07", "product": "BSP-MC48", "step": "incoming", "machine": "IQC-02",
       "operator": "B-04", "qty_in": 9800, "qty_out": 9771, "rejects": {"SCR": 18, "WCR": 11}}'
```

The record is rejected (422) when the machine does not run that step, a defect code belongs to
another step, or the rejects do not add up to `qty_in - qty_out`.

## How yield is measured

| Measure | Formula |
|---------|---------|
| Step yield | good units out / units in, per step (first pass) |
| Machine yield | the same, for the lots one machine ran |
| Rolled throughput yield (RTY) | product of the step yields: the chance a unit passes every step first time |
| Lot yield | product of the step yields of the steps the lot (and its parents) passed |

| Step | Target | Hold limit |
|------|--------|------------|
| Incoming wafer inspection | 99.6 % | 98.5 % |
| Backgrind & wafer saw | 99.2 % | 97.8 % |
| Die attach | 99.4 % | 98.0 % |
| Wire bond | 99.0 % | 97.5 % |
| Mold & cure | 99.5 % | 98.3 % |
| Laser mark & singulation | 99.6 % | 98.6 % |
| Final test | 97.5 % | 94.0 % |
| Visual inspection & tape-and-reel | 99.8 % | 99.0 % |

Colours: green when a step is on target, amber when it is below target, red when it is below the
hold limit. A lot whose yield at one step is below the hold limit is put on hold for engineering
disposition and continues only after it is released.

## Tests

```bash
pytest -q
```

## Notes

The plant, products and every number are simulated; Batamindo Industrial Park is a real place but
*PT Batam Semikon Presisi* is not a real company. Yield targets and hold limits are typical values
for a mature QFN/DFN line, not a published standard: set your own from the product control plan.
Defect categories follow common practice (JEDEC JESD22-B101 external visual, MIL-STD-883 method
2011 bond pull); verify them against your customer specifications before official use.

## Built this week

- [x] Mon: scaffold, process flow and data model
- [x] Tue: production simulator and storage
- [x] Wed: REST API, yield, genealogy and alerts
- [x] Thu: dashboard
- [x] Fri: process flow map and alerts panel
- [x] Sat: Docker, tests and documentation
- [x] Sun: live demo and v1.0 release

## License

MIT
