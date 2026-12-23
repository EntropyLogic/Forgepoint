"""Signed event rules. Skipped without the cryptography package unless FORGEPOINT_REQUIRE_DB=1."""
import base64
import json
import os
from itertools import permutations
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from unittest import SkipTest, TestCase
from unittest.mock import patch

import app
import scenario
import witness
from engine import simulate
from materials import ConfigError
from recovery import compare

if witness.AVAILABLE:
    from tests.witness_fixtures import payload, roster, seal, story
elif os.environ.get("FORGEPOINT_REQUIRE_DB") == "1":
    raise ImportError("cryptography is required")


class WithoutPackageTests(TestCase):
    def test_nothing_is_treated_as_verified(self):
        with patch.object(witness, "AVAILABLE", False):
            self.assertEqual(json.loads(app.answer("/api/witness", "")[2]), {"available": False})
            self.assertEqual(app.answer("/api/scenario", "witness=9")[0], 501)
            self.assertEqual(app.answer("/api/scenario", "")[0], 200)


class SignedCase(TestCase):
    def setUp(self):
        if not witness.AVAILABLE:
            raise SkipTest("cryptography is not installed")
        self.packages = witness.read_packages((witness.WITNESS / "packages.csv").read_bytes())

    def judge(self, *envelopes, **roster_changes):
        trust = witness.read_trust(json.dumps(roster(**roster_changes)).encode())
        return witness.evaluate([(f"{i}.json", raw) for i, raw in enumerate(envelopes, 1)], trust, self.packages)

    def codes(self, result, i=-1):
        return [r["code"] for r in result["events"][i]["reasons"]]

    def state(self, result, weld="W-017"):
        return next(w["status"] for w in result["welds"] if w["weld"] == weld)


class SignatureTests(SignedCase):
    def test_fixtures_match_the_generator(self):
        self.assertEqual(json.loads((witness.WITNESS / "trust.json").read_bytes()), roster())
        self.assertEqual({p.name: p.read_bytes() for p in (witness.WITNESS / "events").iterdir()}, story())

    def test_changed_bytes_fail(self):
        good = json.loads(seal(payload("SIM-1", 1)))
        body = base64.b64decode(good["payload"])
        changed = dict(good, payload=base64.b64encode(body.replace(b"W-017", b"W-031")).decode())
        self.assertEqual(self.codes(self.judge(json.dumps(changed).encode())), ["BAD_SIGNATURE"])

    def test_signature_from_another_context_or_key_fails(self):
        raw = payload("SIM-1", 1)
        for envelope in (seal(raw, context=b""), seal(raw, context=b"other\n"), seal(raw, "qa-1", signed_by="insp-1")):
            self.assertEqual(self.codes(self.judge(envelope)), ["BAD_SIGNATURE"])

    def test_untrusted_content_is_never_shown(self):
        e = self.judge(seal(payload("SIM-1", 1), "qa-1", signed_by="visitor"))["events"][0]
        self.assertEqual((e["authentic"], e["signer"], e["event"], e["decision"], e["reason"]), (False, None, None, None, None))

    def test_malformed_envelopes(self):
        good = json.loads(seal(payload("SIM-1", 1)))
        text = json.dumps(good)
        for raw in (b"", b"[]", b"\xff", b"{" * 20000, b"[" * 9000, json.dumps({**good, "x": "1"}).encode(), json.dumps({**good, "payload": "***"}).encode(),
                    json.dumps({**good, "signature": 5}).encode(), (text[:-1] + ', "key_id": "qa-1"}').encode(), b" " * 17000 + text.encode()):
            with self.subTest(raw[:30]):
                self.assertEqual(self.codes(self.judge(raw)), ["MALFORMED"])

    def test_event_cannot_bring_its_own_key(self):
        self.assertEqual(self.codes(self.judge(seal(payload("SIM-1", 1, signer="visitor"), "visitor"))), ["UNKNOWN_KEY"])

    def test_invalid_rosters_stop_everything(self):
        r = roster()
        same = dict(r, keys=[r["keys"][0], dict(r["keys"][1], public_key=r["keys"][0]["public_key"].upper())])
        for bad in ({}, [], dict(r, fixture=False), dict(r, keys=r["keys"] * 2), same, dict(r, keys=[dict(r["keys"][0], revoked="no")]),
                    dict(r, keys=[dict(r["keys"][0], may=["Approve"])]), dict(r, keys=[dict(r["keys"][0], valid_to="soon")])):
            with self.subTest(str(bad)[:50]), self.assertRaises(ConfigError):
                witness.read_trust(json.dumps(bad).encode())


