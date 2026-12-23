# Architecture review • 2026-12-23
A self-review of the v1 code by its author, an AI coding agent, with no independent reviewer. Findings come from reading the code, the benchmark, two clean installs, a load run and an automated security scan of the M5 commit.

## Found and fixed
| Finding | Fix |
|---|---|
| A signed rejection naming an unknown weld held nothing | It now holds every weld it could mean |
| The wrong person signing the same text first hid the real event | The signing key is part of the repeat check |
| A locked table made a save wait forever | Each database statement stops after five seconds with a clear message |
| Live schedule and recovery requests read the import files twice, so an edit could mix two versions | Every request works from one copy of the files |
| Packages were pinned by version only | requirements.txt now carries hashes, which pip enforces |

## What holds up
- One engine produces every date. The schedule, recovery, saved scenarios and brief all call it, and the browser calculates none.
- Missing information stays missing. A hold, shortage or absent receipt gives no date.
- A saved scenario can be recomputed from its own files.
- app.py needs nothing installed.

## Accepted for v1
| Limit | Why it is acceptable now | When to change it |
|---|---|---|
| No sign-in or roles | Local, one user, fictional data | Before any second user or network access |
| Path and evidence storage grows with the square of chain length | Ordinary shapes stay fast | Store paths once and expand on request when chains pass about 1,000 steps |
| One database connection per request | 20 saves at once worked | Add a pool with real concurrency |
| Old engine code is not stored | Replay reports a version difference | Tag releases when results must be explained years later |
| The page is one file with no automated UI tests | Small, no build step, checked by hand | Before more than one person edits it |
| Ties show one driving path | The table lists every direct dependency | When planners need full critical paths |
| No automated build runs the tests | One developer, no remote repository | When the code is hosted |

## Needed before a real pilot
Shared equipment, shift calendars and split deliveries. Sign-in with facility and role checks. Real signing keys with custody, trusted time and proof that the event log is complete. Backup and restore. Permission to compare forecasts with a finished historical shift.
