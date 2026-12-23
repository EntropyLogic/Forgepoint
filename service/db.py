"""PostgreSQL connection, migrations and append-only scenario storage."""
import hashlib
import os
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

import scenario

MIGRATIONS = Path(__file__).parent / "migrations"
DEFAULT_URL = "postgresql://127.0.0.1/forgepoint"
LOCK = 4_017_004  # Any fixed number. Stops two migrations running together.


class MigrationError(RuntimeError):
    pass


def connect():
    return psycopg.connect(os.environ.get("FORGEPOINT_DATABASE_URL", DEFAULT_URL), row_factory=dict_row, connect_timeout=3)


def migration_files(root=MIGRATIONS):
    return [(p.stem, p.read_bytes().replace(b"\r\n", b"\n")) for p in sorted(root.glob("*.sql"))]


def pending(conn, root=MIGRATIONS):
    """Return migrations still to run. Refuse if an applied one was edited or removed."""
    exists = conn.execute("SELECT to_regclass('schema_migration') AS t").fetchone()["t"]
    done = {r["name"]: r["sha256"] for r in conn.execute("SELECT name, sha256 FROM schema_migration")} if exists else {}
    files = migration_files(root)
    if set(done) - {name for name, _ in files}:
        raise MigrationError("The database has migrations this code does not know. Use newer code")
    for name, raw in files:
        if name in done and done[name] != hashlib.sha256(raw).hexdigest():
            raise MigrationError(f"{name} was edited after it was applied. Add a new migration instead")
    return [(name, raw) for name, raw in files if name not in done]


def migrate(conn, root=MIGRATIONS):
    """Apply everything pending in one transaction."""
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s)", [LOCK])
        conn.execute("CREATE TABLE IF NOT EXISTS schema_migration (name text PRIMARY KEY, sha256 text NOT NULL, applied_at timestamptz NOT NULL DEFAULT now())")
        todo = pending(conn, root)
        for name, raw in todo:
            conn.execute(raw.decode())
            conn.execute("INSERT INTO schema_migration (name, sha256) VALUES (%s, %s)", [name, hashlib.sha256(raw).hexdigest()])
    return [name for name, _ in todo]


def save(conn, name, inputs, files, result):
    key, snapshot, hashes = uuid4(), scenario.snapshot_id(files), scenario.digests(files)
    with conn.transaction(), conn.cursor() as cur:
        cur.executemany("INSERT INTO input_file (sha256, content) VALUES (%s, %s) ON CONFLICT DO NOTHING", [(hashes[p], raw) for p, raw in files.items()])
        cur.execute("INSERT INTO snapshot (id) VALUES (%s) ON CONFLICT DO NOTHING", [snapshot])
        cur.executemany("INSERT INTO snapshot_file (snapshot_id, path, sha256) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING", [(snapshot, p, h) for p, h in hashes.items()])
        cur.execute("INSERT INTO scenario (id, name, engine_version, snapshot_id, inputs, result, result_sha256) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                    [key, name, scenario.engine_version(), snapshot, Jsonb(inputs), Jsonb(result), scenario.result_digest(result)])
    return key


FIELDS = "id, name, created_at, engine_version AS engine, snapshot_id AS snapshot, inputs, result, result_sha256"


def recent(conn, limit):
    return conn.execute(f"SELECT {FIELDS} FROM scenario ORDER BY created_at DESC, id LIMIT %s", [limit]).fetchall()


def find(conn, key):
    """Return one scenario with its file hashes, or None."""
    row = conn.execute(f"SELECT {FIELDS} FROM scenario WHERE id = %s", [key]).fetchone()
    if row:
        row["files"] = {r["path"]: r["sha256"] for r in conn.execute("SELECT path, sha256 FROM snapshot_file WHERE snapshot_id = %s ORDER BY path", [row["snapshot"]])}
    return row


def contents(conn, snapshot):
    return {r["path"]: r["content"] for r in conn.execute(
        "SELECT path, content FROM snapshot_file JOIN input_file USING (sha256) WHERE snapshot_id = %s ORDER BY path", [snapshot])}
