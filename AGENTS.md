# Forgepoint engineering agreement

Read PROJECT_STATE.md, HANDOFF.md, docs/PRD.md, docs/ARCHITECTURE.md and docs/SECURITY.md before editing. Work one milestone at a time. Preserve the default demo and regression fixtures.

1. Keep calculation in the engine. No schedule math in the UI or an LLM. Maintain explicit units and distinguish late, shifted, unknown and on-time work.
2. Preserve each source value, file revision and row reference through transformations. Reject ambiguous mappings, cycles and duplicate allocations. Never convert missing data to a fabricated date.
3. Scenarios must be isolated, reproducible and reversible. Never mutate baseline data or send real purchasing or scheduling actions.
4. Use fictional data. Keep credentials, real drawings, customer information and raw plant exports out of the repo. No remote AI dependencies.
5. Run python3 -m unittest discover -s tests -v. Add tests for every change in scheduling behavior. Check API errors and narrow-screen UX when relevant.
6. Record actual commands and gaps in PROJECT_STATE.md. Update HANDOFF.md and decisions before stopping. Do not imply a live integration or measured performance without evidence.
