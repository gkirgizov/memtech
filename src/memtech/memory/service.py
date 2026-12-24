"""Project-scoped local memory. Hosts pass only prompts and final answers over a private socket."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import statistics
import sys
import time
from collections import Counter
from datetime import UTC, datetime
from functools import partial
from pathlib import Path

from memtech.memory import cli, store


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def project_root(cwd: str) -> Path:
    path = Path(cwd)
    if not path.is_absolute():
        raise ValueError("absolute working directory required")
    path = path.resolve()
    return next((p for p in (path, *path.parents) if (p / ".git").exists()), path)


def project(cwd: str) -> str:
    return "shared-" + digest(str(project_root(cwd)))


def record(agent, event, start, count=0, error=""):
    row = dict(
        time=time.time(),
        agent=agent,
        event=event,
        count=count,
        ms=round((time.monotonic() - start) * 1000),
        error=error,
    )
    with (store.HOME / "activity.jsonl").open("a") as out:
        out.write(json.dumps(row) + "\n")


def report():
    path = store.HOME / "activity.jsonl"
    rows = []
    if path.exists():
        with path.open() as log:
            for line in log:
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if row["time"] >= time.time() - 86400:
                    rows.append(row)
    reads = [r for r in rows if r["event"] in ("auto", "recall") and not r["error"]]
    ms = sorted(r["ms"] for r in reads)
    activity = Counter(r["agent"] + "." + r["event"] for r in rows)
    return dict(
        activity=activity,
        missing_submissions=bool(activity["grok.unpaired_stop"] and not activity["grok.prompt"]),
        errors=Counter(r["error"] for r in rows if r["error"]),
        successful_reads=len(reads),
        empty=sum(r["count"] == 0 for r in reads),
        median_ms=statistics.median(ms) if ms else None,
        p95_ms=ms[int(0.95 * len(ms))] if ms else None,
    )


def atomic(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value))
    tmp.replace(path)


async def handle(req, viewer=None):
    agent, event = req["agent"], req["event"]
    if agent not in ("codex", "grok", "claude", "mcp"):
        raise ValueError("unknown client")
    root = project_root(req["cwd"])
    name = "shared-" + digest(str(root))
    if event == "graph":
        if viewer is None:
            return {"error": "Graph viewer unavailable"}
        return {"url": viewer.register(root.name or str(root), path=store.HOME / "projects" / name)}

    from memtech.memory import graph, recall

    folder = store.HOME / "projects" / name
    folder.mkdir(parents=True, exist_ok=True)
    session = digest(agent + ":" + req.get("session", ""))
    pending = folder / (digest(session + (req.get("id") or "")) + ".pending")
    turns = folder / (session + ".json")
    start = time.monotonic()
    if event == "prompt":
        if not req["session"] or not req["text"].strip():
            return {}
        atomic(
            pending, dict(timestamp=datetime.now(UTC).isoformat(), text=req["text"], id=req["id"])
        )
        record(agent, event, start)
        if turns.exists() or not store.turns(name) or os.environ.get("MEMTECH_AUTO_RECALL") == "0":
            return {}
    elif event == "stop":
        if not pending.exists():
            if turns.exists() and json.loads(turns.read_text()).get("last_id") == req.get("id"):
                record(agent, "duplicate_stop", start)
            else:
                # Grok also emits a terminal Stop without a corresponding submission.
                if agent == "grok":
                    record(agent, "unpaired_stop", start)
                else:
                    record(agent, event, start, error="MissingPrompt")
            return {}
        item = json.loads(pending.read_text())
        if item["id"] and req["id"] and item["id"] != req["id"]:
            record(agent, event, start, error="TurnMismatch")
            return {}
        rows = json.loads(turns.read_text())["turns"] if turns.exists() else []
        rows.append(
            dict(
                session=session,
                index=len(rows),
                timestamp=item["timestamp"],
                text=item["text"],
                reply=req["text"],
            )
        )
        atomic(turns, {"turns": rows, "last_id": req["id"]})
        pending.unlink()
        record(agent, event, start, 1)
        if graph.walk_pays(store.turns(name)):
            graph.start_build(name)
        return {}
    elif event != "recall":
        raise ValueError("unknown event")
    auto = event == "prompt"
    budget = cli.INLINE - recall.units(cli.MORE) - 2 if auto else recall.BUDGET
    context, n = ("", 0)
    if store.turns(name):
        context, n = await asyncio.wait_for(
            cli._context(name, req["text"], budget), cli.HOOK_BUDGET
        )
    record(agent, "auto" if auto else "recall", start, n)
    if auto:
        if not n:
            return {}
        return {
            "hookSpecificOutput": {
                "hookEventName": "UserPromptSubmit",
                "additionalContext": context + "\n\n" + cli.MORE,
            }
        }
    return {"result": context or "No matching exchange in this project's shared memory."}


async def connection(reader, writer, viewer=None):
    start = time.monotonic()
    try:
        try:
            req = json.loads(await asyncio.wait_for(reader.readline(), 5))
            out = {"alive": True} if req == {"ping": True} else await handle(req, viewer)
        finally:
            if error := sys.exc_info()[0]:
                record("service", "request", start, error=error.__name__)
                writer.write(b'{"error":"Memory unavailable"}\n')
        writer.write(json.dumps(out).encode() + b"\n")
    finally:
        writer.close()
        await writer.wait_closed()


async def daemon():
    import fcntl

    from memtech.memory import graph_http, recall

    with (store.HOME / "service.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        key = store.HOME / "openrouter.key"
        if key.exists():
            os.environ["OPENROUTER_API_KEY"] = key.read_text().strip()
        recall._key_env()
        sock = store.HOME / "memory.sock"
        sock.unlink(missing_ok=True)
        with graph_http.running(graph_http.PORT, fallback=True) as viewer:
            async with await asyncio.start_unix_server(
                partial(connection, viewer=viewer), path=sock, limit=8 * 1024 * 1024
            ) as server:
                record("service", "start", time.monotonic())
                await server.serve_forever()


async def request(payload):
    reader, writer = await asyncio.open_unix_connection(
        store.HOME / "memory.sock", limit=1024 * 1024
    )
    try:
        writer.write(json.dumps(payload).encode() + b"\n")
        return json.loads(await asyncio.wait_for(reader.readline(), 30))
    finally:
        writer.close()
        await writer.wait_closed()


def hook_payload(agent, e):
    event = e.get("hook_event_name") or e.get("hookEventName")
    text = (
        e.get("prompt")
        if event == "UserPromptSubmit"
        else e.get("last_assistant_message") or e.get("lastAssistantMessage")
    )
    return dict(
        agent=agent,
        event={"Stop": "stop", "UserPromptSubmit": "prompt"}[event],
        session=e.get("session_id") or e.get("sessionId"),
        cwd=e["cwd"],
        id=e.get("turn_id") or e.get("promptId"),
        text=text or "",
    )


def bridge(agent):
    from mcp.server.fastmcp import FastMCP

    cwd = os.getcwd()
    server = FastMCP("memtech", instructions=cli.INSTRUCTIONS)

    @server.tool(name="recall")
    async def recall_tool(query: str) -> str:
        """Recall earlier decisions, instructions and outcomes from agents in this project."""
        out = await request(dict(agent=agent, event="recall", cwd=cwd, text=query))
        return out.get("result") or out["error"]

    @server.tool(name="open_graph")
    async def open_graph_tool() -> str:
        """Open this project’s local memory graph when the user asks to see it."""
        from memtech.memory.graph_http import open_browser

        out = await request(dict(agent=agent, event="graph", cwd=cwd))
        if "url" not in out:
            return out.get("error", "Update and restart memtech-service to open the graph.")
        await asyncio.to_thread(open_browser, out["url"])
        return out["url"]

    server.run()


def main():
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["daemon", "bridge", "hook", "graph", "daily", "stats"])
    parser.add_argument(
        "agent", nargs="?", choices=["codex", "grok", "claude", "mcp"], default="mcp"
    )
    parser.add_argument("--no-open", action="store_true", help="Print the graph URL only")
    args = parser.parse_args()
    store.private()
    if args.action == "daemon":
        asyncio.run(daemon())
    elif args.action == "bridge":
        bridge(args.agent)
    elif args.action == "graph":
        from memtech.memory.graph_http import open_browser

        try:
            out = asyncio.run(request(dict(agent=args.agent, event="graph", cwd=os.getcwd())))
        except (OSError, ValueError, TimeoutError):
            parser.exit(1, "Start memtech-service daemon before opening the graph.\n")
        if "url" not in out:
            parser.exit(1, "Update and restart memtech-service before opening the graph.\n")
        print(out["url"], flush=True)
        if not args.no_open:
            open_browser(out["url"])
    elif args.action == "hook":
        start = time.monotonic()
        try:
            out = asyncio.run(request(hook_payload(args.agent, json.load(sys.stdin))))
            if "hookSpecificOutput" in out:
                print(json.dumps(out))
        except (OSError, ValueError, KeyError, TimeoutError) as err:
            record(args.agent, "hook", start, error=type(err).__name__)
    else:
        result = report()
        pending = list((store.HOME / "projects").glob("shared-*/*.pending"))
        result["overdue_turns"] = sum(
            time.time() - p.stat().st_mtime > 3600 for p in pending if p.exists()
        )
        try:
            result["alive"] = asyncio.run(request({"ping": True})).get("alive", False)
        except (OSError, ValueError, TimeoutError):
            result["alive"] = False
        result["status"] = (
            "check"
            if not result["alive"]
            or result["errors"]
            or result["missing_submissions"]
            or result["overdue_turns"]
            else "idle"
            if not result["successful_reads"]
            else "check"
            if result["empty"] == result["successful_reads"] or result["p95_ms"] > 10000
            else "ok"
        )
        result["at"] = datetime.now(UTC).isoformat()
        if args.action == "daily":
            for p in pending:
                if p.exists() and time.time() - p.stat().st_mtime > 86400:
                    p.unlink(missing_ok=True)
            with (store.HOME / "daily.jsonl").open("a") as log:
                log.write(json.dumps(result) + "\n")
        print(json.dumps(result))


if __name__ == "__main__":
    main()
