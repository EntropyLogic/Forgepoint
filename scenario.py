"""Run, replay and compare whole scenarios from an exact set of input files.

A scenario is input files + overrides + engine version. This module has no
database or web code, so the result can be checked anywhere.
"""
import hashlib
import json
from contextlib import contextmanager
from datetime import date
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

from engine import DATA, simulate
from importer import INBOUND, canonical_json, run_import
from materials import STOCK
import witness
from recovery import RECOVERY, compare, read_options

HERE = Path(__file__).parent
FOLDERS = {"data": DATA, "stock": STOCK, "inbound": INBOUND, "recovery": RECOVERY, "witness": witness.WITNESS}
VERSION = "m5.0"
INPUTS = ("order", "delay", "hold", "materials", "source", "import_snapshot", "option", "witness")
LATER = {"witness": None}  # Inputs added after the first saved scenarios, with what their absence means.


class Stale(ValueError):
    """The planner reviewed different import files from the ones on disk."""


class NotPossible(ValueError):
    """The chosen recovery option cannot be carried out in this scenario."""


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def code_version():
    """The label plus a hash of the calculation code, so a silent edit still shows."""
    code = b"".join((HERE / f"{n}.py").read_bytes().replace(b"\r\n", b"\n") for n in ("engine", "importer", "materials", "recovery", "scenario", "witness"))
    return f"{VERSION}+{sha(code)[:12]}"


# Read once at import, so a file edited later cannot be credited to the running code.
ENGINE = code_version()


def engine_version():
    return ENGINE


def read_files():
    """Every input file as exact bytes. The replay record is an output, so it is left out."""
    files = {}
    for name, root in FOLDERS.items():
        for path in sorted(root.rglob("*")):
            key = f"{name}/{path.relative_to(root).as_posix()}"
            if path.is_file() and path.suffix in (".csv", ".json") and key != "inbound/replay.json":
                files[key] = path.read_bytes()
    return files


def digests(files):
    return {k: sha(v) for k, v in sorted(files.items())}


def snapshot_id(files):
    return sha(canonical_json(digests(files)).encode())


@contextmanager
def laid_out(inputs, files):
    """Write the given bytes to a temporary folder and check the import and signed events there."""
    with TemporaryDirectory() as tmp:
        base = Path(tmp)
        for name in FOLDERS:
            (base / name).mkdir()
        for key, raw in files.items():
            parts = PurePosixPath(key).parts
            if parts[0] not in FOLDERS or ".." in parts:
                raise ValueError(f"Unexpected input path {key}")
            path = base.joinpath(*parts)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        imported = None
        if inputs["source"] == "import":
            imported = run_import(base / "inbound", base / "data", base / "stock")
            if imported["snapshot"] != inputs["import_snapshot"]:
                raise Stale("Import files changed since your review. Open Import review first")
        signed = witness.assess(inputs["witness"], base / "witness") if inputs["witness"] is not None else None
        yield base, imported, signed


def run(inputs, files):
    """Compute from the given bytes only, never from the working folders."""
    inputs = {**LATER, **inputs}
    if set(inputs) != set(INPUTS):
        raise ValueError("Scenario inputs are incomplete")
    with laid_out(inputs, files) as (base, imported, signed):
        data, stock = base / "data", base / "stock"
        action = None
        if inputs["option"]:
            shown = compare(inputs["order"], inputs["delay"], inputs["hold"], imported, data, stock, base / "recovery", signed)
            choice = next((o for o in shown["options"] if o["id"] == inputs["option"] and o["id"] != "WAIT"), None)
            if not choice:
                raise NotPossible(f"There is no recovery option called {inputs['option']}")
            if not choice["feasible"]:
                raise NotPossible("; ".join(r["message"] for r in choice["reasons"]))
            action = next(o for o in read_options(base / "recovery")[0] if o["id"] == inputs["option"])
        result = simulate(inputs["order"], inputs["delay"], inputs["hold"], root=data, imported=imported,
                          materials=inputs["materials"] or bool(action), stock=stock, recovery=action, signed=signed)
        if action:
            result["option"] = {k: choice[k] for k in ("id", "name", "cost", "currency", "actions")}
    return json.loads(json.dumps(result, default=str))


def result_digest(result):
    return sha(canonical_json(result).encode())


def deliveries(result):
    keys = ("id", "name", "due", "forecast", "late", "status", "evidence")
    return sorted(({k: n[k] for k in keys} for n in result["nodes"] if n["due"]), key=lambda n: n["id"])


def diff(left, right):
    """What changed from left to right. Each side has inputs, files, engine and result."""

    a, b = ({n["id"]: n for n in side["result"]["nodes"]} for side in (left, right))
    changes = []
    for key in [*a, *(k for k in b if k not in a)]:
        x, y = a.get(key), b.get(key)
        pair = [{k: n[k] for k in ("forecast", "late", "status")} if n else None for n in (x, y)]
        if pair[0] == pair[1]:
            continue
        known = x and y and x["forecast"] and y["forecast"]
        changes.append(dict(id=key, name=(x or y)["name"], delivery=bool((x or y)["due"]), left=pair[0], right=pair[1],
                            days=(date.fromisoformat(y["forecast"]) - date.fromisoformat(x["forecast"])).days if known else None))
    files = sorted(k for k in {*left["files"], *right["files"]} if left["files"].get(k) != right["files"].get(k))
    a, b = ({**LATER, **side["inputs"]} for side in (left, right))
    inputs = [dict(input=k, left=a[k], right=b[k]) for k in INPUTS if a[k] != b[k]]
    return dict(inputs=inputs, files=files, same_engine=left["engine"] == right["engine"], changes=changes)
