"""Saved scenarios against a real PostgreSQL. Uses a temporary database it creates and drops.

Skipped when the optional packages or PostgreSQL are missing. Set
FORGEPOINT_REQUIRE_DB=1 to fail instead of skipping.
"""
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from unittest import SkipTest, TestCase
from unittest.mock import patch
from uuid import uuid4

import scenario
from importer import run_import

REQUIRED = os.environ.get("FORGEPOINT_REQUIRE_DB") == "1"
ADMIN = os.environ.get("FORGEPOINT_TEST_ADMIN_URL", "postgresql://127.0.0.1/postgres")
URL = "http://127.0.0.1:8766"
NAME = f"forgepoint_test_{uuid4().hex[:12]}"
try:
    import psycopg
    from fastapi.testclient import TestClient
    from psycopg.conninfo import make_conninfo
    from service import db
    from service.api import api
except ImportError as exc:
    if REQUIRED:
        raise
    psycopg, MISSING = None, str(exc)


def setUpModule():
    if not psycopg:
        raise SkipTest(f"Service packages are not installed: {MISSING}")
    try:
        with psycopg.connect(ADMIN, autocommit=True, connect_timeout=3) as conn:
            conn.execute(f'CREATE DATABASE "{NAME}"')
    except psycopg.OperationalError as exc:
        if REQUIRED:
            raise
        raise SkipTest(f"PostgreSQL is not available: {exc}") from None
    os.environ["FORGEPOINT_DATABASE_URL"] = make_conninfo(ADMIN, dbname=NAME)


def tearDownModule():
    os.environ.pop("FORGEPOINT_DATABASE_URL", None)
    with psycopg.connect(ADMIN, autocommit=True) as conn:
        conn.execute(f'DROP DATABASE "{NAME}" WITH (FORCE)')


class MigrationTests(TestCase):
    def setUp(self):
        # Each test gets its own schema, so the order of tests does not matter.
        self.conn = db.connect()
        self.addCleanup(self.conn.close)
        self.conn.autocommit = True
        schema = f"m_{uuid4().hex[:8]}"
        self.conn.execute(f"CREATE SCHEMA {schema}")
        self.conn.execute(f"SET search_path TO {schema}")
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = copytree(db.MIGRATIONS, Path(tmp.name) / "migrations")

    def test_runs_once_in_order(self):
        self.assertEqual(db.migrate(self.conn, self.root), ["0001_scenarios", "0002_append_only"])
        self.assertEqual(db.migrate(self.conn, self.root), [])

    def test_failure_leaves_nothing_behind(self):
        (self.root / "0003_bad.sql").write_text("CREATE TABLE half (id int); SELECT nonsense;")
        with self.assertRaises(psycopg.Error):
            db.migrate(self.conn, self.root)
        self.assertIsNone(self.conn.execute("SELECT to_regclass('scenario') AS t").fetchone()["t"])

    def test_edited_or_unknown_migrations_are_refused(self):
        db.migrate(self.conn, self.root)
        path = self.root / "0002_append_only.sql"
        original = path.read_bytes()
        path.write_bytes(original + b"-- edit\n")
        with self.assertRaises(db.MigrationError):
            db.migrate(self.conn, self.root)
        path.unlink()
        with self.assertRaises(db.MigrationError):
            db.pending(self.conn, self.root)


