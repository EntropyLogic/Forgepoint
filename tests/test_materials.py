from datetime import date
from decimal import Decimal
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from unittest import TestCase

from engine import DATA, simulate
from importer import run_import
from materials import STOCK, ConfigError, plan, quantity


def codes(records):
    return {r["id"]: [x["code"] for x in r["reasons"]] for r in records if r["reasons"]}


class Stock(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = copytree(STOCK, Path(tmp.name) / "stock")

    def swap(self, name, old, new):
        path = self.root / name
        text = path.read_text()
        self.assertEqual(text.count(old), 1, old)
        path.write_text(text.replace(old, new))

    def add(self, name, line):
        with (self.root / name).open("a") as f:
            f.write(line + "\n")

    def plan(self, **kw):
        result = plan(self.root, **kw)
        self.assert_balanced(result)
        return result, {d["id"]: d for d in result["demands"]}

    def assert_balanced(self, result):
        """No unit is allocated twice and unusable supply is never touched."""
        used = {}
        for d in result["demands"]:
            for a in d["allocations"]:
                used[a["source"]] = used.get(a["source"], 0) + a["qty"]
            if d["qty"] is not None:
                self.assertEqual(sum(a["qty"] for a in d["allocations"]) + d["short"], d["qty"])
                self.assertGreaterEqual(d["short"], 0)
        for s in result["supplies"]:
            if s["reasons"]:
                self.assertIsNone(s["left"])
                self.assertNotIn(s["id"], used)
            else:
                self.assertEqual(used.get(s["id"], 0) + s["left"], s["qty"])
                self.assertGreaterEqual(s["left"], 0)

    def nodes(self, **kw):
        return {n["id"]: n for n in simulate(materials=True, stock=self.root, **kw)["nodes"]}


class AllocationTests(Stock):
    def test_fixture(self):
        result, d = self.plan()
        self.assertEqual([(a["source"], a["qty"]) for a in d["D-01"]["allocations"]], [("LOT-101", 8), ("PO-71", 20)])
        self.assertEqual((d["D-02"]["allocated"], d["D-02"]["short"], d["D-02"]["filled"]), (20, 4, False))
        self.assertEqual(codes(result["supplies"]), {
            "LOT-102": ["REVISION_MISMATCH"], "LOT-103": ["UNIT_MISMATCH"],
            "LOT-104": ["NOT_AVAILABLE"], "LOT-105": ["UNKNOWN_REVISION"]})
        self.assertEqual(codes(result["reservations"]), {"R-02": ["SOURCE_NOT_USABLE"]})

    def test_competing_demands_follow_priority(self):
        self.swap("demands.csv", "28,EA,1", "28,EA,9")
        _, d = self.plan()
        self.assertEqual((d["D-02"]["short"], d["D-01"]["short"]), (0, 4))

    def test_equal_priority_is_refused(self):
        self.swap("demands.csv", "24,EA,2", "24,EA,1")
        with self.assertRaises(ConfigError):
            plan(self.root)

    def test_reservation_beats_priority(self):
        self.add("reservations.csv", "R-03,D-02,PO-71,24,EA")
        _, d = self.plan()
        self.assertEqual((d["D-02"]["short"], d["D-01"]["short"]), (0, 4))

    def test_reserving_the_same_stock_twice_uses_neither(self):
        self.add("reservations.csv", "R-03,D-01,LOT-101,5,EA\nR-04,D-02,LOT-101,5,EA")
        result, d = self.plan()
        self.assertEqual(codes(result["reservations"])["R-03"], ["OVER_RESERVED"])
        self.assertEqual(codes(result["reservations"])["R-04"], ["OVER_RESERVED"])
        lot = next(s for s in result["supplies"] if s["id"] == "LOT-101")
        self.assertEqual((lot["withheld"], lot["left"]), (True, 8))
        self.assertEqual(d["D-02"]["short"], 12)

    def test_bad_reservations(self):
        cases = {"R-9,D-99,LOT-101,1,EA": "UNKNOWN_DEMAND", "R-9,D-01,LOT-999,1,EA": "UNKNOWN_SOURCE",
                 "R-9,D-01,PO-82,1,EA": "PART_MISMATCH", "R-9,D-01,LOT-101,1,BOX": "UNIT_MISMATCH",
                 "R-9,D-01,LOT-101,0,EA": "BAD_QUANTITY", "R-9,D-01,PO-71,29,EA": "OVER_DEMAND",
                 "R-9,D-01,LOT-101,9,EA": "OVER_RESERVED", "R-01,D-01,LOT-101,1,EA": "DUPLICATE_ID"}
        original = (self.root / "reservations.csv").read_bytes()
        for line, code in cases.items():
            with self.subTest(code):
                self.add("reservations.csv", line)
                result, _ = self.plan()
                self.assertIn(code, codes(result["reservations"])[line.split(",")[0]])
                (self.root / "reservations.csv").write_bytes(original)

    def test_duplicate_lot_creates_no_stock(self):
        self.add("lots.csv", "LOT-101,BRG-20,B,8,EA,Available")
        result, d = self.plan()
        self.assertEqual(codes(result["supplies"])["LOT-101"], ["DUPLICATE_ID"])
        self.assertEqual(d["D-02"]["short"], 12)

    def test_clean_lot_clears_the_shortage(self):
        self.swap("lots.csv", "12,EA,QA hold", "12,EA,Available")
        _, d = self.plan()
        self.assertTrue(d["D-02"]["filled"])

    def test_decimals_are_exact(self):
        self.swap("demands.csv", "D-05,CART,TUBE-40,A,10,M,5", "D-05,CART,TUBE-40,A,0.3,M,5")
        self.swap("reservations.csv", "LOT-201,10,M", "LOT-201,0.1,M")
        self.add("reservations.csv", "R-03,D-05,LOT-201,0.2,M")
        _, d = self.plan()
        self.assertEqual((d["D-05"]["short"], d["D-05"]["filled"]), (0, True))

    def test_quantity_text(self):
        self.assertEqual([quantity(t) for t in ("40", " 1.50 ", "0", "", "-1", "1,000", "4 EA", "٤")],
                         [40, Decimal("1.5"), None, None, None, None, None, None])

    def test_malformed_files_stop(self):
        for name in ("parts.csv", "lots.csv", "demands.csv"):
            with self.subTest(name):
                original = (self.root / name).read_bytes()
                self.add(name, "only,two")
                with self.assertRaises(ConfigError):
                    plan(self.root)
                (self.root / name).write_bytes(original)


class DateTests(Stock):
    def test_short_work_has_no_date(self):
        n = self.nodes(delay=0)
        b = n["SHIP-B"]
        self.assertEqual((b["forecast"], b["late"], b["status"], b["blockers"]), (None, None, "Short", ["D-02"]))
        self.assertIn("4 EA short", b["evidence"][0]["note"])
        self.assertEqual(n["SHIP-A"]["forecast"], date(2027, 1, 15))
        self.assertEqual(n["SHIP-C"]["forecast"], date(2027, 1, 10))

    def test_delay_still_moves_filled_work(self):
        self.assertEqual(self.nodes()["SHIP-A"]["late"], 9)

    def test_enough_material_matches_the_original_dates(self):
        self.swap("demands.csv", "24,EA,2", "20,EA,2")
        for delay in (0, 5, 14):
            plain = {n["id"]: n["forecast"] for n in simulate(delay=delay)["nodes"]}
            self.assertEqual({k: n["forecast"] for k, n in self.nodes(delay=delay).items()}, plain)

    def test_work_filled_from_the_shelf_ignores_a_late_order(self):
        self.swap("lots.csv", "LOT-101,BRG-20,B,8", "LOT-101,BRG-20,B,28")
        n = self.nodes(delay=14)
        self.assertNotIn("PO-71", n["DRIVE"]["parents"])
        self.assertEqual(n["SHIP-A"]["late"], 0)
        self.assertEqual(n["SHIP-B"]["late"], 4)

    def test_rejected_demand_is_not_dropped(self):
        for old, new in (("28,EA,1", "28,BOX,1"), ("BRG-20,B,28", "BRG-20,A,28"), ("28,EA,1", "lots,EA,1")):
            with self.subTest(new):
                original = (self.root / "demands.csv").read_bytes()
                self.swap("demands.csv", old, new)
                n = self.nodes(delay=0)["SHIP-A"]
                self.assertEqual((n["forecast"], n["status"]), (None, "Short"))
                (self.root / "demands.csv").write_bytes(original)

    def test_operation_without_a_demand_for_its_order_is_refused(self):
        self.swap("demands.csv", "D-04,WIRE,CBL-8,C,12,EA,4\n", "")
        with self.assertRaises(ValueError):
            self.nodes()

    def test_hold_and_shortage_are_both_named(self):
        self.swap("demands.csv", "28,EA,1", "60,EA,1")
        a = self.nodes(hold=True)["SHIP-A"]
        self.assertEqual((a["status"], a["blockers"]), ("Held", ["SIM-QA-009", "D-01"]))

    def test_supplier_quantity_replaces_the_ordered_quantity(self):
        imported = run_import()
        receipt = next(r for r in imported["accepted"] if r["order"] == "PO-71")
        receipt["quantity"] = "30"
        result = simulate(imported=imported, materials=True, stock=self.root)["materials"]
        self.assert_balanced(result)
        self.assertEqual(result["demands"][1]["short"], 14)
        self.assertEqual(next(s for s in result["supplies"] if s["id"] == "PO-71")["ref"], "north-ridge.csv#2")

    def test_repeatable_and_writes_nothing(self):
        before = {p: p.read_bytes() for d in (STOCK, DATA) for p in d.iterdir()}
        self.assertEqual(simulate(materials=True), simulate(materials=True))
        self.assertEqual(before, {p: p.read_bytes() for p in before})

    def test_import_snapshot_covers_stock(self):
        first = run_import(stock=self.root)["snapshot"]
        self.add("lots.csv", "LOT-900,CBL-8,C,1,EA,Available")
        self.assertNotEqual(first, run_import(stock=self.root)["snapshot"])
