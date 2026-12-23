# Handoff
M2 is complete. Run the README commands first, then reproduce the three walkthroughs in docs/DEMO.md before changing code.

## Where things are
- materials.py: plan() checks and allocates. It knows nothing about dates.
- engine.py: simulate(imported=..., materials=True) combines dates and allocations. apply_materials() swaps order links for allocations, and evidence() lists source values.
- importer.py: read_row and cross_check hold the row rules. preview() adds the effect on deliveries.
- inbound and stock: fixtures kept as exact bytes. Keep data as the golden regression case.
- tests/golden: M0 responses captured before M1. Do not regenerate them.

Any change to inbound, data, stock or importer output changes inbound/replay.json. The replay test then fails on purpose. Review the difference before updating that file.

## Next: M3 recovery comparison
Compare at least two options, such as waiting, expediting PO-71 and clearing or buying four bearings for the bench. Show cost, days recovered, constraints and why an option is infeasible. Costs need a new fictional fixture. Reuse simulate() for every option, and never let an option bypass the QA hold or a revision check. Write the failing tests first.

Keep the dependency-free start path. The UI still assumes a fixed horizon start and one hold.
