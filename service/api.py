"""Versioned local API for saved scenarios. Also serves the no-install dashboard routes."""
from typing import Annotated, Literal
from uuid import UUID

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

import app as dashboard
import scenario
from materials import ConfigError
from service import db

MAX_BODY = 8 * 1024
WAIT_MS = 5000  # Longest wait for one database statement, including locks.
Text = lambda n: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=n)]

# The built-in docs pages load scripts from a CDN, so they stay off.
api = FastAPI(title="Forgepoint", version="1", docs_url=None, redoc_url=None, openapi_url="/api/v1/openapi.json")


class NewScenario(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: Text(80)
    order: Text(40)
    delay: int = Field(ge=0, le=60)
    hold: bool = False
    materials: bool = False
    source: Literal["curated", "import"] = "curated"
    import_snapshot: Text(64) | None = None
    option: Text(40) | None = None
    witness: int | None = Field(default=None, ge=0, le=200)

    @model_validator(mode="after")
    def check(self):
        if "\x00" in self.name + self.order + (self.option or "") + (self.import_snapshot or ""):
            raise ValueError("Text cannot contain null characters")
        if (self.source == "import") != (self.import_snapshot is not None):
            raise ValueError("Send import_snapshot only with source import")
        if self.hold and self.witness is not None:
            raise ValueError("Use either the simulated hold or signed events")
        if self.option:
            self.materials = True
        return self


@api.middleware("http")
async def local_only(request: Request, call_next):
    port = request.scope["server"][1]
    names = (f"127.0.0.1:{port}", f"localhost:{port}")
    origin = request.headers.get("origin")
    if request.headers.getlist("host") not in ([names[0]], [names[1]]):
        response = JSONResponse({"detail": "Open the dashboard at 127.0.0.1"}, 421)
    elif origin is not None and origin not in [f"http://{n}" for n in names]:
        response = JSONResponse({"detail": "Requests from other sites are refused"}, 403)
    elif request.method == "POST" and request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
        response = JSONResponse({"detail": "Send JSON"}, 415)
    elif request.method == "POST" and not request.headers.get("content-length", "").isdigit():
        response = JSONResponse({"detail": "Content-Length is required"}, 411)
    elif request.method == "POST" and int(request.headers["content-length"]) > MAX_BODY:
        response = JSONResponse({"detail": "Request is too large"}, 413)
    else:
        response = await call_next(request)
    for key, value in dashboard.HEADERS.items():
        response.headers[key] = value
    return response


@api.exception_handler(psycopg.OperationalError)
def database_down(request, exc):
    print(f"Database error: {ascii(str(exc))}", flush=True)
    return JSONResponse({"detail": "The database is unavailable. Check PostgreSQL and the server terminal"}, 503)


def connection():
    with db.connect() as conn:
        conn.execute("SELECT set_config('statement_timeout', %s, false)", [str(WAIT_MS)])
        yield conn


Conn = Annotated[psycopg.Connection, Depends(connection)]


def view(row, full=False):
    out = {k: row[k] for k in ("id", "name", "created_at", "engine", "snapshot", "inputs", "result_sha256")}
    out.update(option=row["result"].get("option"), deliveries=scenario.deliveries(row["result"]))
    if full:
        out.update(files=row["files"], result=row["result"])
    return out


def load(conn, key):
    row = db.find(conn, key)
    if not row:
        raise HTTPException(404, "No saved scenario has this ID")
    return row


@api.get("/api/v1/status")
def status(conn: Conn):
    conn.execute("SELECT 1")
    return dict(saving=True, engine=scenario.engine_version())


@api.post("/api/v1/scenarios", status_code=201)
def create(body: NewScenario, conn: Conn):
    inputs = body.model_dump(exclude={"name"})
    files = scenario.read_files()
    try:
        result = scenario.run(inputs, files)
    except scenario.Stale as exc:
        raise HTTPException(409, str(exc)) from None
    except ConfigError as exc:
        print(f"Setup file error: {ascii(str(exc))}")
        raise HTTPException(500, "Setup files are invalid. See the server terminal") from None
    except scenario.NotPossible as exc:
        raise HTTPException(422, str(exc)) from None
    except (ValueError, KeyError, TypeError):
        raise HTTPException(422, "Check scenario inputs or data files") from None
    return view(load(conn, db.save(conn, body.name, inputs, files, result)))


@api.get("/api/v1/scenarios")
def index(conn: Conn, limit: Annotated[int, Query(ge=1, le=100)] = 50):
    return dict(scenarios=[view(r) for r in db.recent(conn, limit)])


@api.get("/api/v1/scenarios/{key}")
def show(key: UUID, conn: Conn):
    return view(load(conn, key), full=True)


@api.get("/api/v1/scenarios/{key}/replay")
def replay(key: UUID, conn: Conn):
    """Recompute from the stored files with the current engine. Saves nothing."""
    row = load(conn, key)
    now = scenario.engine_version()
    try:
        digest, problem = scenario.result_digest(scenario.run(row["inputs"], db.contents(conn, row["snapshot"]))), None
    except (ValueError, KeyError, TypeError) as exc:
        digest, problem = None, f"The current engine cannot run it ({type(exc).__name__})"
    current = scenario.digests(scenario.read_files())
    return dict(matches=digest == row["result_sha256"], problem=problem, saved_engine=row["engine"], current_engine=now,
                same_engine=now == row["engine"], files_changed_since=sorted(k for k in {*current, *row["files"]} if current.get(k) != row["files"].get(k)))


@api.get("/api/v1/scenarios/{left}/diff/{right}")
def compare(left: UUID, right: UUID, conn: Conn):
    a, b = load(conn, left), load(conn, right)
    return dict(left=dict(id=a["id"], name=a["name"]), right=dict(id=b["id"], name=b["name"]), **scenario.diff(a, b))


@api.get("/{path:path}")
def existing(path: str, request: Request):
    """The same responses as app.py, from the same code."""
    status, mime, body = dashboard.answer("/" + path, request.url.query)
    if status != 200:
        raise HTTPException(status, body)
    return Response(body, media_type=mime)
