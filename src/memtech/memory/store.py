"""Each Claude Code project's typed turns, copied out of its transcripts to outlive them."""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import asdict
from pathlib import Path

from memtech.dmm.claude_sessions import Turn, load_session

HOME = Path(os.environ.get("MEMTECH_HOME") or Path.home() / ".memtech")
FORMAT = 1  # bump when the parser changes what it keeps, so stored copies are re-read
TRANSCRIPTS = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"


def private() -> None:
    """Keep the store as private as Claude Code keeps its transcripts."""
    os.umask(0o077)
    HOME.mkdir(parents=True, exist_ok=True)
    HOME.chmod(0o700)


def slug(project_dir: str | os.PathLike) -> str:
    """The name Claude Code gives a project's transcript directory, unless the path is long."""
    return re.sub(r"[^A-Za-z0-9]", "-", str(project_dir))


def _read(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError:  # a copy a crash cut short: the next sync rewrites it
        return None


def save(transcript: Path) -> bool:
    """Copy one session's turns into the store; False when the copy is already current."""
    st = transcript.stat()
    stamp = [FORMAT, st.st_mtime_ns, st.st_size]
    out = HOME / "projects" / transcript.parent.name / f"{transcript.stem}.json"
    if out.exists() and (_read(out) or {}).get("stamp") == stamp:
        return False
    turns = [asdict(t) for t in load_session(transcript, last_reply=True)]
    out.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=out.parent, suffix=".tmp")
    with os.fdopen(fd, "w") as f:
        json.dump({"stamp": stamp, "turns": turns}, f)
    os.replace(tmp, out)  # every writer renames a complete file of its own
    return True


def sync(project_transcripts: Path, live: str | None = None) -> int:
    """Copy every session of one project except the live one; -> sessions copied."""
    return sum(save(p) for p in project_transcripts.glob("*.jsonl") if p.stem != live)


def turns(project: str) -> list[Turn]:
    copies = [_read(p) for p in HOME.joinpath("projects", project).glob("*.json")]
    out = [Turn(**t) for c in copies if c for t in c["turns"]]
    return sorted(out, key=lambda t: (t.session, t.index))


def remember_root(project: str, root: str) -> None:
    """Note which directory a project is, for the deep paths whose names Claude Code shortens."""
    d = HOME / "projects" / project
    d.mkdir(parents=True, exist_ok=True)
    (d / ".root").write_text(root)


def project_of(root: str | os.PathLike) -> str:
    name = slug(root)
    if not HOME.joinpath("projects", name).is_dir():
        for mark in HOME.joinpath("projects").glob("*/.root"):
            if mark.read_text() == str(root):
                return mark.parent.name
    return name


def first_prompt(session: str) -> bool:
    """True once per session."""
    mark = HOME / "recalled" / session
    mark.parent.mkdir(parents=True, exist_ok=True)
    try:
        mark.touch(exist_ok=False)
    except FileExistsError:
        return False
    return True
