# Handoff
M1 is complete. Run the README commands first, then reproduce both walkthroughs in docs/DEMO.md before changing code.

## Where things are
- importer.py: run_import() builds the result and preview() adds the effect on deliveries. Row checks are in read_row, cross-row checks in cross_check.
- engine.py: simulate(imported=...) replaces curated ETAs. evidence() lists source values.
- inbound: raw files are exact bytes. .gitattributes stops line ending changes. Keep data as the golden regression case.
- tests/golden: M0 responses captured before M1. Do not regenerate them.

Any change to inbound, data or importer output changes inbound/replay.json. The replay test then fails on purpose. Review the difference before updating that file.

## Next: M2 quantities and reservations
Start with failing tests for two demands competing for the same stock, a unit mismatch and a revision mismatch. Quantity columns already exist in the raw files under different names and units (Qty, Pieces, length_m) and are listed as preserved in the manifest. Declare a unit for each file before using them. Revisit MULTIPLE_RECEIPTS then, since split deliveries become possible to model.

Keep the dependency-free start path. The UI still assumes a fixed horizon start and one hold.
