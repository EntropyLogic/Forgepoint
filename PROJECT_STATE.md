# Project state • M1 complete
Python standard library and plain HTML/JS. M0 is unchanged: three inbound orders, seven operations, three commitments and a synthetic QA hold. M1 adds a read-only import of five messy synthetic supplier files with aliases, record IDs, lineage, quarantine reasons, a preview and replay.

The model assumes all material within a PO is sufficient for every dependent task. Capacity, quantity allocation, real identity, persistent storage, authentication, actual Witness verification and AI are absent. Dates are deterministic fixture outputs, never measured results.

Next gate is M2. Append date, revision, environment, tests, results and limitations here after each change.

## Log
### M0 starter
Eight engine tests passed in the authoring environment. Local HTTP checks covered the dashboard and a hold request. No visual browser QA or real plant trial.

### 2026-12-23 • M1
Revision: importer m1.1, snapshot d73203819b6f5753. The folder is not a git repository, so there is no commit ID.
Environment: macOS (Darwin 25.5.0), Python 3.14.8. Python 3.11 was not tested.

| Check | Result |
|---|---|
| python3 -m unittest discover -s tests -v, before editing | 8 passed |
| python3 -m unittest discover -s tests -v, after M1 | 43 passed (8 original, 35 new) |
| python3 importer.py --verify | REPLAY MATCHES |
| M0 responses for delay 0, 5, 14 and hold against pre-edit captures | Same dates and fields, plus the added fields |
| Browser at 1280x900 and 375x812 | Both views usable, no page-level horizontal overflow |
| Browser flows: unreviewed import, reviewed import, stale snapshot, return to curated | Behaved as designed. The stale case used an altered ID in the page |

Limitations
- The browser checks were manual. There are no automated UI tests, and no screen reader or second browser was tried.
- On a phone the dependency table still scrolls sideways inside its own box.
- A row with the wrong number of cells is quarantined, but its order and record ID are not read, so it is not listed against an order.
- Supplier revisions are not modeled. A corrected ETA under the same record ID conflicts until the old row is removed.
- There is no upload or in-app correction. Fix the fixture or alias table and reload.
- The UI still assumes a fixed horizon start and one hold.
