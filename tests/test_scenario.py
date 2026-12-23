import json
from unittest import TestCase
from unittest.mock import patch

import app
import scenario
from importer import run_import
from materials import ConfigError
from scenario import NotPossible, Stale, diff, read_files, run

BASE = dict(order="PO-71", delay=14, hold=False, materials=False, source="curated", import_snapshot=None, option=None)


def side(**kw):
    inputs = {**BASE, **kw}
    files = read_files()
    return dict(inputs=inputs, files=scenario.digests(files), engine="x", result=run(inputs, files))


class ScenarioTests(TestCase):
    def test_uses_the_given_files_not_the_folders(self):
        files = read_files()
        files["data/orders.csv"] = files["data/orders.csv"].replace(b"2027-01-08", b"2027-01-09")
        late = {n["id"]: n["late"] for n in run(BASE, files)["nodes"]}
        self.assertEqual((late["SHIP-A"], late["SHIP-B"]), (10, 5))

    def test_import_snapshot_must_match(self):
        good = run_import()["snapshot"]
        self.assertEqual(side(source="import", import_snapshot=good)["result"]["snapshot"], good)
        with self.assertRaises(Stale):
            side(source="import", import_snapshot="0" * 16)

    def test_option_is_applied_whole(self):
        result = side(option="O-3")["result"]
        self.assertEqual([d["late"] for d in scenario.deliveries(result)], [0, 0, 0])
        self.assertEqual((result["option"]["cost"], len(result["option"]["actions"])), ("2440", 2))

    def test_impossible_options_are_refused(self):
        for option in ("O-5", "O-6", "O-99", "WAIT"):
            with self.subTest(option), self.assertRaises(NotPossible):
                side(option=option)

    def test_live_routes_use_one_copy_of_the_files(self):
        files = read_files()
        files["data/orders.csv"] = files["data/orders.csv"].replace(b"2027-01-08", b"2027-01-09")
        with patch.object(scenario, "read_files", return_value=files) as read:
            nodes = json.loads(app.answer("/api/scenario", "delay=14")[2])["nodes"]
            wait = json.loads(app.answer("/api/recovery", "delay=14")[2])["options"][0]
        self.assertEqual({n["id"]: n["late"] for n in nodes}["SHIP-A"], 10)
        self.assertEqual((wait["deliveries"][0]["late"], read.call_count), (10, 2))

    def test_unsafe_paths_are_refused(self):
        for path in ("../x.csv", "data/../../x.csv", "/etc/x.csv", "other/x.csv"):
            with self.subTest(path), self.assertRaises(ValueError):
                run(BASE, {path: b""})

    def test_missing_files_do_not_fall_back(self):
        with self.assertRaises((ConfigError, OSError)):
            run({**BASE, "materials": True}, {k: v for k, v in read_files().items() if not k.startswith("stock/")})

    def test_version_names_the_code(self):
        self.assertRegex(scenario.engine_version(), r"^m5\.0\+[0-9a-f]{12}$")

    def test_diff(self):
        d = diff(side(delay=0), side(delay=14))
        self.assertEqual(d["inputs"], [dict(input="delay", left=0, right=14)])
        ship = {c["id"]: c for c in d["changes"]}
        self.assertEqual((ship["SHIP-A"]["days"], ship["SHIP-A"]["right"]["late"]), (14, 9))
        self.assertNotIn("SHIP-C", ship)
        self.assertEqual((d["files"], d["same_engine"]), ([], True))

    def test_diff_never_invents_days(self):
        ship = {c["id"]: c for c in diff(side(), side(hold=True))["changes"]}
        self.assertEqual((ship["SHIP-A"]["days"], ship["SHIP-A"]["right"]["status"]), (None, "Held"))
        added = {c["id"]: c for c in diff(side(materials=True), side(option="O-2"))["changes"]}["BUY-2"]
        self.assertEqual((added["left"], added["days"]), (None, None))

    def test_diff_of_the_same_scenario_is_empty(self):
        d = diff(side(), side())
        self.assertEqual((d["inputs"], d["files"], d["changes"]), ([], [], []))
