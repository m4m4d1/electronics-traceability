# Electronics Assembly Traceability System

**Sistem Ketertelusuran Perakitan Elektronik** for chip assembly-and-test lines.

Traces production lots through the back-end steps of a semiconductor assembly-and-test plant in
Batam: which machine, shift and operator handled each lot, how many units went in and out, which
defects were rejected, and how lots were split. It computes yield per step and overall, a defect
Pareto, and raises alerts when a step falls below its yield target or a lot is put on hold.

> Week 5 of Nusantara Intel: one new open-source
> information system for Indonesia every week, built in public one step per day.

## The line

A fictional plant, *PT Batam Semikon Presisi*, in the Batamindo Industrial Park at Muka Kuning,
Batam. Eight steps for QFN/DFN packages, each with its own machines:

| # | Step | Machines | Yield target | Hold limit |
|---|------|----------|--------------|------------|
| 1 | Incoming wafer inspection | IQC-01..02 | 99.6 % | 98.5 % |
| 2 | Backgrind & wafer saw | SAW-01..03 | 99.2 % | 97.8 % |
| 3 | Die attach | DA-01..03 | 99.4 % | 98.0 % |
| 4 | Wire bond | WB-01..04 | 99.0 % | 97.5 % |
| 5 | Mold & cure | MLD-01..02 | 99.5 % | 98.3 % |
| 6 | Laser mark & singulation | MKS-01..02 | 99.6 % | 98.6 % |
| 7 | Final test | FT-01..04 | 97.5 % | 94.0 % |
| 8 | Visual inspection & tape-and-reel | PK-01..02 | 99.8 % | 99.0 % |

Targets and hold limits are typical values for a mature line, not a published standard: set your
own from the product control plan. Every rejected unit carries a defect code owned by its step
(26 codes, from wafer chipping to open/short at test).

## Roadmap this week

- [x] Mon: scaffold, process flow and data model
- [ ] Tue: production simulator and storage
- [ ] Wed: REST API, yield, genealogy and alerts
- [ ] Thu: dashboard
- [ ] Fri: process flow map and alerts panel
- [ ] Sat: Docker, tests and documentation
- [ ] Sun: live demo and v1.0 release

## License

MIT
