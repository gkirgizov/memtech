import asyncio
import io
import json
import subprocess
import sys

import httpx
import pytest

from memtech.dmm.claude_sessions import Turn
from memtech.memory import cli, recall, store


def _transcript(path, *exchanges):
    path.parent.mkdir(parents=True, exist_ok=True)
    records = []
    for prompt, reply in exchanges:
        records.append(
            {"type": "user", "timestamp": "2026-11-02T10:00:00Z", "message": {"content": prompt}}
        )
        content = [{"type": "text", "text": reply}]
        records.append(
            {
                "type": "assistant",
                "timestamp": "2026-11-02T10:00:05Z",
                "message": {"content": content},
            }
        )
    path.write_text("\n".join(json.dumps(r) for r in records) + "\n")
    return path


def _filter(p_of):
    def answer(request: httpx.Request) -> httpx.Response:
        qs = json.loads(request.content)["questions"]
        answers = {k: {"noul": p_of(v["instructions"])} for k, v in qs.items()}
        return httpx.Response(200, json={"answers": answers, "usage": {"input_tokens": 1}})

    return httpx.MockTransport(answer)


def _hook(monkeypatch, capsys, event):
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(event)))
    cli.hook()
    out = capsys.readouterr().out
    return json.loads(out) if out else None


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "HOME", tmp_path / "memtech")
    return tmp_path / "projects" / "-repo"


def test_slug_follows_claude_code():
    assert store.slug("/Users/a/my_proj.v2") == "-Users-a-my-proj-v2"


def test_a_turn_keeps_what_the_assistant_reported_at_each_hand_back(project):
    def said(text):
        return {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}

    def queued(text, kind):
        origin = {"kind": kind}
        return {
            "type": "attachment",
            "attachment": {"type": "queued_command", "prompt": text, "origin": origin},
        }

    path = _transcript(project / "s1.jsonl", ("deploy it", "checking the config"))
    records = [
        said("deployed to eu-west"),
        queued("<task-notification>backup done</task-notification>", "task-notification"),
        said("the backup finished too"),
        queued("thanks", "human"),
        said("glad to help"),
    ]
    with path.open("a") as f:
        f.write("\n".join(json.dumps(r) for r in records) + "\n")
    store.sync(project)
    kept = [(t.text, t.reply) for t in store.turns("-repo")]
    assert kept == [
        ("deploy it", "deployed to eu-west\nthe backup finished too"),
        ("thanks", "glad to help"),
    ]


def test_a_prompt_given_through_the_sdk_counts_as_typed(project):
    path = project / "s1.jsonl"
    path.parent.mkdir(parents=True)
    record = {"type": "user", "turnOrigin": "sdk", "message": {"content": "use port 8080"}}
    path.write_text(json.dumps(record) + "\n")
    store.sync(project)
    assert [t.text for t in store.turns("-repo")] == ["use port 8080"]


def test_sessions_are_copied_once_and_outlive_their_transcripts(project):
    old = _transcript(project / "s1.jsonl", ("use postgres 16", "noted"))
    _transcript(project / "live.jsonl", ("hello", "hi"))
    assert store.sync(project, live="live") == 1
    assert store.sync(project, live="live") == 0
    old.unlink()
    assert [(t.text, t.reply) for t in store.turns("-repo")] == [("use postgres 16", "noted")]


def test_recall_keeps_what_clears_the_floor_most_probable_first(project, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    texts = ["postgres 16 on the main db", "lunch at noon", "postgres replica in eu-west"]
    turns = [Turn("s", i, f"2026-11-0{i + 1}T10:00:00Z", t, "") for i, t in enumerate(texts)]
    p = _filter(lambda s: 0.9 if "replica" in s else 0.6 if "postgres" in s else 0.05)
    context, n = recall.render(asyncio.run(recall.score("which postgres?", turns, p)))
    assert n == 2
    assert context.index("replica") < context.index("main db")
    assert "lunch" not in context


def test_recall_without_a_key_says_how_to_get_one(monkeypatch):
    for name in recall.KEY_ENVS:
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(recall.NoKey, match="OPENROUTER_API_KEY"):
        asyncio.run(recall.score("q", [Turn("s", 0, "2026-11-02T10:00:00Z", "x", "")]))


def test_only_the_first_prompt_of_a_session_recalls(project, monkeypatch, capsys):
    _transcript(project / "s1.jsonl", ("the release codename is BLUE-HERON", "noted"))

    async def certain(query, turns, transport=None):
        return [recall.Hit(t, 0.95) for t in turns]

    monkeypatch.setattr(recall, "score", certain)
    event = {
        "hook_event_name": "UserPromptSubmit",
        "session_id": "live",
        "transcript_path": str(project / "live.jsonl"),
        "prompt": "what is the release codename?",
    }
    assert _hook(monkeypatch, capsys, {**event, "prompt": "/compact"}) is None
    out = _hook(monkeypatch, capsys, event)
    assert "BLUE-HERON" in out["hookSpecificOutput"]["additionalContext"]
    assert _hook(monkeypatch, capsys, event) is None


def test_session_end_stores_the_session(project, monkeypatch, capsys):
    t = _transcript(project / "s2.jsonl", ("ship it on friday", "ok"))
    event = {"hook_event_name": "SessionEnd", "session_id": "s2", "transcript_path": str(t)}
    assert _hook(monkeypatch, capsys, event) is None
    assert [t.text for t in store.turns("-repo")] == ["ship it on friday"]


def test_the_plugin_loads_none_of_the_research_stack():
    heavy = "{'numpy', 'rank_bm25', 'sklearn', 'verifiers'}"
    load = "import sys, memtech.memory.cli, memtech.memory.recall"
    code = f"{load}; print(sorted({heavy} & set(sys.modules)))"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "[]"
