# Handoff
M5 is complete. Run the README commands first, including the optional service, then reproduce the walkthroughs in docs/DEMO.md before changing code.

## Where things are
- scenario.py: read_files(), run() and diff(). Pure Python with no database code.
- service/api.py: routes and request checks. service/db.py: migrations and storage. Add a new numbered file under service/migrations and never edit an applied one.
- witness.py: assess() reads the files, evaluate() judges them. tests/witness_fixtures.py builds the signed events.
- app.py: answer() serves the shared routes for both servers.
- engine.py: find_holds() turns simulated or signed holds into blockers.
- inbound, stock and recovery: fixtures kept as exact bytes. Keep data as the golden regression case.
- tests/golden: M0 responses captured before M1. Do not regenerate them.

Any change to inbound, data, stock or importer output changes inbound/replay.json. The replay test then fails on purpose. Review the difference before updating that file. Raise VERSION in scenario.py when results change on purpose.

Witness fixtures must match their generator. After changing tests/witness_fixtures.py, run `.venv/bin/python tests/witness_fixtures.py` and review the difference. A release rule may only get stricter without the owner's agreement.

## Next: M6 Portfolio release
Reproducible install, a benchmark report, a walkthrough, an architecture review and an optional grounded briefing. Measure before stating any speed, and record the machine and commands. Do not claim real plant impact. AGENTS.md rules out remote AI dependencies, so a briefing must be built from engine output or left out.
