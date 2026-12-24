![Forgepoint: manufacturing disruption analysis](docs/media/cover.png)

# Forgepoint
Manufacturing disruption analysis • independent portfolio prototype

**What can the floor keep building when a shipment slips and QA rejects a joint?** Run a fictional three-line factory locally. See how time propagates, inspect the source rows and distinguish an unknown release date from a late delivery.

[![Download the walkthrough video: the Schedule view with one shipment 14 days late](docs/media/01-schedule-impact.png)](docs/media/forgepoint-demo.mp4?raw=true)

**[Download the walkthrough video](docs/media/forgepoint-demo.mp4?raw=true)** (MP4, 10 MB, 2:21, captions, no sound). This is a working prototype on fictional data, not a production system.

| Trace the cause | Compare recovery options | Check signed quality events |
| --- | --- | --- |
| [![Dependency graph with the path from PO-71 to Line A highlighted](docs/media/02-dependency-graph.png)](docs/media/02-dependency-graph.png) | [![Recovery options with costs, including one refused for the wrong revision](docs/media/04-recovery-options.png)](docs/media/04-recovery-options.png) | [![Quality view with weld W-017 held and one event quarantined](docs/media/05-quality-evidence.png)](docs/media/05-quality-evidence.png) |

More screens: [import review](docs/media/03-import-review.png), [decision brief](docs/media/06-decision-brief.png) and [saved scenarios](docs/media/07-saved-scenarios.png).

## Start
Extract the ZIP, open the Forgepoint directory in VS Code and use a terminal there. Python 3.11+ is the recommended baseline. No pip install, API keys or Docker required.

    python3 app.py

Open http://127.0.0.1:8765 and stop with Ctrl+C. On Windows use py -3 instead of python3. Opening index.html directly won't start the API.

    python3 -m unittest discover -s tests -v
    python3 engine.py
    python3 importer.py
    python3 importer.py --verify
    python3 recovery.py

The second command prints the default scenario as JSON. The third prints the supplier import preview. The fourth replays the import and compares it with inbound/replay.json. The fifth prints the recovery comparison. python3 briefing.py prints a decision brief. See docs/DEMO.md for a five-minute tour and longer walkthroughs. For agent-assisted development paste BUILD_PROMPT.md into Claude Code or Codex.

## Saved scenarios and signed events (optional)
This version needs PostgreSQL running locally (tested with 16) and a few Python packages. The commands above keep working without either.

    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt
    createdb forgepoint
    .venv/bin/python -m service migrate
    .venv/bin/python -m service

Open http://127.0.0.1:8766. Set FORGEPOINT_DATABASE_URL to use a database other than postgresql://127.0.0.1/forgepoint.

    FORGEPOINT_REQUIRE_DB=1 .venv/bin/python -m unittest discover -s tests -v

This runs every test, including the database ones. They create and drop their own temporary database. Without the setting, they are skipped when PostgreSQL or the packages are missing.

## Benchmark
    .venv/bin/python benchmark.py

It takes about 15 seconds. docs/BENCHMARK.md holds the recorded results and the machine they came from.

## Map
- engine.py reads the data directory, validates links, schedules work and returns traces.
- importer.py checks the raw supplier CSVs, quarantines bad rows with reasons and records lineage. It writes nothing.
- materials.py allocates stock and inbound orders to operations and explains anything it cannot use.
- stock holds the fictional parts, lots, order lines, demands and reservations.
- recovery.py compares the options in the recovery directory by cost and effect on deliveries. Costs are fictional.
- scenario.py runs, replays and compares a scenario from an exact set of files.
- witness.py checks signed QA events and decides which operations are held.
- witness holds the synthetic trust roster, weld mapping and signed events.
- briefing.py writes a decision brief from engine output, with sources and no AI.
- benchmark.py times the demo and generated factories.
- service holds the FastAPI app, SQL migrations and PostgreSQL storage.
- inbound holds the messy fixtures, manifest, alias table and committed replay record. data stays the golden M0 plan.
- app.py serves the local dashboard with read-only scenario and import endpoints.
- index.html contains the whole planner workspace. No remote assets.
- brand holds the logos, colors, usage rules and the Geist fonts, which are under the SIL Open Font License (brand/fonts/OFL.txt).
- docs contains scope, tradeoffs, risks, roadmap, the tour, benchmark results and the architecture review.
- PROJECT_STATE.md distinguishes the running code from future work.

Synthetic fixtures only. The simulated Witness hold is hand-authored and unsigned. The signed Witness events use worthless public demo keys. This project is independent of all employers, manufacturers and government programs.
