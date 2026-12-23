import json
import subprocess
import sys
import threading
from contextlib import redirect_stdout
from http.server import ThreadingHTTPServer
from io import StringIO
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import app
import importer
from engine import DATA, simulate
from importer import INBOUND, ConfigError, canonical_json, preview, run_import

ROOT = Path(__file__).parent.parent
HEAD = "record_id,supplier,po,eta,length_m\n"


def codes(result):
    return {r["ref"]: [x["code"] for x in r["reasons"]] for r in result["quarantined"]}


class Batch(TestCase):
    """Work on a copy of the inbound directory so fixtures stay untouched."""

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = copytree(INBOUND, Path(tmp.name) / "inbound")

    def only_elm(self, body, header=HEAD):
        path = self.root / "manifest.json"
        m = json.loads(path.read_text())
        m["files"] = [f for f in m["files"] if f["file"] == "elm-mill.csv"]
        path.write_text(json.dumps(m))
        data = body if isinstance(body, bytes) else (header + body).encode()
        (self.root / "raw/elm-mill.csv").write_bytes(data)
        return run_import(self.root)

    def alias(self, line):
        with (self.root / "aliases.csv").open("a") as f:
            f.write(line + "\n")


class FixtureTests(TestCase):
    def test_exact_outcome_of_every_row(self):
        r = run_import()
        self.assertEqual([(a["ref"], a["record_id"], a["order"], a["eta"]) for a in r["accepted"]], [
            ("north-ridge.csv#2", "NORTH-RIDGE:NR1001", "PO-71", "2027-01-19"),
            ("delta-works.csv#2", "DELTA-WORKS:DW220", "PO-82", "2027-01-06")])
        self.assertEqual(codes(r), {
            "north-ridge.csv#3": ["BAD_DATE"], "north-ridge.csv#5": ["AMBIGUOUS_ALIAS"],
            "delta-works.csv#3": ["DUPLICATE_ID"], "delta-works.csv#4": ["AMBIGUOUS_ALIAS"],
            "delta-works.csv#5": ["BAD_DATE"],
            "elm-mill.csv#2": ["CONFLICTING_DUPLICATE"], "elm-mill.csv#3": ["CONFLICTING_DUPLICATE"],
            "elm-mill.csv#4": ["MISSING_LINK"], "elm-mill.csv#5": ["MISSING_VALUE"],
            "elm-mill.csv#6": ["LINK_MISMATCH"], "elm-mill.csv#7": ["ROW_SHAPE"]})
        self.assertEqual({f["file"]: f["status"] for f in r["files"]}, {
            "north-ridge.csv": "read", "delta-works.csv": "read", "delta-works-resend.csv": "replay",
            "elm-mill.csv": "read", "blue-ridge.csv": "rejected"})

    def test_rows_reconcile(self):
        c = run_import()["counts"]
        self.assertEqual(c["rows"], c["accepted"] + c["quarantined"])

    def test_lineage_keeps_exact_source_text(self):
        row = run_import()["accepted"][0]
        eta = next(f for f in row["fields"] if f["field"] == "eta")
        self.assertEqual((eta["column"], eta["raw"], eta["value"], eta["rule"]),
                         ("Est. Delivery", " 01/19/2027", "2027-01-19", "read as MM/DD/YYYY"))
        supplier = next(f for f in row["fields"] if f["field"] == "supplier")
        self.assertEqual((supplier["rule"], supplier["refs"]), ("alias table", ["aliases.csv#2"]))
        # The reference must point at the physical line in the original bytes.
        line = (INBOUND / "raw" / row["file"]).read_bytes().splitlines()[row["line"] - 1]
        self.assertIn(b"NR-1001", line)

    def test_blank_line_keeps_physical_line_numbers(self):
        line = (INBOUND / "raw/north-ridge.csv").read_bytes().splitlines()[4]
        self.assertTrue(line.startswith(b"NR-1003"))

    def test_ambiguity_names_both_table_rows(self):
        row = next(r for r in run_import()["quarantined"] if r["ref"] == "delta-works.csv#4")
        self.assertEqual(row["reasons"][0]["refs"], ["aliases.csv#8", "aliases.csv#9"])
        self.assertEqual(row["reasons"][0]["raw"], "SO-5520")


