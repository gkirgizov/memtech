"""Claude Code projects as memory histories: load a `~/.claude/projects/<slug>/` directory into
the benchmark's units (one turn = a typed user prompt and the assistant's text reply), ready for
question synthesis. Tool calls, tool results, thinking and sidechains (subagent conversations) are
left out, and so are the "user" turns nobody typed (hook feedback, task notifications, teammate
messages, compaction summaries) unless asked for: the memory is about what the user and the
assistant said to each other.

    uv run python -m memtech.dmm.claude_sessions stats --project -Users-gkirgizov-dev-memtech
"""

from __future__ import annotations

import argparse
import json
import os
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

PROJECTS = Path(os.path.expanduser("~/.claude/projects"))
SAVED = Path(__file__).resolve().parents[3] / "data" / "claude" / "sessions"  # recovered copies
TURN_CAP = 6000  # chars of a user prompt kept (pasted documents dominate otherwise)
REPLY_CAP = 4000
AUTOMATED = re.compile(
    r"^(<task-notification>|<teammate-message|Another Claude session sent a message|"
    r"Stop hook feedback:|A session-scoped Stop hook|Goal check-in:|\[Request interrupted|"
    r"This session is being continued from a previous conversation|## Context Usage|"
    r"Base directory for this skill:|\[Image: |/[a-z][\w-]*(\s|$))"
)


@dataclass
class Turn:
    session: str
    index: int
    timestamp: str
    text: str
    reply: str

    @property
    def date(self) -> str:
        return self.timestamp[:10]


def _text(content) -> str:
    """Concatenated text blocks of a message; tool blocks and thinking dropped."""
    if isinstance(content, str):
        return content.strip()
    out = []
    for block in content or []:
        if isinstance(block, dict) and block.get("type") == "text":
            out.append(block.get("text", ""))
    return "\n".join(x for x in out if x).strip()


def _is_tool_result(content) -> bool:
    return isinstance(content, list) and any(
        isinstance(b, dict) and b.get("type") == "tool_result" for b in content
    )


def _automated(record: dict, text: str) -> bool:
    """A user turn the harness produced, not the person; old transcripts lack the record flags."""
    return (
        record.get("turnOrigin") not in (None, "human", "sdk")
        or bool(record.get("isMeta"))
        or bool(record.get("isCompactSummary"))
        or AUTOMATED.match(text) is not None
    )


def load_session(path: Path, automated: bool = False, last_reply: bool = False) -> list[Turn]:
    """Turns in order: each typed user prompt with the assistant text that followed it. With
    `last_reply`, only the last message before each hand-back, which is where an agent reports."""
    turns: list[Turn] = []
    pending: Turn | None = None
    said: list[str] = []  # assistant text since the assistant last handed back

    def hand_back() -> None:
        if pending is not None and said:
            kept = said[-1:] if last_reply else said
            pending.reply = (pending.reply + "\n" + "\n".join(kept)).strip()[:REPLY_CAP]
        said.clear()

    def start(text: str, timestamp: str) -> None:
        nonlocal pending
        hand_back()
        if pending is not None:
            turns.append(pending)
        pending = Turn(path.stem, len(turns), timestamp, text[:TURN_CAP], "")

    for line in path.read_text(errors="replace").splitlines():
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        if r.get("isSidechain"):
            continue
        if r.get("type") == "attachment":  # a message queued while the assistant worked
            a = r.get("attachment") or {}
            if a.get("type") != "queued_command":
                continue
            text = _text(a.get("prompt"))
            origin = a.get("origin") if isinstance(a.get("origin"), dict) else {}
            if text and origin.get("kind") == "human" and (automated or not AUTOMATED.match(text)):
                start(text, r.get("timestamp", ""))
            else:
                hand_back()
            continue
        if r.get("type") not in ("user", "assistant"):
            continue
        content = (r.get("message") or {}).get("content")
        if r["type"] == "assistant":
            if reply := _text(content):
                said.append(reply)
            continue
        if _is_tool_result(content):
            continue
        text = _text(content)
        if not text or text.startswith(("<local-command", "<command-name>")):
            continue
        if not automated and _automated(r, text):
            hand_back()
            continue
        start(text, r.get("timestamp", ""))
    hand_back()
    if pending is not None:
        turns.append(pending)
    return turns


def _saved(slug: str, automated: bool) -> dict[str, list[Turn]]:
    """Sessions recovered after Claude Code's cleanup deleted their transcripts."""
    out: dict[str, list[Turn]] = {}
    for f in SAVED.glob(f"{slug}.*.json"):
        for s in json.loads(f.read_text())["sessions"]:
            turns = [
                Turn(s["source"], i, t["date"], t["text"], t["reply"])
                for i, t in enumerate(s["turns"])
            ]
            out[s["source"]] = [t for t in turns if automated or not AUTOMATED.match(t.text)]
    return out


def load_project(slug: str, min_turns: int = 10, automated: bool = False) -> dict[str, list[Turn]]:
    """session id -> turns, oldest session first, sessions shorter than `min_turns` dropped."""
    sessions = _saved(slug, automated)
    for p in PROJECTS.joinpath(slug).glob("*.jsonl"):
        ts = load_session(p, automated)
        if len(ts) >= len(sessions.get(p.stem, [])):
            sessions[p.stem] = ts
    kept = {k: ts for k, ts in sessions.items() if len(ts) >= min_turns}
    return dict(sorted(kept.items(), key=lambda kv: kv[1][0].timestamp))


def stats(slug: str, min_turns: int = 10) -> str:
    sessions = load_project(slug, min_turns)
    n_turns = sum(len(ts) for ts in sessions.values())
    n_all = sum(len(ts) for ts in load_project(slug, min_turns, automated=True).values())
    chars = sum(len(t.text) + len(t.reply) for ts in sessions.values() for t in ts)
    user_chars = sum(len(t.text) for ts in sessions.values() for t in ts)
    blocks = sum(-(-len(ts) // 10) for ts in sessions.values())
    span = sorted(t.date for ts in sessions.values() for t in ts if t.date)
    if not span:
        return f"{slug}: no session with {min_turns}+ typed turns"
    lines = [
        f"{slug}: {len(sessions)} sessions, {n_turns} turns ({n_all} with automated ones), "
        f"{chars / 1e6:.1f}M chars ({user_chars / 1e6:.1f}M user), {blocks} blocks of 10, "
        f"dates {span[0]} .. {span[-1]}",
        f"writer pass ≈ {blocks * 6000 / 1e6:.1f}M input tokens "
        f"(flash-lite ≈ ${blocks * 6000 * 0.1e-6 + blocks * 300 * 0.4e-6:.2f}); "
        f"filter flat scan of the whole history ≈ {chars / 4 / 1e6:.1f}M tokens per question",
    ]
    for sid, ts in sessions.items():
        size = sum(len(t.text) + len(t.reply) for t in ts) / 1e3
        lines.append(
            f"  {sid[:8]}: {len(ts)} turns, {size:.0f}k chars, {ts[0].date} .. {ts[-1].date}"
        )
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["stats"])
    ap.add_argument("--project", required=True, help="slug under ~/.claude/projects")
    ap.add_argument("--min-turns", type=int, default=10)
    a = ap.parse_args(argv)
    print(stats(a.project, a.min_turns))


if __name__ == "__main__":
    main()
