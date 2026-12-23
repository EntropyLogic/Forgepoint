# Handoff
M3 is complete. Run the README commands first, then reproduce the four walkthroughs in docs/DEMO.md before changing code.

## Where things are
- recovery.py: read_options() validates the files, compare() runs each option and problems() explains why one is not possible.
- materials.py: plan() checks and allocates. Recovery purchases and claims enter through its last two arguments. It knows nothing about dates.
- engine.py: simulate(imported=..., materials=True, recovery=...) combines dates, allocations and actions. arrival() applies delay and expedite. evidence() lists source values.
- importer.py: read_row and cross_check hold the row rules. preview() adds the effect on deliveries.
- inbound, stock and recovery: fixtures kept as exact bytes. Keep data as the golden regression case.
- tests/golden: M0 responses captured before M1. Do not regenerate them.

Any change to inbound, data, stock or importer output changes inbound/replay.json. The replay test then fails on purpose. Review the difference before updating that file.

## Next: M4 persistent scenarios and planner workspace
The roadmap calls for a versioned API, PostgreSQL migrations, scenario diff, a readable graph and a keyboard-accessible table. This is the first gate that needs dependencies and a database, so agree the stack with the owner before starting. A saved scenario needs the import, stock and recovery digests, the ordered overrides and an engine version. The code does not have an engine version yet.

The UI still assumes a fixed horizon start and one hold.
