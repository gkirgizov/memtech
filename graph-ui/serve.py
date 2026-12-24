"""Serve a local development graph or export the self-contained BEAM demo."""

from __future__ import annotations

import argparse
import base64
import os
from contextlib import suppress
from html import escape
from pathlib import Path

from graph import HERE, SNAPSHOT, demo, snapshot

from memtech.memory.graph_http import PORT, SCRIPTS, WEB, running
from memtech.memory.service import project


def page(archive=SNAPSHOT, name="BEAM 1M"):
    if archive == SNAPSHOT and not archive.exists():
        snapshot()
    html = (WEB / "index.html").read_text()
    html = html.replace(
        'data-source="server"', f'data-source="snapshot" data-name="{escape(name, quote=True)}"'
    )
    html = html.replace(
        '<link rel="stylesheet" href="style.css">',
        f"<style>{(WEB / 'style.css').read_text()}</style>",
    )
    scripts = []
    for name, path in (("wasm", WEB / "space.wasm"), ("archive", archive)):
        data = base64.b64encode(path.read_bytes()).decode()
        scripts.append(f'<script id="{name}" type="application/octet-stream">{data}</script>')
    for name in SCRIPTS:
        html = html.replace(f'<script defer src="{name}"></script>', "")
        scripts.append(f"<script>{(WEB / name).read_text()}</script>")
    return html.replace("</body>", "\n".join(scripts) + "\n</body>").encode()


def shared_project(root: Path):
    home = Path(os.environ.get("MEMTECH_HOME") or Path.home() / ".memtech")
    return home / "projects" / project(str(root.resolve()))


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
    parser.add_argument("--port", type=int, default=PORT)
    args = parser.parse_args()
    if args.export:
        out = HERE / "snapshots" / "memtech.html"
        out.write_bytes(page())
        print(out)
        return
    if args.store and not args.store.is_dir():
        parser.error("No project store at this path")
    if args.live and not args.live.is_dir():
        parser.error("No repository at this path")
    path = shared_project(args.live) if args.live else args.store
    name = args.live.resolve().name if args.live else ("Project" if path else "BEAM 1M")
    with running(args.port) as server:
        print(server.register(name, path=path, snapshot=demo if path is None else None), flush=True)
        with suppress(KeyboardInterrupt):
            server.stopped.wait()


if __name__ == "__main__":
    main()
