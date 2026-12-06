"""The Claude Code plugin's MCP server and hooks, and the same recall in a terminal.

memtech-memory serve                # stdio MCP server with the `recall` tool
memtech-memory hook < event.json    # UserPromptSubmit and SessionEnd
memtech-memory recall "question"    # in a project directory
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

from memtech.memory import store


def _project() -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())


async def _recall(project: str, query: str) -> str:
    from memtech.memory import recall

    turns = store.turns(project)
    if not turns:
        return "No earlier session of this project is stored yet."
    context, _ = recall.render(await recall.score(query, turns))
    return context or "Nothing from earlier sessions in this project bears on this."


def serve() -> None:
    from mcp.server.fastmcp import FastMCP

    project = store.slug(_project())
    app = FastMCP("memtech")

    @app.tool(name="recall")
    async def recall_tool(query: str) -> str:
        """Search this project's earlier Claude Code sessions for what the user said and decided.

        Returns the messages the user typed there that bear on `query`, each with the reply it
        got and the probability that it is relevant. Phrase `query` as the question to answer.
        """
        return await _recall(project, query)

    app.run()


def hook() -> None:
    event = json.load(sys.stdin)
    transcript = Path(event["transcript_path"])
    if event["hook_event_name"] == "SessionEnd":
        if transcript.exists():
            store.save(transcript)
        return
    prompt = event.get("prompt", "")
    if prompt.startswith("/") or not store.first_prompt(event["session_id"]):
        return
    store.sync(transcript.parent, live=event["session_id"])
    turns = store.turns(transcript.parent.name)
    if not turns or os.environ.get("MEMTECH_AUTO_RECALL") == "0":
        return

    import httpx

    from memtech.memory import recall

    try:
        context, n = recall.render(asyncio.run(recall.score(prompt, turns)))
    except recall.NoKey as e:
        print(json.dumps({"systemMessage": f"memtech: {e}"}))
        return
    except httpx.HTTPError as e:
        print(json.dumps({"systemMessage": f"memtech: recall failed: {e}"}))
        return
    if n:
        out = {"hookEventName": "UserPromptSubmit", "additionalContext": context}
        msg = f"memtech: recalled {n} entries from earlier sessions"
        print(json.dumps({"hookSpecificOutput": out, "systemMessage": msg}))


def main() -> None:
    parser = argparse.ArgumentParser(prog="memtech-memory", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("serve", help="stdio MCP server with the recall tool")
    sub.add_parser("hook", help="handle a Claude Code hook event read from stdin")
    rec = sub.add_parser("recall", help="recall for a question in the current project")
    rec.add_argument("query")
    args = parser.parse_args()
    if args.cmd == "serve":
        serve()
    elif args.cmd == "hook":
        hook()
    else:
        project = store.slug(_project())
        store.sync(store.TRANSCRIPTS / project)
        print(asyncio.run(_recall(project, args.query)))
