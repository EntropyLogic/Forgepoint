"""Local demo only. Serve four fixed read-only routes without exposing the working tree."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
import json
from engine import simulate
from importer import ConfigError, preview, run_import
from recovery import compare


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        # A page on another domain can point its name at loopback. Only answer to our own names.
        port = self.server.server_port
        if self.headers.get_all("Host") not in ([f"127.0.0.1:{port}"], [f"localhost:{port}"]):
            return self.send_error(421, "Open the dashboard at 127.0.0.1")
        route = urlsplit(self.path)
        if route.path == "/":
            body = Path(__file__).with_name("index.html").read_bytes()
            mime = "text/html; charset=utf-8"
        elif route.path in ("/api/scenario", "/api/recovery"):
            try:
                q = parse_qs(route.query, strict_parsing=True, max_num_fields=5)
                recovering = route.path == "/api/recovery"
                allowed = {"po", "delay", "hold", "snapshot"} | (set() if recovering else {"materials"})
                if set(q) - allowed or any(len(v)!=1 for v in q.values()):
                    raise ValueError()
                hold = q.get("hold", ["0"])[0]
                stock = q.get("materials", ["0"])[0]
                if hold not in ("0", "1") or stock not in ("0", "1"):
                    raise ValueError()
                imported = None
                if "snapshot" in q:
                    imported = run_import()
                    if imported["snapshot"] != q["snapshot"][0]:
                        return self.send_error(409, "Import files changed. Review the preview again")
                inputs = q.get("po",["PO-71"])[0], int(q.get("delay",["14"])[0]), hold=="1"
                data = compare(*inputs, imported=imported) if recovering else simulate(*inputs, imported=imported, materials=stock=="1")
                body = json.dumps(data,default=str).encode()
            except ConfigError as exc:
                print(f"Setup file error: {ascii(str(exc))}")
                return self.send_error(500, "Setup files are invalid. See the server terminal")
            except (ValueError, KeyError, OSError, TypeError):
                return self.send_error(400, "Check scenario inputs or data files")
            mime = "application/json"
        elif route.path == "/api/import":
            if route.query:
                return self.send_error(400, "The preview takes no parameters")
            try:
                body = json.dumps(preview(), default=str).encode()
            except ConfigError as exc:
                print(f"Import configuration error: {ascii(str(exc))}")
                return self.send_error(500, "Import mapping files are invalid. See the server terminal")
            except (ValueError, KeyError, OSError, TypeError):
                return self.send_error(500, "Import data could not be read")
            mime = "application/json"
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Security-Policy","default-src 'none'; connect-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    print("Forgepoint • http://127.0.0.1:8765")
    ThreadingHTTPServer(("127.0.0.1",8765), Handler).serve_forever()