class MappingTests(Batch):
    def test_exact_and_formatting_only(self):
        r = self.only_elm("EM-1,ELM-MILL,PO-93,2027-01-05,1\n")
        self.assertEqual([f["rule"] for f in r["accepted"][0]["fields"]][1:3], ["exact", "exact"])
        r = self.only_elm("EM-1, elm  mill ,po_93,2027-01-05,1\n")
        self.assertEqual([f["rule"] for f in r["accepted"][0]["fields"]][1:3], ["formatting only"] * 2)

    def test_near_miss_is_not_guessed(self):
        r = self.only_elm("EM-1,Elm Mills,PO-093,2027-01-05,1\n")
        self.assertEqual(codes(r), {"elm-mill.csv#2": ["UNKNOWN_SUPPLIER", "MISSING_LINK"]})

    def test_alias_that_contradicts_a_real_id(self):
        self.alias("order,po 93,PO-82")
        r = self.only_elm("EM-1,Elm Mill,PO-93,2027-01-05,1\n")
        self.assertEqual(codes(r), {"elm-mill.csv#2": ["AMBIGUOUS_ALIAS"]})

    def test_repeated_identical_alias_is_not_ambiguous(self):
        self.alias("supplier,Elm Mill Co,ELM-MILL")
        self.assertEqual(len(self.only_elm("EM-1,Elm Mill Co,PO-93,2027-01-05,1\n")["accepted"]), 1)

    def test_fixing_the_alias_table_clears_the_row(self):
        path = self.root / "aliases.csv"
        path.write_text(path.read_text().replace("supplier,Ridge,BLUE-RIDGE\n", ""))
        self.assertNotIn("AMBIGUOUS_ALIAS", codes(run_import(self.root)).get("north-ridge.csv#5", []))

    def test_broken_mapping_files_stop_the_import(self):
        for line in ("order,X,PO-404", "colour,X,PO-71", "order,X", "order,--,PO-71"):
            with self.subTest(line):
                original = (self.root / "aliases.csv").read_bytes()
                self.alias(line)
                with self.assertRaises(ConfigError):
                    run_import(self.root)
                (self.root / "aliases.csv").write_bytes(original)

    def test_manifest_is_validated(self):
        path = self.root / "manifest.json"
        good = json.loads(path.read_text())
        for change in (dict(fixture=False), dict(eta_from="soon"), dict(files=good["files"] * 2),
                       dict(files=[dict(good["files"][0], file="../../data/orders.csv")]),
                       dict(files=[dict(good["files"][0], date_format="guess")])):
            with self.subTest(change):
                path.write_text(json.dumps(dict(good, **change)))
                with self.assertRaises(ConfigError):
                    run_import(self.root)