class HoldTests(SignedCase):
    def setUp(self):
        super().setUp()
        self.reject = payload("SIM-1", 1)
        self.release = lambda **k: payload("SIM-2", 2, k.pop("prev", self.reject), "Release", k.pop("signer", "qa-1"), releases=k.pop("releases", "SIM-1"),
                                           at=k.pop("at", "2027-01-04T12:00:00Z"), **k)

    def test_linked_authorized_release_clears(self):
        r = self.judge(seal(self.reject), seal(self.release(), "qa-1"))
        self.assertEqual((self.state(r), r["holds"]), ("Released", []))

    def test_no_other_release_clears(self):
        cases = {
            "NOT_AUTHORIZED": (seal(self.release(signer="insp-1")), {}),
            "SIGNER_MISMATCH": (seal(self.release(signer="insp-1"), "qa-1"), {}),
            "KEY_REVOKED": (seal(self.release(), "qa-1"), dict(qa_1=dict(revoked=True))),
            "KEY_EXPIRED": (seal(self.release(), "qa-1"), dict(qa_1=dict(valid_to="2027-01-04T11:59:59Z"))),
            "REVISION_MISMATCH": (seal(self.release(revision="A"), "qa-1"), {}),
            "UNKNOWN_WELD": (seal(self.release(weld="W-999"), "qa-1"), {}),
            "BROKEN_CHAIN": (seal(self.release(prev=b"else"), "qa-1"), {}),
            "BAD_PAYLOAD": (seal(self.release(extra=1), "qa-1"), {}),
            "BAD_SIGNATURE": (seal(self.release(), "qa-1", signed_by="visitor"), {}),
        }
        for code, (envelope, changes) in cases.items():
            with self.subTest(code):
                r = self.judge(seal(self.reject), envelope, **changes)
                self.assertEqual((self.state(r), self.codes(r)), ("Held", [code]))
        for bad in (self.release(releases="SIM-9"), self.release(at="2027-01-04T07:59:59Z")):
            r = self.judge(seal(self.reject), seal(bad, "qa-1"))
            self.assertEqual((self.state(r), self.codes(r)), ("Held", ["BAD_LINK"]))

    def test_release_without_its_rejection_holds(self):
        r = self.judge(seal(self.release(), "qa-1"))
        self.assertEqual((self.state(r), self.codes(r)), ("Held", ["MISSING_PRIOR"]))

    def test_release_of_another_weld_does_not_transfer(self):
        r = self.judge(seal(self.reject), seal(payload("SIM-5", 1, weld="W-031")), seal(payload("SIM-6", 2, self.reject, "Release", "qa-1", "W-031", "SIM-1"), "qa-1"))
        self.assertEqual((self.state(r), self.state(r, "W-031")), ("Held", "Held"))

    def test_each_rejection_needs_its_own_release(self):
        second = payload("SIM-2", 2, self.reject)
        r = self.judge(seal(self.reject), seal(second), seal(payload("SIM-3", 3, second, "Release", "qa-1", releases="SIM-1"), "qa-1"))
        self.assertEqual([h["id"] for h in r["holds"]], ["SIM-2"])

    def test_replay_counts_once(self):
        one = self.judge(seal(self.reject), seal(self.release(), "qa-1"))
        again = self.judge(seal(self.reject), seal(self.release(), "qa-1"), seal(self.reject), seal(self.release(), "qa-1"))
        self.assertEqual(([w["status"] for w in one["welds"]], self.codes(again), again["events"][2]["status"]), ([w["status"] for w in again["welds"]], ["REPLAY"], "replay"))

    def test_old_release_cannot_be_reused(self):
        release = self.release()
        again = payload("SIM-3", 3, release, at="2027-01-05T08:00:00Z")
        r = self.judge(seal(self.reject), seal(release, "qa-1"), seal(again), seal(release, "qa-1"))
        self.assertEqual([h["id"] for h in r["holds"]], ["SIM-3"])

    def test_conflicts_hold_in_every_order(self):
        rival = payload("SIM-9", 2, self.reject, reason="Another crack")
        same_id = payload("SIM-2", 3, self.release(), reason="Reused ID")
        for extra in (rival, same_id):
            for order in permutations([seal(self.reject), seal(self.release(), "qa-1"), seal(extra)]):
                r = self.judge(*order)
                self.assertEqual(self.state(r), "Held")
                self.assertEqual(sum("CONFLICT" in self.codes(r, i) for i in range(3)), 2)

    def test_doubtful_signed_rejection_holds(self):
        for raw, key in ((payload("SIM-1", 1, signer="insp-0"), "insp-0"), (payload("SIM-1", 1, revision="A"), "insp-1"),
                         (payload("SIM-1", 1, reason="bad\u0000text"), "insp-1"), (payload("REVIEW-X", 1), "insp-1"), (payload("PO 71", 1), "insp-1")):
            r = self.judge(seal(raw, key))
            self.assertEqual((self.state(r), r["holds"][0]["id"]), ("Held", "REVIEW-WP-042/W-017"))

    def test_unplaced_signed_rejection_holds_what_it_could_mean(self):
        for raw, expected in ((payload("SIM-1", 1, package="WP-042", weld="W-999"), ["Held", "No accepted events"]), (payload("SIM-1", 1, weld="W-999"), ["Held", "Held"]),
                              (b"not json", ["Held", "Held"]), (payload("SIM-1", 1, weld=7), ["Held", "Held"])):
            r = self.judge(seal(raw))
            self.assertEqual([w["status"] for w in r["welds"]], expected)
        clear = self.judge(seal(self.reject), seal(self.release(), "qa-1"), seal(payload("SIM-8", 1, weld="W-999")))
        self.assertEqual(self.state(clear), "Held")

    def test_wrong_signer_cannot_hide_the_real_event(self):
        for order in permutations([seal(self.reject), seal(self.release(), "qa-1"), seal(self.release(), "insp-1")]):
            r = self.judge(*order)
            self.assertEqual((self.state(r), sorted(e["status"] for e in r["events"])), ("Released", ["accepted", "accepted", "quarantined"]))

    def test_unsigned_text_cannot_create_a_hold(self):
        r = self.judge(seal(self.reject, signed_by="visitor"), self.reject)
        self.assertEqual((self.state(r), r["holds"]), ("No accepted events", []))


