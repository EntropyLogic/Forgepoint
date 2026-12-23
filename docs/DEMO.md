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
