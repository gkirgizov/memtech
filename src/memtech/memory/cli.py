"""The Claude Code plugin's MCP server and hooks, and the same recall in a terminal.

memtech-memory serve                # stdio MCP server with the `recall` tool
memtech-memory hook < event.json    # UserPromptSubmit and SessionEnd
memtech-memory recall "question"    # in a project directory
memtech-memory build -- <project>   # the memory graph, run in the background by the hooks
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from contextlib import ExitStack, asynccontextmanager
from pathlib import Path

from memtech.dmm.claude_sessions import AUTOMATED
from memtech.memory import store

HOOK_BUDGET = 25  # seconds for the first-prompt recall; Claude Code kills the hook at 60
INLINE = 10_000  # UTF-16 units of hook context Claude Code shows; it moves longer context to a file
MORE = "To search these sessions for anything else, call the memtech plugin's recall tool."
INSTRUCTIONS = (
    "This project's earlier agent sessions are stored: what the user typed and the replies "
    "they got. When the user refers to earlier work (a decision, its reason, an instruction, a "
    "result, what was left to do) that the repository does not settle, call `recall` with the "
    "question before answering, rather than guessing or searching transcript files."
)


def _project() -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())


async def _context(project: str, query: str, budget: int) -> tuple[str, int]:
    """The memory graph's walk once reading the whole history costs more and the graph is built;
    the flat filter otherwise, with a build started so the graph catches up."""
    from memtech.memory import graph, recall

    turns = store.turns(project)
    if graph.walk_pays(turns):
        if graph.complete(project, turns):
            return await graph.read(project, query, budget=budget)
        graph.start_build(project)
    return recall.render(recall.ranked(turns, await recall.score(query, turns)), budget)


async def _recall(project: str, query: str) -> str:
    from memtech.memory import recall

    if not store.turns(project):
        return "No earlier session of this project is stored yet."
    context, _ = await _context(project, query, recall.BUDGET)
    return context or "Nothing from earlier sessions in this project bears on this."


def app(project: str):
    from mcp.server.fastmcp import FastMCP

    viewer = None

    @asynccontextmanager
    async def lifespan(_server):
        nonlocal resources, viewer
        with ExitStack() as resources:
            try:
                yield
            finally:
                viewer = None

    resources = None
    server = FastMCP("memtech", instructions=INSTRUCTIONS, lifespan=lifespan)

    @server.tool(name="recall")
    async def recall_tool(query: str) -> str:
        """Search this project's earlier agent sessions for what the user said and decided.

        Returns the messages the user typed there that bear on `query`, each with the reply it
        got and the probability that it is relevant. Phrase `query` as the question to answer.
        """
        return await _recall(project, query)

    @server.tool(name="open_graph")
    async def open_graph_tool() -> str:
        """Open this Claude project’s local memory graph when the user asks to see it."""
        from memtech.memory import graph_http

        nonlocal viewer
        if viewer is None:
            viewer = resources.enter_context(graph_http.running())
        url = viewer.register(
            _project().name or "Claude Code", path=store.HOME / "projects" / project
        )
        await asyncio.to_thread(graph_http.open_browser, url)
        return url

    return server


def serve() -> None:
    app(store.project_of(_project())).run()


def _say(message: str) -> None:
    print(json.dumps({"systemMessage": f"memtech: {message}"}))


def hook() -> None:
    event = json.load(sys.stdin)
    transcript = Path(event["transcript_path"])
    if event["hook_event_name"] == "SessionEnd":
        if transcript.exists() and store.save(transcript):
            from memtech.memory import graph

            if graph.walk_pays(store.turns(transcript.parent.name)):
                graph.start_build(transcript.parent.name)
        return
    prompt = event.get("prompt", "")
    if AUTOMATED.match(prompt) or not store.first_prompt(event["session_id"]):
        return  # slash commands and turns Claude started itself keep the session's recall
    project = transcript.parent.name
    store.remember_root(project, str(_project()))
    store.sync(transcript.parent, live=event["session_id"])
    if not store.turns(project) or os.environ.get("MEMTECH_AUTO_RECALL") == "0":
        return

    import httpx

    from memtech.memory import recall

    budget = INLINE - recall.units(MORE) - 2
    try:
        context, n = asyncio.run(asyncio.wait_for(_context(project, prompt, budget), HOOK_BUDGET))
    except recall.NoKey as e:
        _say(str(e))
        return
    except TimeoutError:
        _say(f"recall took over {HOOK_BUDGET} s and was skipped; the recall tool works")
        return
    except (httpx.HTTPError, json.JSONDecodeError, KeyError) as e:
        _say(f"recall failed ({type(e).__name__}: {e}); the recall tool works")
        return
    if n:
        out = {"hookEventName": "UserPromptSubmit", "additionalContext": f"{context}\n\n{MORE}"}
        msg = f"memtech: recalled {n} entries from earlier sessions"
        print(json.dumps({"hookSpecificOutput": out, "systemMessage": msg}))


def main() -> None:
    parser = argparse.ArgumentParser(prog="memtech-memory", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("serve", help="stdio MCP server with the recall tool")
    sub.add_parser("hook", help="handle a Claude Code hook event read from stdin")
    rec = sub.add_parser("recall", help="recall for a question in the current project")
    rec.add_argument("query")
    bld = sub.add_parser("build", help="bring a project's memory graph up to date")
    bld.add_argument("project", help="the project's directory name under ~/.memtech/projects")
    args = parser.parse_args()
    store.private()
    if args.cmd == "serve":
        serve()
    elif args.cmd == "hook":
        hook()
    elif args.cmd == "build":
        import time

        from memtech.memory import graph
        from memtech.memory.service import record

        start = time.monotonic()
        try:
            blocks = asyncio.run(graph.build(args.project))
        finally:
            if error := sys.exc_info()[0]:
                record("graph", "build", start, error=error.__name__)
        record("graph", "build", start, blocks)
        print(f"{blocks} blocks written")
    else:
        project = store.project_of(_project())
        store.sync(store.TRANSCRIPTS / project)
        print(asyncio.run(_recall(project, args.query)))


if __name__ == "__main__":
    main()
