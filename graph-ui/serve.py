"""Loopback-only sidecar and offline HTML packager. No changes to the memory service."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import threading
import time
from collections import deque
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from graph import HERE, SNAPSHOT, Live, demo, snapshot

WEB = HERE / "web"
SCRIPTS = ("model.js", "render.js", "force.js", "atlas.js", "app.js")


def page(offline=False):
    html = (WEB / "index.html").read_text()
    if offline:
        if not SNAPSHOT.exists():
            snapshot()
        html = html.replace('data-source="server"', 'data-source="snapshot"')
        html = html.replace(
            '<link rel="stylesheet" href="/style.css">',
            f"<style>{(WEB / 'style.css').read_text()}</style>",
        )
        scripts = []
        for name, path in (("wasm", WEB / "space.wasm"), ("archive", SNAPSHOT)):
            data = base64.b64encode(path.read_bytes()).decode()
            scripts.append(f'<script id="{name}" type="application/octet-stream">{data}</script>')
        for name in SCRIPTS:
            html = html.replace(f'<script defer src="/{name}"></script>', "")
            scripts.append(f"<script>{(WEB / name).read_text()}</script>")
        html = html.replace("</body>", "\n".join(scripts) + "\n</body>")
    return html.encode()


def encode(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()


class Feed:
    def __init__(self, live=None):
        self.live = live
        self.graph = live.poll() if live else demo()
        self.version = 1
        self.changes = deque(maxlen=12)
        self.lock = threading.Lock()
        self.last = time.monotonic()
        self.error = False

    def refresh(self):
        # One metadata check per interval across all connected tabs. No polling without viewers.
        with self.lock:
            if not self.live or time.monotonic() - self.last < 0.7:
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
            if any(diff.values()):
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
        pass  # don't log search strings or topic titles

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
        while True:
            feed.refresh()
            for next_version, body in feed.events(version):
                version = next_version
                self.wfile.write(b"data: " + body + b"\n\n")
            if warned != feed.error or time.monotonic() - last > 12:
                warned = feed.error
                self.wfile.write(
                    b"event: status\ndata: " + (b"stale" if warned else b"live") + b"\n\n"
                )
                last = time.monotonic()
            self.wfile.flush()
            time.sleep(0.8)

    def do_GET(self):
        port = self.server.server_port
        if self.headers.get("Host") not in {
            f"127.0.0.1:{port}",
            f"localhost:{port}",
        } or self.headers.get("Sec-Fetch-Site") not in (None, "none", "same-origin"):
            self.send_error(403)
            return
        req = urlsplit(self.path)
        params = parse_qs(req.query)
        path = req.path
        feed = self.server.feed
        graph = feed.graph
        mime = "application/json"
        try:
            if path == "/":
                data, mime = page(), "text/html; charset=utf-8"
            elif path == "/api/info":
                data = encode({"live": bool(feed.live), "name": self.server.name})
            elif path == "/api/events" and feed.live:
                return self.stream(feed)
            elif path == "/api/index":
                data = encode(graph.delta())
            elif path == "/api/detail":
                data = encode(asdict(graph.nodes[params["id"][0]]))
            elif path == "/api/find":
                data = encode(list(graph.matches(params["q"][0])))
            elif path[1:] in (*SCRIPTS, "style.css", "space.wasm"):
                data = (WEB / path[1:]).read_bytes()
                mime = {".wasm": "application/wasm", ".js": "text/javascript", ".css": "text/css"}[
                    Path(path).suffix
                ]
            else:
                self.send_error(404)
                return
            self.headers_for(mime, len(data))
            self.wfile.write(data)
        except KeyError:
            self.send_error(404)
        except (ConnectionError, TimeoutError):
            pass


def shared_project(root: Path):
    """Match memtech.memory.service.project, including worktree .git files."""
    root = root.resolve()
    root = next((p for p in (root, *root.parents) if (p / ".git").exists()), root)
    home = Path(os.environ.get("MEMTECH_HOME") or Path.home() / ".memtech")
    return home / "projects" / ("shared-" + hashlib.sha256(str(root).encode()).hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--live", type=Path, metavar="REPO", help="Watch the shared service project for REPO"
    )
    modes.add_argument("--store", type=Path, help="Watch an explicit projects/<id> folder")
    modes.add_argument(
        "--export", action="store_true", help="Bundle only the BEAM demo as standalone HTML"
    )
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if args.export:
        out = HERE / "snapshots" / "memtech.html"
        out.write_bytes(page(True))
        print(out)
        return
    path = shared_project(args.live) if args.live else args.store
    if args.store and not path.is_dir():
        parser.error("No project store at this path")
    if args.live and not args.live.is_dir():
        parser.error("No repository at this path")
    feed = Feed(Live(path) if path else None)
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.feed = feed
        server.name = args.live.resolve().name if args.live else ("Project" if path else "BEAM 1M")
        print(f"http://127.0.0.1:{server.server_port}  {server.name}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