class RowTests(Batch):
    def test_bad_dates(self):
        for value in ("2027-02-30", "2027-1-5", "01/05/2027", "TBD", "=DATE(2027;1;5)", "46392", "２０２７-01-05"):
            with self.subTest(value):
                r = self.only_elm(f"EM-1,Elm Mill,PO-93,{value},1\n")
                self.assertEqual(codes(r), {"elm-mill.csv#2": ["BAD_DATE"]})
                self.assertEqual(r["quarantined"][0]["reasons"][0]["raw"], value)
        self.assertEqual(codes(self.only_elm("EM-1,Elm Mill,PO-93,2207-01-05,1\n")),
                         {"elm-mill.csv#2": ["DATE_OUT_OF_RANGE"]})

    def test_bad_quantities(self):
        for value in ("0", "-4", "1,000", "12 EA", "=6*10", "1e3", "NaN"):
            with self.subTest(value):
                self.assertEqual(codes(self.only_elm(f'EM-1,Elm Mill,PO-93,2027-01-05,"{value}"\n')), {"elm-mill.csv#2": ["BAD_QUANTITY"]})
        self.assertEqual(codes(self.only_elm("EM-1,Elm Mill,PO-93,2027-01-05,60.5\n")), {"elm-mill.csv#2": ["OVER_ORDERED"]})
        self.assertEqual(self.only_elm("EM-1,Elm Mill,PO-93,2027-01-05,59.50\n")["accepted"][0]["quantity"], "59.5")

    def test_file_unit_must_match_the_order(self):
        path = self.root / "manifest.json"
        path.write_text(path.read_text().replace('"unit": "M"', '"unit": "FT"'))
        self.assertEqual(codes(self.only_elm("EM-1,Elm Mill,PO-93,2027-01-05,60\n")), {"elm-mill.csv#2": ["UNIT_MISMATCH"]})

    def test_all_reasons_are_reported(self):
        r = self.only_elm("EM-1,Nobody,PO-404,never,1\n")
        self.assertEqual(codes(r), {"elm-mill.csv#2": ["UNKNOWN_SUPPLIER", "MISSING_LINK", "BAD_DATE"]})

    def test_blank_fields(self):
        self.assertEqual(codes(self.only_elm(",,, ,\n")), {"elm-mill.csv#2": ["MISSING_VALUE"] * 5})

    def test_same_id_same_values_keeps_one(self):
        r = self.only_elm("EM-1,Elm Mill,PO-93,2027-01-05,1\nem 1,ELM MILL,po93,2027-01-05,1\n")
        self.assertEqual([a["ref"] for a in r["accepted"]], ["elm-mill.csv#2"])
        self.assertEqual(codes(r), {"elm-mill.csv#3": ["DUPLICATE_ID"]})

    def test_same_id_different_values_keeps_none(self):
        for second in ("PO-93,2027-01-06,1", "PO-93,TBD,1", "PO-93,2027-01-05,2"):
            with self.subTest(second):
                r = self.only_elm(f"EM-1,Elm Mill,PO-93,2027-01-05,1\nEM-1,Elm Mill,{second}\n")
                self.assertEqual(r["accepted"], [])
                self.assertTrue(all("CONFLICTING_DUPLICATE" in c for c in codes(r).values()))

    def test_conflict_message_names_the_values(self):
        r = self.only_elm("EM-1,Elm Mill,PO-93,2027-01-05,1\nEM-1,Elm Mill,PO-93,2027-01-06,1\n")
        message = r["quarantined"][0]["reasons"][0]["message"]
        self.assertIn("This row has eta = 2027-01-05, but elm-mill.csv#3 has eta = 2027-01-06.", message)
        self.assertNotIn("length_m", message)

    def test_two_receipts_for_one_order_keeps_none(self):
        r = self.only_elm("EM-1,Elm Mill,PO-93,2027-01-05,1\nEM-2,Elm Mill,PO-93,2027-01-09,1\n")
        self.assertEqual(codes(r), {f"elm-mill.csv#{n}": ["MULTIPLE_RECEIPTS"] for n in (2, 3)})

    def test_file_level_rejections(self):
        row = "EM-1,Elm Mill,PO-93,2027-01-05,1\n"
        cases = {"BAD_ENCODING": b"\xff\xfe\x00", "EMPTY_FILE": b"", "FILE_TOO_LARGE": b"x" * (importer.MAX_BYTES + 1),
                 "BAD_CSV": (HEAD + 'EM-1,"open').encode(), "TOO_MANY_ROWS": (HEAD + row * 501).encode(),
                 "BAD_COLUMNS": b"record_id,supplier,po,eta,eta\n"}
        for code, body in cases.items():
            with self.subTest(code):
                r = self.only_elm(body)
                self.assertEqual((r["files"][0]["status"], r["files"][0]["reason"]["code"]), ("rejected", code))
                self.assertEqual(r["accepted"], [])

    def test_missing_file_is_reported_and_others_continue(self):
        (self.root / "raw/elm-mill.csv").unlink()
        r = run_import(self.root)
        self.assertEqual(r["files"][3]["reason"]["code"], "FILE_UNREADABLE")
        self.assertEqual(len(r["accepted"]), 2)

    def test_long_cell(self):
        self.assertEqual(codes(self.only_elm("EM-1,Elm Mill,PO-93,2027-01-05," + "9" * 501 + "\n")),
                         {"elm-mill.csv#2": ["CELL_TOO_LONG"]})


