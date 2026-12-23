import json
import re
from unittest import TestCase

import app
import briefing
import scenario
import witness
from importer import run_import

BASE = dict(order="PO-71", delay=14, hold=False, source="curated", import_snapshot=None, witness=None)


class BriefingTests(TestCase):
    def section(self, brief, title):
        return next(s["facts"] for s in brief["sections"] if s["title"] == title)

    def text(self, brief, title):
        return " ".join(f["text"] for f in self.section(brief, title))

    def cases(self):
        yield {**BASE}
        yield {**BASE, "delay": 0, "hold": True}
        yield {**BASE, "source": "import", "import_snapshot": run_import()["snapshot"]}
        if witness.AVAILABLE:
            yield {**BASE, "witness": 9}

    def test_every_date_comes_from_the_engine(self):
        for inputs in self.cases():
            files = scenario.read_files()
            brief = briefing.build(inputs, files)
            source = json.dumps(scenario.run({**inputs, "materials": True, "option": None}, files)) + b"".join(files.values()).decode("utf-8", "replace")
            dates = set(re.findall(r"\d{4}-\d\d-\d\d", brief["markdown"]))
            self.assertTrue(dates)
            self.assertEqual([d for d in dates if d not in source], [])

    def test_facts_about_the_plan_have_sources(self):
        for inputs in self.cases():
            brief = briefing.build(inputs)
            for title in ("Commitments", "Work that can proceed", "Work that is stopped"):
                for f in self.section(brief, title):
                    self.assertTrue(f["refs"] or f["text"].startswith("No operation"), f)

    def test_blocked_work_is_never_given_a_date(self):
        brief = briefing.build({**BASE, "hold": True})
        self.assertIn("Line A delivery has no forecast date", self.text(brief, "Commitments"))
        self.assertIn("Assembly cell cannot be dated. Status: Held", self.text(brief, "Work that is stopped"))
        self.assertNotIn("Assembly cell", self.text(brief, "Work that can proceed"))
        self.assertIn("No option meets every promise", self.text(brief, "Options"))
        self.assertIn("simulated and unsigned", self.text(brief, "Open questions"))

    def test_known_result(self):
        brief = briefing.build(BASE)
        self.assertIn("Line A delivery is forecast for 2027-01-29, 9 days after its due date of 2027-01-20", self.text(brief, "Commitments"))
        self.assertIn("Lowest cost that meets every promise: Expedite and buy 4, 2440 USD", self.text(brief, "Options"))
        self.assertEqual(brief, briefing.build(BASE))

    def test_decision_is_left_open(self):
        self.assertIn("- Owner:\n- Decision:\n- Date:\n", briefing.build(BASE)["markdown"])

    def test_labels_cannot_become_markup(self):
        files = scenario.read_files()
        files["data/tasks.csv"] = files["data/tasks.csv"].replace(b"Fixture frame", b"<img src=x> [a](http://x) **b**")
        md = briefing.build(BASE, files)["markdown"]
        self.assertIn(r"\<img src=x\> \[a\](http://x) \*\*b\*\*", md)

    def test_file_id_follows_the_files(self):
        files = scenario.read_files()
        changed = {**files, "data/orders.csv": files["data/orders.csv"].replace(b"2027-01-08", b"2027-01-09")}
        self.assertNotEqual(briefing.build(BASE, files)["files"], briefing.build(BASE, changed)["files"])

    def test_route(self):
        self.assertEqual(json.loads(app.answer("/api/briefing", "delay=14")[2])["markdown"], briefing.build(BASE)["markdown"])
        for query, code in (("delay=61", 400), ("po=X", 400), ("materials=1", 400), ("snapshot=old", 409), ("hold=1&witness=1", 400 if witness.AVAILABLE else 501)):
            self.assertEqual(app.answer("/api/briefing", query)[0], code, query)
