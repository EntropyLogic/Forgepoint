# Project state • M5 complete
Python standard library and plain HTML/JS. M0 is unchanged: three inbound orders, seven operations, three commitments and a synthetic QA hold. M1 adds a read-only import of five messy synthetic supplier files with aliases, record IDs, lineage, quarantine reasons, a preview and replay. M2 adds an optional material check with stock lots, demands, reservations, units and revisions. M3 compares recovery options by fictional cost and effect on each delivery. M4 adds an optional FastAPI and PostgreSQL service with saved scenarios, replay and diff, plus a dependency graph. M5 adds synthetic signed QA events, checked against pinned keys, that place and clear holds.

Without the material check the model assumes all material within a PO is sufficient for every dependent task. Capacity, real identity, authentication, actual Witness verification and AI are absent. Dates are deterministic fixture outputs, never measured results.

Next gate is M6. Append date, revision, environment, tests, results and limitations here after each change.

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
Revision: importer m2.1, snapshot ee074edc525f6e10, committed as 0164a56.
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

### 2026-12-23 • M3
Revision: committed as eb964c2. Importer output and replay record are unchanged.
Environment: macOS (Darwin 25.5.0), Python 3.14.8.

| Check | Result |
|---|---|
| python3 -m unittest discover -s tests -v | 85 passed (8 M0, 40 import and API, 21 material, 16 recovery) |
| python3 importer.py --verify | REPLAY MATCHES |
| M0 golden responses, data files and original tests | Unchanged |
| Browser at 1280x900 and 375x812 | Recovery view usable, no page-level horizontal overflow |
| Browser flows: delay, QA hold, unreviewed and reviewed import | Behaved as designed |

Limitations
- Options are a fixed list in CSV files. The app does not search for combinations or let a planner build one.
- Costs are invented and in one currency. There is no cost for a late delivery, so waiting always shows as $0.
- An option cannot be saved, applied to the schedule view or exported. That is M4.

### 2026-12-23 • M4
Revision: engine m4.0, committed as 29e1251.
Environment: macOS (Darwin 25.5.0), Python 3.11.15 with the pinned packages, Python 3.14.8 without them, PostgreSQL 16.13.

| Check | Result |
|---|---|
| Full suite with PostgreSQL required, Python 3.11 | 110 passed (8 M0, 40 import and API, 21 material, 16 recovery, 10 scenario, 15 service) |
| Suite without packages, Python 3.14 | 95 passed, service tests skipped |
| importer.py --verify | REPLAY MATCHES |
| M0 golden responses, data files and original tests | Unchanged |
| Browser at 1280x900 and 375x812 | Save, diff, replay and graph usable, no page-level horizontal overflow |
| Keyboard | Saved a scenario, changed the traced delivery and opened table rows |
| Database dropped while running | Saving returns HTTP 503 with a message, the schedule still works |

The 85 tests from M3 also pass on Python 3.11, which closes the gap noted under M1.

Limitations
- There is no sign-in and no separate facility or role. Everyone using the computer shares one list.
- Saved scenarios cannot be deleted in the app, by design. Dropping the database is the only way to clear them.
- The list shows the newest 50 and has no search.
- Concurrent saves were not load tested, and no speed was measured.
- The test client prints a deprecation warning about httpx. It does not affect the service.
- No screen reader was tried.

### 2026-12-23 • M5
Revision: engine m5.0, on top of commit 29e1251.
Environment: as for M4, plus cryptography 51.0.1.

| Check | Result |
|---|---|
| Full suite with packages and PostgreSQL required, Python 3.11 | 136 passed (110 from M4, 25 signed event, 1 service) |
| Suite without packages, Python 3.14 | 120 run: 96 passed, 24 signed event tests and the service module skipped |
| importer.py --verify | REPLAY MATCHES |
| M0 golden responses, data files and original tests | Unchanged |
| Browser at 1280x900 and 375x812 | Quality, schedule, recovery, save and diff usable with signed events, no page-level horizontal overflow |
| app.py without packages | Quality tab and Signed events choice are hidden |

The browser check found that the event slider started at 0, so Signed events applied no holds. Fixed and rechecked: it now starts with every received event.

Limitations
- Events are files in a folder. There is no receiver, and no connection to a real Witness system.
- If the newest events never arrive, nothing shows that they are missing.
- Signing times are the signer's own claim.
- A signed rejection for a weld that is not in packages.csv cannot hold an operation. The Quality view reports it for review.
- A review hold clears only when the event files are corrected. There is no resolution step in the app.
- The cryptography has not been reviewed independently.
