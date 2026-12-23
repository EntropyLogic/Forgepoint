# Five-minute tour
Start the optional service from the README and open http://127.0.0.1:8766. Each step has a longer walkthrough below.

1. **The problem.** Under Schedule, delay PO-71 by 14 days. Line A is nine days late, Line B four days late and Line C unaffected.
2. **The reason.** In the dependency graph, pick Line A and follow the dark path back to PO-71. Expand a row to see the source file and line.
3. **The data.** Open Import review. Only 2 of 13 supplier rows are safe to use, and each rejected row says why.
4. **The choices.** Tick Check material under Schedule, then open Recovery. $2,440 meets every promise. Two options are refused, one for the wrong revision and one for parts on QA hold.
5. **The evidence.** Open Quality and move the slider from 1 to 5. A forged release and an unauthorized one change nothing. A linked, authorized release clears the hold.
6. **The decision.** Open Briefing. Every statement about the plan names its source, and the decision is left for a person.
7. **The record.** Save two scenarios and compare them under Saved. Replay one to show the same result from its stored files.

Then name the limits before anyone asks: fictional data, unlimited capacity, no sign-in and no real Witness connection. docs/REVIEW.md lists the rest.

# Two-minute walkthrough
1. Reset to baseline. A finishes Jan 15 against Jan 20, B Jan 12 against Jan 22 and C Jan 10 against Jan 14. All dates are in 2027.
2. Delay PO-71 by 14 days. Bearings now arrive Jan 22. Expand Line A. Drive module → assembly cell → acceptance run finishes Jan 29, nine days late. Line B finishes Jan 26, four days late. Line C keeps its original date.
3. Reduce the delay to five days. A consumes its five-day buffer and still meets the promise. Explain why a delay and a missed delivery are different.
4. Restore 14 days and enable the simulated Witness rejection. A becomes unknown, B remains four days late, C stays on time. Expediting bearings alone cannot clear the QA hold.
5. Reset. Confirm baseline dates return. This discards a simulation, never a real inspection.

Interview discussion — Ask which assumptions would fail first on a real floor. Start with stock allocation, shared equipment and inspection queues. Show the tests and explain how to validate the model against a completed historical shift with permission.

## Import walkthrough (M1)
1. Open Import review. 13 rows read, 2 accepted, 11 quarantined, 1 file rejected and 1 resend ignored.
2. Under Line A, open What drives this. PO-93 has no accepted receipt. elm-mill.csv#2 and #3 use one record ID with ETAs of Jan 5 and Jan 11, so neither is used.
3. Under Line B, find the source value 01/19/2027 from north-ridge.csv#2. Four days of bench work gives Jan 23, one day late against Jan 22.
4. Choose Use accepted rows in a scenario. A is unknown, B is one day late and C is on time.
5. Add the Witness hold. A now lists both the hold and PO-93, so a QA release alone would not give it a date.
6. Run python3 importer.py --verify to replay the import.

## Material walkthrough (M2)
1. Use the curated plan, reset, then tick Check material. Line B changes from on time to material short.
2. Read the demand table. Drive module and test bench need 28 and 24 bearings. Only 48 are usable: 8 on the shelf and 40 on PO-71. The drive module has priority, so the bench is 4 short.
3. Read the supply table. Other bearings are in the building, but they are the wrong revision, counted in boxes, on QA hold or missing a revision.
4. See reservation R-02. Someone reserved 4 bearings for the bench from the lot on QA hold, so it covers nothing.
5. Line C keeps its date because its tubing is reserved from LOT-201.
6. Delay PO-71 by 14 days. Line A is still nine days late. Line B stays short, because time does not fix a quantity problem.

## Recovery walkthrough (M3)
1. Under Schedule, set PO-71 to a 14-day delay with no hold, then open Recovery.
2. Waiting leaves Line A nine days late and Line B without a date.
3. Expediting costs $1,800 and fixes only Line A. Buying 4 bearings costs $640 and gives Line B a date, still four days late. Together they cost $2,440 and meet every promise.
4. Read the two options that are not possible. One buys the wrong revision and one uses bearings on QA hold.
5. Set the delay to 0 and return to Recovery. The $640 purchase is now enough, and expediting gains nothing.
6. Add the Witness hold. No option meets every promise, because money does not release a QA hold.

## Saved scenario walkthrough (M4)
Start the optional service from the README and open port 8766.

1. Under Schedule, set a 14-day delay on PO-71, tick Check material and save it as Do nothing.
2. Under Dependency graph, pick each delivery and follow the dark path back to its order.
3. Open Recovery and save Expedite and buy 4.
4. Open Saved and choose Show differences. Line A is 10 days earlier and Line B gains a date.
5. Choose Replay on either one. It recomputes from the stored files and gives the same result.
6. Change a date in data/orders.csv and replay again. The result still matches, and the changed file is named. Undo the edit afterwards.

## Signed event walkthrough (M5)
Start the optional service from the README and open Quality. Move the slider to receive one event at a time.

1. At 1, an inspector rejects W-017. Choose Use these events in the schedule: Line A is held.
2. At 2, the same event arrives again and is ignored.
3. At 3, a forged release fails its signature check. The hold stays.
4. At 4, the inspector signs a release without the authority to do so. The hold stays.
5. At 5, the release authority signs a linked release. Line A has a date again.
6. At 6 and 7, W-031 is rejected and released.
7. At 8, a different event claims the same position as that release. Both are quarantined and Line B is held for review.
8. At 9, an unknown key signs a release. Nothing changes.

Save the scenario at 4 and again at 5, then compare them under Saved.

## Briefing walkthrough (M6)
1. Set PO-71 to a 14-day delay with no hold and open Briefing.
2. Read Work that can proceed. Three operations keep their dates, and three can go ahead later.
3. Read Options. The lowest cost that meets every promise is stated as a fact, with no recommendation.
4. Read Open questions for stock that cannot be used and evidence that was left out.
5. Choose Download as Markdown. The file ends with a blank owner, decision and date, plus the IDs needed to reproduce it.

From a terminal, python3 briefing.py prints the same brief. Add --hold, --delay 5 or --events 4 to change the scenario.
