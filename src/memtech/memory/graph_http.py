"""Serve the read-only explorer on loopback, scoped to URLs issued by local clients."""

from __future__ import annotations

import errno
import json
import secrets
import threading
import time
import webbrowser
from collections import deque
from contextlib import contextmanager, suppress
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from memtech.memory.graph_ui import Graph, Live

WEB = Path(__file__).with_name("graph_web")
SCRIPTS = ("model.js", "render.js", "force.js", "atlas.js", "app.js")
ASSETS = dict.fromkeys(SCRIPTS, "text/javascript")
ASSETS.update({"space.wasm": "application/wasm", "style.css": "text/css"})
HTML = "text/html; charset=utf-8"
JSON = "application/json"
PORT = 8765
PREFIX = "/graph/"
LANDING = b"""<!doctype html>
<html lang="en"><meta charset="utf-8"><title>memtech graph</title>
<h1>Open your memory graph</h1>
<p>Run <code>memtech-service graph</code> from a project directory,
or use <code>/memtech:graph</code> in Claude Code.</p></html>
"""


def encode(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()


class Feed:
    def __init__(self, name, *, path=None, snapshot=None):
        self.name = name
        self.live = Live(path) if path is not None else None
        self.snapshot = snapshot
        self.graph = Graph({}, ())
        self.version = 1
        self.changes = deque(maxlen=12)
        self.lock = threading.Lock()
        self.last = float("-inf")
        self.error = False

    def refresh(self):
        # Share one metadata check per interval across tabs. Idle views don't poll.
        with self.lock:
            if self.snapshot is not None:
                self.graph = self.snapshot()
                self.snapshot = None
            if self.live is None or time.monotonic() - self.last < 0.7:
                return
            self.last = time.monotonic()
            try:
                updated = self.live.poll()
            except (OSError, ValueError, KeyError, TypeError):
                self.error = True  # keep the last good graph and retry after a racing write
                return
            self.error = False
            if updated is None:
                return
            diff = updated.delta(self.graph)
            if diff["nodes"] or diff["links"] or diff["removed"] or diff["unlinked"]:
                self.version += 1
                self.changes.append((self.version, encode(diff)))
            self.graph = updated

    def events(self, since):
        with self.lock:
            if since == self.version:
                return []
            if self.changes and self.changes[0][0] - 1 <= since < self.version:
                return [(v, b) for v, b in self.changes if v > since]
            return [(self.version, encode(self.graph.delta()))]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass  # keep local view keys, searches and node names out of logs

    def headers_for(self, mime, size=None):
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; object-src 'none'; "
            "frame-ancestors 'none'; script-src 'self' 'wasm-unsafe-eval'; "
            "style-src 'self' 'unsafe-inline'; img-src 'self' data:",
        )
        if size is not None:
            self.send_header("Content-Length", str(size))
        self.end_headers()

    def stream(self, feed):
        self.headers_for("text/event-stream")
        # Always resync on reconnect, including after a process restart.
        version, last, warned = 0, 0, None
        while not self.server.stopped.is_set():
            feed.refresh()
            updates = feed.events(version)
            for next_version, body in updates:
                version = next_version
                self.wfile.write(b"data: " + body + b"\n\n")
            if warned != feed.error or time.monotonic() - last > 12:
                warned = feed.error
                self.wfile.write(
                    b"event: status\ndata: " + (b"stale" if warned else b"live") + b"\n\n"
                )
                last = time.monotonic()
            elif not updates:
                self.wfile.write(b":\n\n")  # detect a closed tab on the next write
            self.wfile.flush()
            self.server.stopped.wait(0.8)

    def redirect(self, path):
        self.send_response(308)
        self.send_header("Location", path)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()

    def do_GET(self):
        port = self.server.server_port
        host = self.headers.get("Host")
        if (
            host not in {f"127.0.0.1:{port}", f"localhost:{port}"}
            or self.headers.get("Sec-Fetch-Site") not in (None, "none", "same-origin")
            or self.headers.get("Origin") not in (None, f"http://{host}")
        ):
            self.send_error(403)
            return
        req = urlsplit(self.path)
        if req.path == PREFIX.rstrip("/"):
            return self.redirect(PREFIX)
        view, sep, route = req.path.removeprefix(PREFIX).partition("/")
        try:
            if req.path == PREFIX:
                data, mime = LANDING, HTML
            elif not req.path.startswith(PREFIX) or view not in self.server.views:
                return self.send_error(404)
            elif not sep:
                return self.redirect(req.path + "/")
            else:
                feed = self.server.views[view]
                if not route:
                    data, mime = (WEB / "index.html").read_bytes(), HTML
                elif route in ASSETS:
                    data, mime = (WEB / route).read_bytes(), ASSETS[route]
                elif route == "api/info":
                    data, mime = encode({"live": bool(feed.live), "name": feed.name}), JSON
                elif route == "api/events" and feed.live:
                    return self.stream(feed)
                elif route in {"api/index", "api/detail", "api/find"}:
                    feed.refresh()
                    graph = feed.graph
                    params = parse_qs(req.query)
                    if route == "api/index":
                        body = graph.delta()
                    elif route == "api/detail":
                        body = asdict(graph.nodes[params["id"][0]])
                    else:
                        body = list(graph.matches(params["q"][0]))
                    data, mime = encode(body), JSON
                else:
                    return self.send_error(404)
            self.headers_for(mime, len(data))
            self.wfile.write(data)
        except KeyError:
            self.send_error(404)
        except (ConnectionError, TimeoutError):
            pass


class GraphServer(ThreadingHTTPServer):
    def __init__(self, port):
        self.views = {}
        self.projects = {}
        self.stopped = threading.Event()
        self.registration = threading.Lock()
        super().__init__(("127.0.0.1", port), Handler)

    def register(self, name, *, path=None, snapshot=None):
        # Called from a trusted local process or the private Unix socket, never from HTTP.
        with self.registration:
            key = self.projects.get(path)
            if key is None:
                key = secrets.token_urlsafe(24)
                self.views[key] = Feed(name, path=path, snapshot=snapshot)
                self.projects[path] = key
        return f"http://127.0.0.1:{self.server_port}{PREFIX}{key}/"

    def get_request(self):
        conn, peer = super().get_request()
        conn.settimeout(5)
        return conn, peer


@contextmanager
def running(port=0, *, fallback=False):
    try:
        server = GraphServer(port)
    except OSError as error:
        if not fallback or error.errno != errno.EADDRINUSE:
            raise
        server = GraphServer(0)
    with server:
        worker = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1})
        worker.start()
        try:
            yield server
        finally:
            server.stopped.set()
            server.shutdown()
            worker.join()


def open_browser(url):
    # Callers also provide the URL for headless systems.
    with suppress(OSError, webbrowser.Error):
        webbrowser.open(url, new=2)
