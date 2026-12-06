"""Each Claude Code project's typed turns, copied out of its transcripts to outlive them."""

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict
from pathlib import Path

from memtech.dmm.claude_sessions import Turn, load_session

HOME = Path(os.environ.get("MEMTECH_HOME") or Path.home() / ".memtech")
FORMAT = 1  # bump when the parser changes what it keeps, so stored copies are re-read
TRANSCRIPTS = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"


def slug(project_dir: str | os.PathLike) -> str:
    """The name Claude Code gives a project's transcript directory."""
    return re.sub(r"[^A-Za-z0-9]", "-", str(project_dir))


def save(transcript: Path) -> bool:
    """Copy one session's turns into the store; False when the copy is already current."""
    st = transcript.stat()
    stamp = [FORMAT, st.st_mtime_ns, st.st_size]
    out = HOME / "projects" / transcript.parent.name / f"{transcript.stem}.json"
    if out.exists() and json.loads(out.read_text())["stamp"] == stamp:
        return False
    turns = [asdict(t) for t in load_session(transcript, last_reply=True)]
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    tmp.write_text(json.dumps({"stamp": stamp, "turns": turns}))
    tmp.replace(out)  # a concurrent reader never sees half a file
    return True


def sync(project_transcripts: Path, live: str | None = None) -> int:
    """Copy every session of one project except the live one; -> sessions copied."""
    return sum(save(p) for p in project_transcripts.glob("*.jsonl") if p.stem != live)


def turns(project: str) -> list[Turn]:
    out = [
        Turn(**t)
        for p in HOME.joinpath("projects", project).glob("*.json")
        for t in json.loads(p.read_text())["turns"]
    ]
    return sorted(out, key=lambda t: (t.session, t.index))


def first_prompt(session: str) -> bool:
    """True once per session."""
    mark = HOME / "recalled" / session
    mark.parent.mkdir(parents=True, exist_ok=True)
    try:
        mark.touch(exist_ok=False)
    except FileExistsError:
        return False
    return True