class ApiTests(TestCase):
    @classmethod
    def setUpClass(cls):
        with db.connect() as conn:
            db.migrate(conn)

    def setUp(self):
        self.client = TestClient(api, base_url=URL)

    def save(self, code=201, **kw):
        r = self.client.post("/api/v1/scenarios", json={"name": "Test", "order": "PO-71", "delay": 14, **kw})
        self.assertEqual(r.status_code, code, r.text)
        return r.json()

    def path(self, saved, tail=""):
        return self.client.get(f"/api/v1/scenarios/{saved['id']}{tail}")

    def test_save_and_read_back(self):
        saved = self.save(name="  Monday standup  ")
        self.assertEqual([d["late"] for d in saved["deliveries"]], [9, 4, 0])
        full = self.path(saved).json()
        self.assertEqual((full["name"], full["engine"]), ("Monday standup", scenario.engine_version()))
        self.assertEqual(scenario.result_digest(full["result"]), full["result_sha256"])
        self.assertIn(saved["id"], [s["id"] for s in self.client.get("/api/v1/scenarios?limit=100").json()["scenarios"]])

    def test_identical_files_are_stored_once(self):
        self.save()
        count = lambda: conn.execute("SELECT (SELECT count(*) FROM input_file) AS f, (SELECT count(*) FROM snapshot) AS s").fetchone()
        with db.connect() as conn:
            before = count()
            self.save(delay=3)
            self.assertEqual(count(), before)

    def test_replay_uses_stored_files_after_the_originals_change(self):
        saved = self.save()
        self.assertEqual(self.path(saved, "/replay").json()["files_changed_since"], [])
        changed = scenario.read_files()
        changed["data/orders.csv"] = changed["data/orders.csv"].replace(b"2027-01-08", b"2027-02-08")
        with patch.object(scenario, "read_files", return_value=changed):
            r = self.path(saved, "/replay").json()
            later = self.save()
        self.assertEqual((r["matches"], r["same_engine"], r["files_changed_since"]), (True, True, ["data/orders.csv"]))
        d = self.client.get(f"/api/v1/scenarios/{saved['id']}/diff/{later['id']}").json()
        self.assertEqual((d["inputs"], d["files"]), ([], ["data/orders.csv"]))
        self.assertEqual({c["id"]: c["days"] for c in d["changes"]}["SHIP-A"], 31)

    def test_replay_reports_a_different_engine_and_result(self):
        saved = self.save()
        real = scenario.simulate
        with patch.object(scenario, "ENGINE", "m9.9+other"), patch.object(scenario, "simulate", lambda *a, **k: {**real(*a, **k), "delay": -1}):
            r = self.path(saved, "/replay").json()
        self.assertEqual((r["matches"], r["same_engine"], r["current_engine"]), (False, False, "m9.9+other"))

    def test_import_and_option(self):
        snapshot = run_import()["snapshot"]
        saved = self.save(source="import", import_snapshot=snapshot, delay=0)
        self.assertEqual([d["status"] for d in saved["deliveries"]], ["Unknown", "Late", "Stable"])
        self.assertTrue(self.path(saved, "/replay").json()["matches"])
        self.save(409, source="import", import_snapshot="stale")
        option = self.save(option="O-3")
        self.assertEqual((option["inputs"]["materials"], option["option"]["cost"]), (True, "2440"))
        self.assertTrue(self.path(option, "/replay").json()["matches"])
        self.assertIn("Revision A", self.save(422, option="O-5")["detail"])

    def test_signed_events_are_saved_and_replayed(self):
        held, clear = self.save(witness=4), self.save(witness=5)
        self.assertEqual([s["deliveries"][0]["status"] for s in (held, clear)], ["Held", "Late"])
        self.assertTrue(self.path(held, "/replay").json()["matches"])
        d = self.client.get(f"/api/v1/scenarios/{held['id']}/diff/{clear['id']}").json()
        self.assertEqual(d["inputs"], [dict(input="witness", left=4, right=5)])
        self.save(422, witness=10)
        self.save(422, witness=1, hold=True)

    def test_bad_input_is_refused_and_not_saved(self):
        with db.connect() as conn:
            before = conn.execute("SELECT count(*) AS n FROM scenario").fetchone()
            for bad in (dict(name=" "), dict(name="x" * 81), dict(name="a\x00b"), dict(delay=61), dict(delay="14"), dict(delay=True), dict(hold="no"),
                        dict(order="PO-999"), dict(order="CELL"), dict(source="live"), dict(source="import"), dict(import_snapshot="x"), dict(extra=1)):
                with self.subTest(bad):
                    self.save(422, **bad)
            self.assertEqual(conn.execute("SELECT count(*) AS n FROM scenario").fetchone(), before)

    def test_saved_rows_cannot_change(self):
        self.save()
        for table in ("scenario", "snapshot", "snapshot_file", "input_file"):
            for statement in (f"DELETE FROM {table}", f"TRUNCATE {table} CASCADE", f"UPDATE {table} SET {'sha256 = sha256' if 'file' in table else 'id = id'}"):
                with self.subTest(statement), db.connect() as conn, self.assertRaises(psycopg.errors.RaiseException):
                    conn.execute(statement)

    def test_database_checks_file_hashes(self):
        with db.connect() as conn, self.assertRaises(psycopg.errors.CheckViolation):
            conn.execute("INSERT INTO input_file VALUES (%s, %s)", ["0" * 64, b"x"])

    def test_missing_ids_and_routes(self):
        known = self.save()["id"]
        for path in (f"scenarios/{uuid4()}", f"scenarios/{uuid4()}/replay", f"scenarios/{known}/diff/{uuid4()}", "other"):
            self.assertEqual(self.client.get(f"/api/v1/{path}").status_code, 404)
        self.assertEqual(self.client.get("/api/v1/scenarios/nope").status_code, 422)
        self.assertEqual(self.client.get("/api/v1/scenarios?limit=101").status_code, 422)
        self.assertEqual(self.client.delete(f"/api/v1/scenarios/{known}").status_code, 405)

    def test_other_sites_are_refused(self):
        body = {"name": "x", "order": "PO-71", "delay": 1}
        post = lambda **h: self.client.post("/api/v1/scenarios", json=body, headers=h).status_code
        self.assertEqual(post(host="evil.example"), 421)
        self.assertEqual(post(origin="http://evil.example"), 403)
        self.assertEqual(post(origin="null"), 403)
        self.assertEqual(post(**{"content-type": "text/plain"}), 415)
        self.assertEqual(post(origin=URL), 201)
        self.assertEqual(self.client.post("/api/v1/scenarios", json={**body, "name": "x" * 9000}).status_code, 413)

    def test_database_failure_is_explained(self):
        with patch.dict(os.environ, FORGEPOINT_DATABASE_URL="postgresql://127.0.0.1:1/none"):
            with redirect_stdout(StringIO()) as terminal:
                r = self.client.get("/api/v1/status")
            self.assertEqual(self.client.get("/api/scenario").status_code, 200)
        self.assertEqual(r.status_code, 503)
        self.assertIn("Database error", terminal.getvalue())
        self.assertNotIn("127.0.0.1:1", r.text)

    def test_a_locked_table_gives_up(self):
        with db.connect() as other, patch("service.api.WAIT_MS", 200), redirect_stdout(StringIO()):
            other.execute("LOCK TABLE scenario")
            self.save(503)
        self.save()

    def test_saves_at_the_same_time(self):
        with ThreadPoolExecutor(8) as pool:
            saved = list(pool.map(lambda n: self.save(delay=n), range(24)))
        self.assertEqual(len({s["id"] for s in saved}), 24)
        self.assertEqual([s["inputs"]["delay"] for s in saved], list(range(24)))

    def test_dashboard_routes_match_app(self):
        import app
        for path, query in (("/", ""), ("/brand/icon.svg", ""), ("/brand/geist.woff2", ""), ("/api/scenario", "delay=5"), ("/api/import", ""), ("/api/recovery", "delay=0")):
            r = self.client.get(path + ("?" + query if query else ""))
            self.assertEqual((r.status_code, r.content), (200, app.answer(path, query)[2]))
            self.assertEqual(r.headers["content-security-policy"], app.HEADERS["Content-Security-Policy"])
        self.assertEqual(self.client.get("/api/scenario?delay=61").status_code, 400)
        self.assertTrue(self.client.get("/api/v1/status").json()["saving"])
