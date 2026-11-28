# Changelog

## 1.0.0

First release.

- Live demo on GitHub Pages, built from a static snapshot of the API (`python -m app.export_demo`).
- Dockerfile, tests for the ingest and release endpoints and API key, and full documentation.
- Process flow map (steps coloured by yield, route of the selected lot) and a 24-hour alerts panel.
- Bilingual (EN/ID) dashboard: summary, lot table with search, lot genealogy with yield chart, yield by
  step with trend, and defect Pareto.
- REST API: lots with search, full lot genealogy, yield per step and machine, defect Pareto, summary,
  alerts and a track-out ingest endpoint (`/docs` for details).
- Production simulator with drift days, machine excursions, holds and lot splits, and SQLite storage
  (`python -m app.simulator --hours 72`).
- Project scaffold, the 8-step assembly-and-test flow with machines, defect codes and yield targets, and the step record data model.
