# Architecture
## Running slice
The browser calls GET /api/scenario?po=PO-71&delay=14&hold=0. Defaults match the example. Delay is an integer from 0 to 60. Hold is 0 or 1. Invalid inputs return HTTP 400. The response contains scenario inputs, fixture event and nodes in a valid precedence order. Dates are ISO calendar dates. Null forecast means blocked. A null late value on a normal operation means no due date applies.

Every request copies the input files once and works from that copy. Build a directed acyclic graph from dependencies.csv. Each edge means finish-to-start. Receipt availability equals the later of the planning start and simulated ETA. Tasks begin when all parents have finished. Finish equals start plus duration in elapsed calendar days. Zero-day nodes represent delivery. A task with no parents begins January 4, 2027.

Run the graph twice. Slip equals forecast minus baseline. Late days equal max(0, forecast minus due date). A hold propagates an unknown finish. The displayed path selects the first latest-finishing predecessor in CSV order on ties. Other direct dependencies remain visible as source references. The path is one explanation, not a complete critical-path analysis. Traversal is linear in nodes plus edges before copying paths. Long chains can make path storage quadratic.

## Not built
The first plan included Next.js, React Flow, caching, a capacity solver and local AI summaries. None was needed for v1. Capacity would need work calendars and an objective first, and would have to show infeasible and timed-out states. docs/REVIEW.md lists what a pilot would need.

## Supplier import (M1)
GET /api/import returns a preview and accepts no parameters. Nothing is written. Adding snapshot=ID to /api/scenario uses the accepted rows, and returns HTTP 409 if any input no longer matches the ID. A mapping file error returns HTTP 500 and stops the whole import.

The manifest lists each file with its column names, one date format and one unit and the columns kept but not used. Suppliers and orders resolve through exact IDs, names or aliases.csv. Matching ignores case, spacing and punctuation. Two possible targets quarantine the row.

| Code | Meaning |
|---|---|
| ROW_SHAPE, CELL_TOO_LONG, MISSING_VALUE | The row cannot be read safely |
| UNKNOWN_SUPPLIER, MISSING_LINK | No known supplier or order matches |
| AMBIGUOUS_ALIAS | One value has several targets |
| LINK_MISMATCH | The order belongs to another supplier |
| BAD_DATE, DATE_OUT_OF_RANGE | Not a date in the declared format, or outside the manifest window |
| BAD_QUANTITY, OVER_ORDERED | Not a positive number, or more than the order line |
| UNIT_MISMATCH | The file counts in a different unit from the order line |
| DUPLICATE_ID | A repeat with the same values. The first row stays |
| CONFLICTING_DUPLICATE | One ID with different values. No row stays |
| MULTIPLE_RECEIPTS | Several record IDs for one order. No row stays |

A record ID is SUPPLIER:KEY. Every row keeps its file, physical line, untouched cells, and the rule and mapping row behind each normalized value. A byte-identical resend is ignored as a file.

The snapshot ID hashes importer version, mapping files, raw files and data files. The digest hashes the full result. In an import scenario the accepted rows replace all curated ETAs, so an order without one has an unknown date, as does its downstream work. Baseline then means imported dates with no delay or hold. Each node carries evidence, the source values behind its forecast or the reasons it has none.

## Material check (M2)
Adding materials=1 to /api/scenario checks quantities. Without it, the M0 assumption of enough material still applies and M0 results are unchanged.

materials.py reads the stock directory and allocates in this order:
1. Reject any lot, order line or demand with an unknown part, a missing or wrong revision, a different unit, a bad quantity, a duplicate ID or a status other than Available.
2. Fill valid reservations. If reservations on one source, or for one demand, total too much, all of them are rejected. A usable source named by a rejected reservation is withheld from everyone.
3. Fill remaining demands by priority. Priorities must be unique. Lots are used before orders, each in file order.

Allocation does not depend on dates, so a delay never changes who gets material. Order links to an operation are replaced by the orders that actually supply it. Shelf stock is ready at the planning start. An operation needs its full quantity, so a partly filled demand has no date and its status is Short. The status order is Held, Short, Unknown, and every blocker is listed.

With an import, the accepted supplier quantity replaces the ordered quantity. An order without an accepted receipt keeps its ordered quantity but has no date. The import snapshot covers the stock files. The response also includes a separate stock digest.

## Recovery comparison (M3)
GET /api/recovery takes po, delay, hold and snapshot, like the scenario route. The material check is always on. Each option is a full engine run with extra inputs, compared with waiting in the same scenario.

