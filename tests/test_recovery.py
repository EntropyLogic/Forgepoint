from datetime import date
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from unittest import TestCase

from engine import DATA, simulate
from importer import run_import
from materials import STOCK, ConfigError
from recovery import RECOVERY, compare


class Recovery(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = copytree(RECOVERY, Path(tmp.name) / "recovery")
        self.stock = copytree(STOCK, Path(tmp.name) / "stock")

    def swap(self, path, old, new):
        text = path.read_text()
        self.assertEqual(text.count(old), 1, old)
        path.write_text(text.replace(old, new))

    def run_all(self, **kw):
        result = compare(recovery=self.root, stock=self.stock, **kw)
        return result, {o["id"]: o for o in result["options"]}

    def late(self, option):
        return [d["late"] for d in option["deliveries"]]

    def codes(self, option):
        return [r["code"] for r in option["reasons"]]


class ComparisonTests(Recovery):
    def test_fourteen_day_delay(self):
        r, o = self.run_all()
        self.assertEqual({k: (int(v["cost"]), self.late(v)) for k, v in o.items() if v["feasible"]}, {
            "WAIT": (0, [9, None, 0]), "O-1": (1800, [0, None, 0]), "O-2": (640, [9, 4, 0]),
            "O-3": (2440, [0, 0, 0]), "O-4": (3900, [9, 0, 0])})
        self.assertEqual(r["cheapest"], ["O-3"])

    def test_cheapest_changes_with_the_scenario(self):
        r, o = self.run_all(delay=0)
        self.assertEqual(r["cheapest"], ["O-2"])
        self.assertEqual(self.codes(o["O-1"]), ["NO_GAIN"])

    def test_waiting_wins_when_nothing_is_wrong(self):
        self.swap(self.stock / "demands.csv", "24,EA,2", "20,EA,2")
        self.assertEqual(self.run_all(delay=0)[0]["cheapest"], ["WAIT"])

    def test_waiting_matches_the_plain_scenario(self):
        plain = {n["id"]: n["forecast"] for n in simulate(materials=True)["nodes"]}
        for d in self.run_all()[1]["WAIT"]["deliveries"]:
            self.assertEqual(d["forecast"], plain[d["id"]])

    def test_unknown_dates_are_never_counted_as_days(self):
        b = self.run_all()[1]["O-2"]["deliveries"][1]
        self.assertEqual((b["avoided"], b["newly_dated"]), (None, True))
        self.assertEqual(self.run_all()[1]["O-1"]["avoided"], 9)

    def test_infeasible_options_have_reasons_and_no_dates(self):
        _, o = self.run_all()
        self.assertEqual((self.codes(o["O-5"]), self.codes(o["O-6"])), (["REVISION_MISMATCH"], ["NOT_AVAILABLE"]))
        for key in ("O-5", "O-6"):
            self.assertEqual((o[key]["deliveries"], o[key]["avoided"], o[key]["meets_all"]), ([], None, False))

    def test_no_option_clears_a_qa_hold(self):
        r, o = self.run_all(hold=True)
        self.assertEqual(r["cheapest"], [])
        for option in o.values():
            if option["feasible"]:
                self.assertEqual((option["deliveries"][0]["forecast"], option["deliveries"][0]["status"]), (None, "Held"))

    def test_import_gap_stays_unknown(self):
        r, o = self.run_all(delay=0, imported=run_import())
        self.assertEqual((r["cheapest"], o["O-3"]["deliveries"][0]["status"]), ([], "Unknown"))

    def test_expediting_an_order_without_a_date(self):
        path = self.root / "expedites.csv"
        path.write_text(path.read_text().replace("PO-71", "PO-93"))
        self.assertEqual(self.codes(self.run_all(delay=0, imported=run_import())[1]["O-1"]), ["NO_DATE"])

    def test_expedite_limits(self):
        self.swap(self.root / "expedites.csv", "O-1,PO-71,10,2027-01-10", "O-1,PO-71,3,2027-01-10")
        self.assertEqual(self.late(self.run_all()[1]["O-1"])[0], 6)
        self.swap(self.root / "expedites.csv", "O-1,PO-71,3,2027-01-10", "O-1,PO-71,10,2027-01-20")
        self.assertEqual(self.late(self.run_all()[1]["O-1"])[0], 7)

    def test_bad_purchases_are_infeasible(self):
        line = "BUY-2,O-2,D-02,BRG-20,B,4,EA"
        for new, code in (("BUY-2,O-2,D-02,BRG-20,B,4,BOX", "UNIT_MISMATCH"), ("BUY-2,O-2,D-02,BRG-20,,4,EA", "UNKNOWN_REVISION"),
                          ("BUY-2,O-2,D-02,BRG-20,B,25,EA", "OVER_DEMAND"), ("BUY-2,O-2,D-99,BRG-20,B,4,EA", "UNKNOWN_DEMAND"),
                          ("BUY-2,O-2,D-02,CBL-8,C,4,EA", "PART_MISMATCH"), ("BUY-2,O-2,D-02,BRG-20,B,none,EA", "BAD_QUANTITY")):
            with self.subTest(code):
                path = self.root / "purchases.csv"
                original = path.read_bytes()
                self.swap(path, line, new)
                option = self.run_all()[1]["O-2"]
                self.assertIn(code, self.codes(option))
                self.assertEqual(option["deliveries"], [])
                path.write_bytes(original)

    def test_released_lot_becomes_an_option(self):
        self.swap(self.stock / "reservations.csv", "R-02,D-02,LOT-104,4,EA\n", "")
        self.swap(self.stock / "lots.csv", "12,EA,QA hold", "4,EA,Available")
        o = self.run_all()[1]["O-6"]
        self.assertEqual((o["feasible"], self.late(o)), (True, [9, 4, 0]))

    def test_equal_costs_are_both_listed(self):
        self.swap(self.root / "purchases.csv", "2027-01-15,3900", "2027-01-15,640")
        self.assertEqual(self.run_all(delay=0)[0]["cheapest"], ["O-2", "O-4"])

    def test_malformed_options_stop(self):
        cases = {"options.csv": ["O-9,No actions", "O-1,Repeat", "WAIT,Reserved name"],
                 "expedites.csv": ["O-99,PO-71,1,2027-01-10,1,USD", "O-1,PO-71,1,2027-01-10,1,USD", "O-2,PO-71,1,2027-02-30,1,USD",
                                   "O-2,PO-71,1,2027-01-10,-1,USD", "O-2,PO-71,1,2027-01-10,1,EUR", "O-2,CELL,1,2027-01-10,1,USD"],
                 "purchases.csv": ["BUY-2,O-2,D-02,BRG-20,B,1,EA,2027-01-14,1,USD", "BUY-9,O-2,D-02,BRG-20,B,1,EA,2026-01-14,1,USD"]}
        for name, lines in cases.items():
            for line in lines:
                with self.subTest(line):
                    path = self.root / name
                    original = path.read_bytes()
                    path.write_bytes(original + line.encode() + b"\n")
                    with self.assertRaises(ConfigError):
                        self.run_all()
                    path.write_bytes(original)

    def test_evidence_names_the_action_rows(self):
        a, b, _ = self.run_all()[1]["O-3"]["deliveries"]
        saved = next(e for e in a["evidence"] if e["column"] == "days_saved")
        self.assertEqual((saved["ref"], saved["value"]), ("expedites.csv#3", date(2027, 1, 12)))
        self.assertIn("purchases.csv#3", [e["ref"] for e in b["evidence"]])

    def test_comparison_changes_nothing(self):
        files = lambda: {p: p.read_bytes() for d in (RECOVERY, STOCK, DATA) for p in d.iterdir()}
        before, plain = files(), simulate(materials=True)
        self.assertEqual(compare(), compare())
        self.assertEqual((files(), simulate(materials=True)), (before, plain))
