# Handoff
M4 is complete. Run the README commands first, including the optional service, then reproduce the walkthroughs in docs/DEMO.md before changing code.

## Where things are
- scenario.py: read_files(), run() and diff(). Pure Python with no database code.
- service/api.py: routes and request checks. service/db.py: migrations and storage. Add a new numbered file under service/migrations and never edit an applied one.
- app.py: answer() serves the shared routes for both servers.
- recovery.py, materials.py, engine.py and importer.py: unchanged since M3.
- inbound, stock and recovery: fixtures kept as exact bytes. Keep data as the golden regression case.
- tests/golden: M0 responses captured before M1. Do not regenerate them.

Any change to inbound, data, stock or importer output changes inbound/replay.json. The replay test then fails on purpose. Review the difference before updating that file. Raise VERSION in scenario.py when results change on purpose.

## Next: M5 Witness adapter
Use synthetic signed fixtures only. Read the Witness boundary in docs/SECURITY.md first. The gate needs pinned trust, duplicate replay, quarantine of conflicting events, and a hold that only an authorized linked release can clear. Python has no signature support in its standard library, so agree the signing scheme and package with the owner. An unsigned, missing or unverified event must never release a hold. Write those tests first.

The UI still assumes a fixed horizon start and one hold. M5 will need to change the second.
