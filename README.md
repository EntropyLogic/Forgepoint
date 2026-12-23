# Forgepoint
Manufacturing disruption analysis • independent portfolio prototype

**What can the floor keep building when a shipment slips and QA rejects a joint?** Run a fictional three-line factory locally. See how time propagates, inspect the source rows and distinguish an unknown release date from a late delivery.

## Start
Extract the ZIP, open the Forgepoint directory in VS Code and use a terminal there. Python 3.11+ is the recommended baseline. No pip install, API keys or Docker required.

    python3 app.py

Open http://127.0.0.1:8765 and stop with Ctrl+C. On Windows use py -3 instead of python3. Opening index.html directly won't start the API.

    python3 -m unittest discover -s tests -v
    python3 engine.py
    python3 importer.py
    python3 importer.py --verify
    python3 recovery.py

The second command prints the default scenario as JSON. The third prints the supplier import preview. The fourth replays the import and compares it with inbound/replay.json. The fifth prints the recovery comparison. See docs/DEMO.md for the walkthrough. For agent-assisted development paste BUILD_PROMPT.md into Claude Code or Codex.

## Map
- engine.py reads the data directory, validates links, schedules work and returns traces.
- importer.py checks the raw supplier CSVs, quarantines bad rows with reasons and records lineage. It writes nothing.
- materials.py allocates stock and inbound orders to operations and explains anything it cannot use.
- stock holds the fictional parts, lots, order lines, demands and reservations.
- recovery.py compares the options in the recovery directory by cost and effect on deliveries. Costs are fictional.
- inbound holds the messy fixtures, manifest, alias table and committed replay record. data stays the golden M0 plan.
- app.py serves the local dashboard with read-only scenario and import endpoints.
- index.html contains the dependency table and timeline. No remote assets.
- docs contains scope, tradeoffs, risks, roadmap and tests.
- PROJECT_STATE.md distinguishes the running code from future work.

Synthetic fixtures only. The Witness event is a hand-authored simulation. This project is independent of all employers, manufacturers and government programs.
