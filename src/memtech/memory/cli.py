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

from memtech.dmm.claude_sessions import AUTOMATED
from memtech.memory import store

HOOK_BUDGET = 25  # seconds for the first-prompt recall; Claude Code kills the hook at 60


def _project() -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())


async def _recall(project: str, query: str) -> str:
    from memtech.memory import recall

    turns = store.turns(project)
    if not turns:
        return "No earlier session of this project is stored yet."
    context, _ = recall.render(recall.ranked(turns, await recall.score(query, turns)))
    return context or "Nothing from earlier sessions in this project bears on this."


def serve() -> None:
    from mcp.server.fastmcp import FastMCP

    project = store.project_of(_project())
    app = FastMCP("memtech")

    @app.tool(name="recall")
    async def recall_tool(query: str) -> str:
        """Search this project's earlier Claude Code sessions for what the user said and decided.

        Returns the messages the user typed there that bear on `query`, each with the reply it
        got and the probability that it is relevant. Phrase `query` as the question to answer.
        """
        return await _recall(project, query)

    app.run()


def _say(message: str) -> None:
    print(json.dumps({"systemMessage": f"memtech: {message}"}))


def hook() -> None:
    event = json.load(sys.stdin)
    transcript = Path(event["transcript_path"])
    if event["hook_event_name"] == "SessionEnd":
        if transcript.exists():
            store.save(transcript)
        return
    prompt = event.get("prompt", "")
    if AUTOMATED.match(prompt) or not store.first_prompt(event["session_id"]):
        return  # slash commands and turns Claude started itself keep the session's recall
    store.remember_root(transcript.parent.name, str(_project()))
    store.sync(transcript.parent, live=event["session_id"])
    turns = store.turns(transcript.parent.name)
    if not turns or os.environ.get("MEMTECH_AUTO_RECALL") == "0":
        return

    import httpx

    from memtech.memory import recall

    try:
        probs = asyncio.run(asyncio.wait_for(recall.score(prompt, turns), HOOK_BUDGET))
    except recall.NoKey as e:
        _say(str(e))
        return
    except TimeoutError:
        _say(f"recall took over {HOOK_BUDGET} s and was skipped; the recall tool works")
        return
    except (httpx.HTTPError, json.JSONDecodeError, KeyError) as e:
        _say(f"recall failed ({type(e).__name__}: {e}); the recall tool works")
        return
    context, n = recall.render(recall.ranked(turns, probs))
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
    store.private()
    if args.cmd == "serve":
        serve()
    elif args.cmd == "hook":
        hook()
    else:
        project = store.project_of(_project())
        store.sync(store.TRANSCRIPTS / project)
        print(asyncio.run(_recall(project, args.query)))