class ScheduleTests(SignedCase):
    def late(self, through):
        nodes = simulate(signed=witness.assess(through))["nodes"]
        return {n["id"]: n["status"] for n in nodes if n["due"]}

    def test_story_drives_the_schedule(self):
        clear = {"SHIP-A": "Late", "SHIP-B": "Late", "SHIP-C": "Stable"}
        held = lambda key: {**clear, key: "Held"}
        self.assertEqual([self.late(n) for n in range(10)],
                         [clear, held("SHIP-A"), held("SHIP-A"), held("SHIP-A"), held("SHIP-A"), clear, held("SHIP-B"), clear, held("SHIP-B"), held("SHIP-B")])

    def test_signed_and_simulated_do_not_mix(self):
        with self.assertRaises(ValueError):
            simulate(hold=True, signed=witness.assess(0))
        self.assertEqual(app.answer("/api/scenario", "hold=1&witness=1")[0], 400)

    def test_recovery_cannot_buy_past_a_signed_hold(self):
        for o in compare(signed=witness.assess(1))["options"]:
            if o["feasible"]:
                self.assertFalse(o["meets_all"])
                self.assertEqual(o["deliveries"][0]["status"], "Held")

    def test_routes(self):
        body = json.loads(app.answer("/api/witness", "through=5")[2])
        self.assertEqual((body["available"], body["through"], body["total"]), (True, 5, 9))
        for q in ("through=10", "through=-1", "through=x", "other=1", "through=1&through=2"):
            self.assertEqual(app.answer("/api/witness", q)[0], 400, q)
        self.assertEqual(app.answer("/api/scenario", "witness=10")[0], 400)

    def test_unknown_operation_or_reused_id_stops_the_run(self):
        good = witness.assess(1)
        for bad in (dict(good, welds=[dict(good["welds"][0], operation="NOPE")]), dict(good, holds=good["holds"] * 2), dict(good, holds=[dict(good["holds"][0], id="PO-71")])):
            with self.assertRaises(ValueError):
                simulate(signed=bad)

    def test_broken_files_stop_the_run(self):
        with TemporaryDirectory() as tmp:
            root = copytree(witness.WITNESS, Path(tmp) / "w")
            (root / "trust.json").unlink()
            with self.assertRaises(ConfigError):
                witness.assess(root=root)

    def test_scenario_uses_its_stored_events(self):
        base = dict(order="PO-71", delay=14, hold=False, materials=False, source="curated", import_snapshot=None, option=None)
        files = scenario.read_files()
        status = lambda inputs, f: scenario.deliveries(scenario.run(inputs, f))[0]["status"]
        self.assertEqual(status({**base, "witness": 4}, files), "Held")
        revoked = {**files, "witness/trust.json": json.dumps(roster(qa_1=dict(revoked=True))).encode()}
        self.assertEqual((status({**base, "witness": 5}, files), status({**base, "witness": 5}, revoked)), ("Late", "Held"))
        # Scenarios saved before M5 have no witness input or files.
        old = {k: v for k, v in files.items() if not k.startswith("witness/")}
        self.assertEqual(scenario.run(base, old), scenario.run({**base, "witness": None}, files))
