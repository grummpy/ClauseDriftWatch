"""Tiny local web server (stdlib only). Serves on 127.0.0.1 only."""
from __future__ import annotations

import json
import mimetypes
import socket
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

MAX_BODY = 60 * 1024 * 1024


class Response:
    def __init__(self, body, status=200, content_type="application/json"):
        self.body = body
        self.status = status
        self.content_type = content_type


class App:
    def __init__(self, static_dir: Path):
        self.static_dir = Path(static_dir)
        self.routes: dict[tuple[str, str], callable] = {}

    def route(self, method: str, path: str):
        def deco(fn):
            self.routes[(method.upper(), path)] = fn
            return fn
        return deco

    def handler_class(self):
        app = self

        class Handler(BaseHTTPRequestHandler):
            server_version = "LocalApp/1.0"

            def log_message(self, fmt, *args):  # keep the console quiet
                pass

            def _send(self, resp: Response):
                body = resp.body
                if isinstance(body, (dict, list)):
                    body = json.dumps(body, indent=1, default=str).encode()
                elif isinstance(body, str):
                    body = body.encode()
                self.send_response(resp.status)
                self.send_header("Content-Type", resp.content_type)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def _dispatch(self, method):
                url = urlparse(self.path)
                fn = app.routes.get((method, url.path))
                if fn is None and method == "GET":
                    return self._static(url.path)
                if fn is None:
                    return self._send(Response({"error": "not found"}, 404))
                length = int(self.headers.get("Content-Length") or 0)
                if length > MAX_BODY:
                    return self._send(Response({"error": "upload too large"}, 413))
                raw = self.rfile.read(length) if length else b""
                payload = {}
                if raw:
                    try:
                        payload = json.loads(raw)
                    except ValueError:
                        return self._send(Response({"error": "body must be JSON"}, 400))
                query = {k: v[-1] for k, v in parse_qs(url.query).items()}
                try:
                    out = fn(query=query, body=payload)
                except ValueError as exc:
                    return self._send(Response({"error": str(exc)}, 400))
                except Exception as exc:  # surface errors to the UI instead of hanging
                    return self._send(Response({"error": f"{type(exc).__name__}: {exc}"}, 500))
                if not isinstance(out, Response):
                    out = Response(out)
                self._send(out)

            def _static(self, path):
                rel = "index.html" if path in ("/", "") else path.lstrip("/")
                target = (app.static_dir / rel).resolve()
                if app.static_dir.resolve() not in target.parents and target != app.static_dir.resolve():
                    return self._send(Response({"error": "forbidden"}, 403))
                if not target.is_file():
                    return self._send(Response({"error": "not found"}, 404))
                ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
                self._send(Response(target.read_bytes(), 200, ctype))

            def do_GET(self):
                self._dispatch("GET")

            def do_POST(self):
                self._dispatch("POST")

        return Handler


def pick_port(preferred: int) -> int:
    for port in (preferred, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return s.getsockname()[1]
            except OSError:
                continue
    raise RuntimeError("no free port")


def make_server(app: App, port: int = 0) -> ThreadingHTTPServer:
    return ThreadingHTTPServer(("127.0.0.1", port), app.handler_class())


def serve(app: App, name: str, preferred_port: int, open_browser: bool = True, port: int | None = None):
    port = pick_port(preferred_port if port is None else port)
    httpd = make_server(app, port)
    url = f"http://127.0.0.1:{port}/"
    print(f"{name} is running at {url}  (press Ctrl+C to stop)")
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        httpd.server_close()
