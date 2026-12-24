# Handoff
M6 is complete, and so is the v1 roadmap. Run the README commands first, including the optional service, then reproduce the walkthroughs in docs/DEMO.md before changing code.

## Where things are
- scenario.py: read_files(), run() and diff(). Pure Python with no database code.
- service/api.py: routes and request checks. service/db.py: migrations and storage. Add a new numbered file under service/migrations and never edit an applied one.
- witness.py: assess() reads the files, evaluate() judges them. tests/witness_fixtures.py builds the signed events.
- briefing.py: write() holds every sentence, build() gathers the inputs.
- app.py: answer() serves the shared routes for both servers.
- engine.py: find_holds() turns simulated or signed holds into blockers.
- inbound, stock and recovery: fixtures kept as exact bytes. Keep data as the golden regression case.
- brand: identity kit. index.html repeats the values in brand/forgepoint.css and the logo, and tests/test_brand.py fails if they drift. app.py serves only the files in ASSETS.
- docs/media: README video and screenshots. Recapture them when the interface changes.
- tests/golden: M0 responses captured before M1. Do not regenerate them.

Any change to inbound, data, stock or importer output changes inbound/replay.json. The replay test then fails on purpose. Review the difference before updating that file. Raise VERSION in scenario.py when results change on purpose.

Witness fixtures must match their generator. After changing tests/witness_fixtures.py, run `.venv/bin/python tests/witness_fixtures.py` and review the difference. A release rule may only get stricter without the owner's agreement.

After changing requirements.in, run the command inside it, then repeat both clean installs. After changing engine speed, rerun benchmark.py and replace the generated part of docs/BENCHMARK.md.

## Next
No milestone is open. Agree the next goal with the owner before building. docs/REVIEW.md lists the accepted limits and what a pilot would need. Shared equipment with shift calendars is the largest gap in the model.
