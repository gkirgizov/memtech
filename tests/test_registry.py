import json

from memtech import registry


def test_append_and_find(tmp_path):
    p = tmp_path / "runs.jsonl"
    run = registry.Run(run_id="t-1", phase="p0", kind="drill", command="echo hi", seed=0)
    registry.append(run, p)
    row = registry.find("t-1", p)
    assert row is not None
    assert row["phase"] == "p0"
    assert row["seed"] == 0
    assert row["status"] == "started"
    assert row["schema_version"] == registry.SCHEMA_VERSION
    assert row["created_at"]


def test_update_status_supersedes(tmp_path):
    p = tmp_path / "runs.jsonl"
    registry.append(registry.Run(run_id="t-2", phase="p1", kind="train", command="x"), p)
    registry.update_status("t-2", "completed", p, cost_usd=12.5, wandb_url="https://w")
    row = registry.find("t-2", p)
    assert row["status"] == "completed"
    assert row["cost_usd"] == 12.5
    # both rows retained: append-only history
    assert len([r for r in registry.load(p) if r["run_id"] == "t-2"]) == 2


def test_jsonl_is_line_delimited(tmp_path):
    p = tmp_path / "runs.jsonl"
    for i in range(3):
        registry.append(registry.Run(run_id=f"t-{i}", phase="p0", kind="eval", command="c"), p)
    lines = p.read_text().splitlines()
    assert len(lines) == 3
    for line in lines:
        json.loads(line)


def test_find_missing_returns_none(tmp_path):
    assert registry.find("nope", tmp_path / "runs.jsonl") is None
