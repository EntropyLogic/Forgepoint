# Product requirements • Forgepoint v1

## Decision
At morning standup a planner has a supplier delay, a quality hold and a delivery promise. Within a minute they should be able to identify affected commitments, explain the driver and name work that can proceed. Procurement needs the source PO. QA needs traceability to the hold. A supervisor needs a defensible sequence of next steps.

## Primary journey
1. Load a versioned fictional snapshot from procurement, production, inventory and QA. Report reconciled rows, rejected rows and ambiguous matches. Retain raw values. M0 begins with curated files.
2. Select a supplier receipt and shift the ETA. Preserve the baseline. Show original finish, new finish, promised date and days late. Expand a result to follow dependencies back to the source.
3. Add a QA hold. Suppress downstream dates until release is known. Never let a cheaper supply option bypass inspection.
4. Compare waiting, expediting and using qualified alternate stock. Show recovered days, incremental cost and remaining blockers. A planner can save a scenario, never execute a purchase.
5. Export a decision brief with snapshot ID, assumptions, scenario inputs, decision owner, evidence and unresolved uncertainties. Allow another planner to reproduce the result.

## Data relationships
Supplier → purchase order line → part revision → reserved demand → operation → assembly → delivery. A work package connects inspections to operations. Separate promised dates from calculated dates. Store quantities with units. Inventory is available only after reservations, holds and revision checks.

## Acceptance
- Reproduce all M0 dates in DEMO.md. Preserve the prior snapshot after reset or failed import.
- Every changed commitment has a navigable causal path and every normalized input has a source reference.
- Duplicate feeds cannot create inventory. Never allocate the same unit twice. Unknown revisions require review.
- A new rejection blocks descendants. Only an authorized linked release clears the corresponding hold.
- Deterministic results must match with AI disabled. Include a small benchmark harness and raw environment details before making latency claims.

Out of scope for v1 are autonomous dispatch, live enterprise writeback, real controlled information, defense system design and compliance claims.
