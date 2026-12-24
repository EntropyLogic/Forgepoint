# Decisions
- Start with Python graphlib. It handles precedence without an external graph server. Revisit when graph queries exceed simple traversal.
- Treat all timestamps as day boundaries. Elapsed days include weekends. Shift calendars must arrive before manufacturing use.
- Differentiate unknown from late. QA supplies no release estimate, so a blocked path has no forecast.
- Start with a simulated interface to Witness. A real connector would require a trust contract and separate approval.
- Keep scenarios ephemeral. Reset removes overrides. Production persistence requires identity and audit history.
- Prefer source-backed calculations over generated answers. A later model may summarize verified output and cite row IDs. It cannot change state.

## M1
- Quarantine every row in a conflict. File order and recency are not evidence of which value is right.
- Declare one date format per file. 06/01/2027 is valid both ways, so inference would be a guess.
- Never fall back to the curated ETA when an import has no accepted receipt. The date is unknown.
- Accept one receipt per order. Split deliveries need quantities, which arrive in M2.
- Accept a valid row even when a quarantined row may concern the same order, and show that row beside it.
- Require the import preview before imported dates can be used. The browser enforces the visit and the API enforces the snapshot ID.
- Add evidence, blockers, inbound and snapshot to the scenario response. All M0 fields and values are unchanged and pinned in tests/golden.

## M2
- Keep the material check optional. M0 stays a fixed regression case, and the two answers can be compared.
- Never convert units. A box of bearings is unusable until someone records a pack size.
- Compare every quantity with one required revision per part. Effectivity and interchangeable revisions are out of scope.
- Let a lower-priority demand keep a partial allocation. It shows what is missing, but that stock is not offered to anyone else.
- Use decimals, not floats, so 0.1 M plus 0.2 M equals 0.3 M.
- Keep one receipt per order. Split deliveries need a date for each part of an allocation. MULTIPLE_RECEIPTS stays until then.
- Check the Host header on the local server, following a security review of the M1 commit.

## M3
- Compare options with facts and let the planner choose. The app names the lowest cost that meets every promise, and has no hidden score.
- Take an option whole. A half-possible option would show a cost and result nobody can buy.
- Keep the QA hold and lot status out of reach. No action type can release either.
- Never turn an unknown date into days saved. There is no honest number for it.
- Dedicate a purchase to one demand, so buying for the bench cannot be taken by a higher priority.
- Defer OR-Tools. A short list of explicit options does not need a solver.

## M4
- Use FastAPI and PostgreSQL, and keep the plain HTML page. Next.js and React Flow would add a build step without a current need.
- Keep app.py free of dependencies, so the demo always starts.
- Write migrations as plain SQL with a small runner. There is no ORM, so Alembic would bring SQLAlchemy for little gain.
- Store input files with each snapshot. A hash alone could prove a mismatch but could not reproduce a result.
- Make saved scenarios append-only. There are no users yet, so nobody could be held to account for an edit or deletion.
- Recompute on the server when saving. A result sent by the browser is never trusted.
- Open one database connection per request. A pool can wait until there is more than one user.

## M5
- Use Ed25519 through the cryptography package. Python has no signature support of its own, and hand-written cryptography is not acceptable.
- Sign exact bytes instead of re-serialized JSON, so no canonical form has to be agreed.
- Hold when signed evidence is doubtful. A false hold costs time, while a false release could ship a bad weld.
- Give unverified messages no effect at all. Otherwise anyone could stop the line with a forged file.
- Treat a revoked key as never valid. Its own dates cannot be trusted after a compromise, so releases it signed stop counting.
- Keep the simulated hold and the unsigned M0 sample. They are labeled as simulated and cannot be combined with signed events.
- Commit the fixture generator with key seeds that are plainly public. They protect nothing and make the fixtures reproducible.

## M6
- Build the brief from templates. A language model could misstate a date, and remote AI is ruled out by AGENTS.md.
- State the lowest cost that meets every promise, but recommend nothing. The owner and decision stay blank.
- Hold every weld that an unplaced signed rejection could mean. This follows the M5 rule and corrects the first version.
- Publish benchmark results with the machine, command and worst case. Generated factories show scaling, not plant performance.
- Lock packages by hash in requirements.txt and list direct ones in requirements.in.

## Identity
- Follow brand/Usage.md: petrol navigation, one lime primary action per view, white tables on paper, and a symbol beside every delivery state.
- Bundle Geist and Geist Mono. The kit leaves them out, but local copies keep the page the same offline and on every computer.
- Repeat the kit's CSS values in index.html, so it stays one file. A test compares the two.
- Keep full ISO dates in tables, where the brand sheet shows short ones. The year stays visible and matches the source files.
