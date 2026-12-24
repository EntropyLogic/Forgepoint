"""Local demo only. Serve fixed read-only routes without exposing the working tree."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
import json
import briefing
from engine import simulate
from importer import ConfigError, preview
from recovery import compare
import scenario
import witness

HEADERS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": "default-src 'none'; connect-src 'self'; font-src 'self'; img-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'",
}

ROOT = Path(__file__).parent
# Only these brand files are served. Nothing else in the working tree is reachable.
ASSETS = {
    "/brand/icon.svg": ("image/svg+xml", ROOT / "brand/logos/forgepoint-icon.svg"),
    "/brand/geist.woff2": ("font/woff2", ROOT / "brand/fonts/Geist-Variable.woff2"),
    "/brand/geist-mono.woff2": ("font/woff2", ROOT / "brand/fonts/GeistMono-Variable.woff2"),
}


def calculate(query, route):
    q = parse_qs(query, strict_parsing=True, max_num_fields=6)
    allowed = {"po", "delay", "hold", "snapshot", "witness"} | ({"materials"} if route == "scenario" else set())
    if set(q) - allowed or any(len(v) != 1 for v in q.values()):
        raise ValueError()
    hold, stock = q.get("hold", ["0"])[0], q.get("materials", ["0"])[0]
    if hold not in ("0", "1") or stock not in ("0", "1"):
        raise ValueError()
    inputs = q.get("po", ["PO-71"])[0], int(q.get("delay", ["14"])[0]), hold == "1"
    snapshot, through = q.get("snapshot", [None])[0], int(q["witness"][0]) if "witness" in q else None
    settings = dict(zip(("order", "delay", "hold"), inputs), source="curated" if snapshot is None else "import", import_snapshot=snapshot, witness=through)
    if route == "briefing":
        return briefing.build(settings)
    # One copy of the files per request, so an edit halfway through cannot mix two versions.
    with scenario.laid_out(settings, scenario.read_files()) as (base, imported, signed):
        where = dict(imported=imported, root=base / "data", stock=base / "stock", signed=signed)
        if route == "recovery":
            return compare(*inputs, recovery=base / "recovery", **where)
        return simulate(*inputs, materials=stock == "1", **where)


def answer(path, query):
    """Return status, content type and body. Errors carry a short message instead of a body."""
    failed = lambda code, message: (code, None, message)
    if path == "/":
        return 200, "text/html; charset=utf-8", (ROOT / "index.html").read_bytes()
    if path in ASSETS:
        mime, file = ASSETS[path]
        return 200, mime, file.read_bytes()
    if path == "/api/v1/status":
        data = dict(saving=False)
    elif path in ("/api/scenario", "/api/recovery", "/api/briefing"):
        try:
            data = calculate(query, path.removeprefix("/api/"))
        except ConfigError as exc:
            print(f"Setup file error: {ascii(str(exc))}")
            return failed(500, "Setup files are invalid. See the server terminal")
        except witness.Unavailable as exc:
            return failed(501, str(exc))
        except scenario.Stale:
            return failed(409, "Import files changed. Review the preview again")
        except (ValueError, KeyError, OSError, TypeError):
            return failed(400, "Check scenario inputs or data files")
    elif path == "/api/witness":
        try:
            q = parse_qs(query, strict_parsing=True, max_num_fields=1) if query else {}
            if set(q) - {"through"}:
                raise ValueError()
            data = dict(available=True, **witness.assess(int(q["through"][0]) if q else None)) if witness.AVAILABLE else dict(available=False)
        except ConfigError as exc:
            print(f"Witness configuration error: {ascii(str(exc))}")
            return failed(500, "Witness trust or mapping files are invalid. See the server terminal")
        except ValueError:
            return failed(400, "Choose how many received events to use")
    elif path == "/api/import":
        if query:
            return failed(400, "The preview takes no parameters")
        try:
            data = preview()
        except ConfigError as exc:
            print(f"Import configuration error: {ascii(str(exc))}")
            return failed(500, "Import mapping files are invalid. See the server terminal")
        except (ValueError, KeyError, OSError, TypeError):
            return failed(500, "Import data could not be read")
    else:
        return failed(404, "Not found")
    return 200, "application/json", json.dumps(data, default=str).encode()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        # A page on another domain can point its name at loopback. Only answer to our own names.
        port = self.server.server_port
        if self.headers.get_all("Host") not in ([f"127.0.0.1:{port}"], [f"localhost:{port}"]):
            return self.send_error(421, "Open the dashboard at 127.0.0.1")
        route = urlsplit(self.path)
        status, mime, body = answer(route.path, route.query)
        if status != 200:
            return self.send_error(status, body)
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        for key, value in HEADERS.items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    print("Forgepoint • http://127.0.0.1:8765")
    ThreadingHTTPServer(("127.0.0.1",8765), Handler).serve_forever()
