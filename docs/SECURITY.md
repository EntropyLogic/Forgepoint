# Trust boundaries and data handling
The starter is a local, single-user simulation. No authentication, production encryption, managed keys, user isolation or enterprise logging is implemented. Use only fabricated data. Serve on loopback. Do not expose the development server to a network. Local processes can read fixture files and request results.

## Inputs
The current browser chooses a PO, delay and boolean. The server restricts routes and reruns validation. Data files are trusted developer fixtures. M1 limits supplier files to 64 KiB, 500 rows and 500 characters per cell, requires UTF-8 and the exact manifest columns, and quarantines unknown references. Since M2 each file declares a unit, which must match the order line, and quantities must be positive and no more than ordered. The server answers only requests whose Host is 127.0.0.1 or localhost on its own port, which blocks DNS rebinding from other sites. Never execute spreadsheet expressions. Escape untrusted labels in HTML and neutralize formula prefixes in spreadsheet exports. Preserve raw material separately from sanitized output. Besides the page and the API, app.py serves only the icon and two fonts named in ASSETS. The content policy allows fonts and images from this server only.

## Saved scenarios
The optional service accepts writes, so it checks more than app.py does. It listens on loopback, answers only its own Host names, refuses requests from another Origin, accepts only JSON up to 8 KB and rejects unknown fields. SQL values are always passed as parameters. The browser shows short messages, and database addresses stay out of them. There is still no sign-in: any program on this computer can read and add scenarios. The database role owns its tables, so the append-only triggers stop mistakes, not a determined administrator.

## Future authorization
Scope access by facility and role. Planners simulate, procurement proposes sourcing options, QA controls disposition and supervisors approve a saved decision. Enforce checks in the service before reading, writing or exporting. Log actor, action, timestamp, snapshot and outcome. Avoid logging payloads. Test cross-facility denial and revoked roles.

## Witness boundary
data/witness.json has no signature and no trust value. It only drives the simulated hold. Since M5, witness.py checks synthetic signed events against a pinned roster, with chain, replay and revision checks. The demo keys come from public text in tests/witness_fixtures.py, so anyone can sign with them. Never trust them for real events. Still missing are authenticated transport, separately provisioned keys, trusted time and proof that the log is complete. Signing times are the signer's own claim. If the newest events never arrive, the log looks complete, so a missing rejection cannot be noticed. Quarantine divergent sequences or missing evidence. A rejected weld may block work. Never derive a release from an absent event, an LLM or an unverified message. Reconcile conflicts explicitly.

## Before deployment
Review backup and restore, least privilege, encryption and key custody, dependency risks, redaction, incident response, and site-specific policy. Test corrupt imports, audit unavailability and stale snapshots. This prototype has no approval for CUI or live operational decisions.
