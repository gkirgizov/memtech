"""Append-only provenance registry: one jsonl line per run, committed to git.

Every paid or result-bearing run gets a row before it is interpreted. The schema is
frozen at P1 (plan §Infrastructure/Provenance); additions are allowed, renames are not.
"""

from __future__ import annotations

import dataclasses
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "results" / "runs.jsonl"

SCHEMA_VERSION = 1


@dataclasses.dataclass
class Run:
    run_id: str  # short unique slug, e.g. "p3-gla-340m-15b-s0"
    phase: str  # p0 | p1 | a0 | p2 | p3 | p4 | p5
    kind: str  # train | eval | sweep | drill
    command: str  # exact reproducing command
    config_path: str = ""  # repo-relative config used
    repo_sha: str = ""
    submodule_shas: dict[str, str] = dataclasses.field(default_factory=dict)
    image_tag: str = ""
    dataset_manifest: str = ""  # hash or path of frozen-data manifest
    hf_revisions: dict[str, str] = dataclasses.field(default_factory=dict)
    tool_versions: dict[str, str] = dataclasses.field(default_factory=dict)
    seed: int | None = None
    world_size: int | None = None
    cost_usd: float | None = None
    wandb_url: str = ""
    artifacts: list[str] = dataclasses.field(default_factory=list)  # R2/HF paths
    status: str = "started"  # started | completed | failed | preempted-resumed
    notes: str = ""
    created_at: str = ""
    schema_version: int = SCHEMA_VERSION

    def __post_init__(self) -> None:
        if not self.created_at:
            self.created_at = datetime.now(UTC).isoformat(timespec="seconds")


def git_shas(repo_root: Path | None = None) -> tuple[str, dict[str, str]]:
    """Current repo SHA and {submodule path: SHA}; empty values outside a checkout."""
    root = repo_root or DEFAULT_PATH.parents[1]
    try:
        sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
        sub_raw = subprocess.check_output(["git", "submodule", "status"], cwd=root, text=True)
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "", {}
    subs = {}
    for line in sub_raw.splitlines():
        parts = line.split()
        if len(parts) >= 2:
            subs[parts[1]] = parts[0].lstrip("+-U")
    return sha, subs


def append(run: Run, path: Path | None = None) -> Path:
    p = path or DEFAULT_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(dataclasses.asdict(run), sort_keys=True) + "\n")
    return p


def load(path: Path | None = None) -> list[dict]:
    p = path or DEFAULT_PATH
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line]


def find(run_id: str, path: Path | None = None) -> dict | None:
    """Latest row for run_id — later rows supersede earlier ones (status updates)."""
    rows = [r for r in load(path) if r.get("run_id") == run_id]
    return rows[-1] if rows else None


def update_status(run_id: str, status: str, path: Path | None = None, **fields) -> Path:
    """Append a superseding row for run_id with a new status and updated fields."""
    base = find(run_id, path)
    if base is None:
        raise KeyError(f"run_id not found: {run_id}")
    base = {**base, **fields, "status": status}
    base["created_at"] = datetime.now(UTC).isoformat(timespec="seconds")
    p = path or DEFAULT_PATH
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(base, sort_keys=True) + "\n")
    return p
