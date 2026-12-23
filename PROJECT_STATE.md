# Project state • M2 complete
Python standard library and plain HTML/JS. M0 is unchanged: three inbound orders, seven operations, three commitments and a synthetic QA hold. M1 adds a read-only import of five messy synthetic supplier files with aliases, record IDs, lineage, quarantine reasons, a preview and replay. M2 adds an optional material check with stock lots, demands, reservations, units and revisions.

Without the material check the model assumes all material within a PO is sufficient for every dependent task. Capacity, real identity, persistent storage, authentication, actual Witness verification and AI are absent. Dates are deterministic fixture outputs, never measured results.

Next gate is M3. Append date, revision, environment, tests, results and limitations here after each change.

## Log
### M0 starter
Eight engine tests passed in the authoring environment. Local HTTP checks covered the dashboard and a hold request. No visual browser QA or real plant trial.

### 2026-12-23 • M1
Revision: importer m1.1, snapshot d73203819b6f5753. Committed as ab5c953.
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

### 2026-12-23 • M2
Revision: importer m2.1, snapshot ee074edc525f6e10, on top of commit ab5c953.
Environment: macOS (Darwin 25.5.0), Python 3.14.8.

| Check | Result |
|---|---|
| python3 -m unittest discover -s tests -v | 68 passed (8 M0, 39 import and API, 21 material) |
| python3 importer.py --verify | REPLAY MATCHES |
| M0 golden responses, data files and original tests | Unchanged |
| Browser at 1280x900 and 375x812 | Material check usable, no page-level horizontal overflow |
| Browser flows: curated and imported with the check on and off, reset | Behaved as designed |

Changed on purpose: the manifest now maps quantities and units, so inbound/replay.json was updated. The same 2 rows are accepted and 11 quarantined. One M1 test now expects five blank fields, not four. Requests with a foreign Host header get HTTP 421.

Limitations
- An operation cannot start on partial material, and a short demand still holds what it was given.
- There are no lot dates, expiry, scrap, substitutions, unit conversions or split deliveries.
- Stock and reservations are edited in the CSV files, not in the app.
- On a phone the material tables scroll sideways inside their own boxes.