class ReplayTests(Batch):
    def test_committed_replay_record(self):
        expected = json.loads((INBOUND / "replay.json").read_text())
        r = run_import()
        self.assertEqual({k: r[k] for k in expected}, expected)

    def test_identical_across_processes(self):
        cmd = [sys.executable, "importer.py"]
        outs = {subprocess.run(cmd, cwd=ROOT, env={"PYTHONHASHSEED": s}, capture_output=True, check=True).stdout
                for s in ("1", "2")}
        self.assertEqual(len(outs), 1)

    def test_resend_adds_nothing(self):
        before = run_import(self.root)
        path = self.root / "manifest.json"
        m = json.loads(path.read_text())
        m["files"] = [f for f in m["files"] if f["file"] != "delta-works-resend.csv"]
        path.write_text(json.dumps(m))
        after = run_import(self.root)
        self.assertEqual(canonical_json([before["accepted"], before["quarantined"]]),
                         canonical_json([after["accepted"], after["quarantined"]]))

    def test_any_input_change_changes_the_snapshot(self):
        seen = {run_import(self.root)["snapshot"]}
        for name in ("raw/elm-mill.csv", "aliases.csv", "order_links.csv", "suppliers.csv", "manifest.json"):
            path = self.root / name
            path.write_bytes(path.read_bytes() + b"\n")
            seen.add(run_import(self.root)["snapshot"])
        data = copytree(DATA, self.root / "data")
        (data / "tasks.csv").write_bytes((data / "tasks.csv").read_bytes() + b"\n")
        seen.add(run_import(self.root, data)["snapshot"])
        self.assertEqual(len(seen), 7)

    def test_preview_writes_nothing(self):
        state = lambda: {p: (p.read_bytes(), p.stat().st_mtime_ns) for d in (INBOUND, DATA) for p in d.rglob("*") if p.is_file()}
        before = state()
        preview()
        self.assertEqual(before, state())