| Action | Effect |
|---|---|
| Expedite | Pulls one order in by up to a number of days, never before its earliest date |
| Purchase | Adds supply with its own arrival date, dedicated to one demand |
| Transfer | Claims an existing lot for one demand |

Purchases and transfers pass through the same unit, revision, availability and reservation checks as everything else. If any action in an option fails, the whole option is not possible and shows reasons and no dates. NO_GAIN means an expedite would not bring the order forward. NO_DATE means the order has no accepted arrival date. A malformed option file stops the comparison with HTTP 500.

Late days avoided are counted per delivery, against waiting, and only when both dates are known. A delivery that gains a date is marked separately. The lowest-cost result considers only options, including waiting, where every delivery has a date and none is late. Ties are all listed. The response carries digests for the import, stock and recovery files.

## Saved scenarios (M4)
There are two ways to run the same dashboard. app.py uses only the standard library and saves nothing. python -m service adds a versioned API and PostgreSQL. The service calls app.answer() for the older routes, so both give identical responses. The page asks /api/v1/status whether saving is available.

| Route under /api/v1 | Purpose |
|---|---|
| GET status | Whether saving works, and the engine version |
| POST scenarios | Compute and save. The client sends inputs, never results |
| GET scenarios, GET scenarios/{id} | Newest first, up to 100, or one in full |
| GET scenarios/{id}/replay | Recompute from the stored files. Saves nothing |
| GET scenarios/{left}/diff/{right} | Inputs, files, dates and states that differ |
| GET openapi.json | Machine-readable contract |

A saved scenario is snapshot, inputs and engine version, plus the result and its hash. The snapshot stores the exact bytes of every input file, once per distinct content. A save reads the files once, then computes from that copy in a temporary folder, so the stored files are the ones used. Replay therefore works after the working files change, and lists which ones did.

The engine version is a label plus a hash of the calculation code, read when the process starts. Replay uses the current code and says when the version differs. Old code is not stored, so a changed result shows a difference but not its cause.

Migrations are numbered SQL files, applied in one transaction under a lock. Each file's hash is recorded, and an edited or unknown migration is refused. The service will not start with migrations pending. Triggers refuse updates, deletes and truncation on all four scenario tables.

The dependency graph is drawn in the browser from engine output. The browser decides positions only. The trace table carries the same information for keyboard and screen reader use.

## Signed QA events (M5)
witness.py reads three things. trust.json is the roster of pinned public keys and what each may sign. packages.csv maps a weld to its package revision and operation. events holds signed events in the order they arrived.

Each event is an envelope with a payload, a key ID and an Ed25519 signature over a fixed prefix plus the exact payload bytes. The signature is checked before the payload is parsed, and an unverified payload is never displayed.

| Step | Quarantine reasons |
|---|---|
| Envelope and signature | MALFORMED, UNKNOWN_KEY, BAD_SIGNATURE |
| Fields | BAD_PAYLOAD |
| Signer | SIGNER_MISMATCH, KEY_REVOKED, KEY_EXPIRED, NOT_AUTHORIZED |
| Mapping | UNKNOWN_WELD, REVISION_MISMATCH |
| Order | CONFLICT, MISSING_PRIOR, BROKEN_CHAIN, BAD_LINK |

Events for one weld form a chain: each has a position and names the hash of the one before. A release must name an open rejection on the same weld. An exact copy signed by the same key is marked REPLAY and not counted again. Two different events with the same ID or position are both quarantined. The whole set is judged together, so arrival order cannot change which welds are held.

| Evidence | Effect |
|---|---|
| Accepted rejection | Hold until its own release is accepted |
| Accepted, linked release | Clears that one rejection |
| Quarantined release | Clears nothing |
| Signed rejection with a problem, or a broken or conflicting chain | Hold for review |
| Signed rejection or unreadable event that names no known weld | Hold every weld in its package, or every mapped weld if the package is unknown |
| Anything without a valid trusted signature | Nothing |

The engine receives finished holds and treats them like any other blocker, so recovery options cannot buy past them. A scenario stores how many events had arrived, along with the roster, mapping and event files.

## Briefing (M6)
GET /api/briefing takes po, delay, hold, snapshot and witness, with the material check always on. briefing.py turns engine and recovery output into fixed sentences with source references. It makes no forecast of its own and uses no AI. The only figures it works out are the days between a forecast and its due date, and counts of listed items. Tests check that every date in a brief appears in the engine output or input files. Labels from data files are escaped in the Markdown.
