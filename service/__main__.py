"""python -m service migrate | python -m service"""
import sys

import psycopg
import uvicorn

from service import db

PORT = 8766


def main(argv):
    if argv not in ([], ["migrate"]):
        print("Usage: python -m service [migrate]", file=sys.stderr)
        return 2
    try:
        with db.connect() as conn:
            if argv:
                print("Applied: " + (", ".join(db.migrate(conn)) or "nothing, already up to date"))
                return 0
            if db.pending(conn):
                print("The database needs an update. Run: python -m service migrate", file=sys.stderr)
                return 1
    except psycopg.OperationalError as exc:
        print(f"Cannot reach PostgreSQL. Is it running, and does the database exist?\n{exc}", file=sys.stderr)
        return 1
    except db.MigrationError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"Forgepoint with saved scenarios • http://127.0.0.1:{PORT}")
    uvicorn.run("service.api:api", host="127.0.0.1", port=PORT, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