class ScenarioTests(TestCase):
    def nodes(self, **kw):
        return {n["id"]: n for n in simulate(imported=run_import(), **kw)["nodes"]}

    def test_m0_output_is_unchanged(self):
        for name, kw in {"delay14": {}, "delay0": dict(delay=0), "delay5": dict(delay=5), "hold": dict(hold=True)}.items():
            with self.subTest(name):
                golden = json.loads((ROOT / f"tests/golden/m0_{name}.json").read_text())
                now = json.loads(json.dumps(simulate(**kw), default=str))
                self.assertIsNone(now.pop("snapshot"))
                for n in now["nodes"]:
                    for added in ("evidence", "blockers", "inbound"):
                        del n[added]
                self.assertEqual(now, golden)

    def test_import_drives_dates(self):
        n = self.nodes(delay=0)
        self.assertEqual((str(n["SHIP-B"]["forecast"]), n["SHIP-B"]["late"]), ("2027-01-23", 1))
        first = n["SHIP-B"]["evidence"][0]
        self.assertEqual((first["ref"], first["column"], first["raw"]), ("north-ridge.csv#2", "Est. Delivery", " 01/19/2027"))

    def test_missing_receipt_is_unknown_not_curated(self):
        n = self.nodes(delay=0)
        self.assertIsNone(n["PO-93"]["eta"])
        self.assertEqual((n["SHIP-A"]["forecast"], n["SHIP-A"]["late"], n["SHIP-A"]["status"]), (None, None, "Unknown"))
        self.assertIn("elm-mill.csv#2", n["SHIP-A"]["evidence"][0]["ref"])
        self.assertEqual(n["SHIP-C"]["status"], "Stable")

    def test_hold_and_missing_receipt_are_both_named(self):
        self.assertEqual(self.nodes(hold=True)["SHIP-A"]["blockers"], ["SIM-QA-009", "PO-93"])
        self.assertEqual(self.nodes(hold=True)["SHIP-A"]["status"], "Held")

    def test_evidence_accounts_for_the_forecast(self):
        from datetime import date, timedelta
        for imported in (None, run_import()):
            for n in simulate(imported=imported)["nodes"]:
                if n["forecast"]:
                    dates = [date.fromisoformat(str(e["value"])) for e in n["evidence"] if e["column"] not in ("days", "delay", "due")]
                    days = sum(int(e["raw"]) for e in n["evidence"] if e["column"] in ("days", "delay"))
                    self.assertEqual(max(dates) + timedelta(days=days), n["forecast"], n["id"])


class ApiTests(TestCase):
    def setUp(self):
        quiet = patch.object(app.Handler, "log_message", lambda *a: None)
        quiet.start()
        self.addCleanup(quiet.stop)
        server = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}"

    def get(self, path, **kw):
        try:
            with urlopen(Request(self.url + path, **kw)) as r:
                return r.status, r.read()
        except HTTPError as exc:
            with exc:
                return exc.code, exc.read()

    def test_preview_then_scenario(self):
        status, body = self.get("/api/import")
        self.assertEqual(status, 200)
        snapshot = json.loads(body)["snapshot"]
        status, body = self.get(f"/api/scenario?delay=0&snapshot={snapshot}")
        self.assertEqual((status, json.loads(body)["snapshot"]), (200, snapshot))

    def test_material_check_is_optional(self):
        self.assertNotIn("materials", json.loads(self.get("/api/scenario")[1]))
        status, body = self.get("/api/scenario?delay=0&materials=1")
        self.assertEqual((status, json.loads(body)["materials"]["demands"][1]["short"]), (200, "4"))
        self.assertEqual(self.get("/api/scenario?materials=2")[0], 400)

    def test_recovery(self):
        status, body = self.get("/api/recovery?delay=14")
        self.assertEqual((status, json.loads(body)["cheapest"]), (200, ["O-3"]))
        self.assertEqual(self.get("/api/recovery?materials=0")[0], 400)
        self.assertEqual(self.get("/api/recovery?delay=61")[0], 400)
        self.assertEqual(self.get("/api/recovery?snapshot=stale")[0], 409)

    def test_foreign_host_is_refused(self):
        self.assertEqual(self.get("/api/scenario", headers={"Host": "evil.example"})[0], 421)
        self.assertEqual(self.get("/", headers={"Host": "localhost:" + self.url.rsplit(":", 1)[1]})[0], 200)

    def test_errors(self):
        self.assertEqual(self.get("/api/scenario?snapshot=stale")[0], 409)
        self.assertEqual(self.get("/api/import?file=x")[0], 400)
        self.assertEqual(self.get("/api/scenario?delay=61")[0], 400)
        self.assertEqual(self.get("/inbound/aliases.csv")[0], 404)
        self.assertEqual(self.get("/api/import", data=b"x")[0], 501)

    def test_bad_mapping_gives_500_without_details(self):
        with patch.object(app, "preview", side_effect=ConfigError("aliases.csv#9: secret • value")), redirect_stdout(StringIO()):
            status, body = self.get("/api/import")
        self.assertEqual(status, 500)
        self.assertNotIn(b"secret", body)
