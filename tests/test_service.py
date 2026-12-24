import asyncio
import json

from memtech.memory import cli, service, store


def test_shared_memory(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "HOME", tmp_path)
    root = tmp_path / "repo"
    (root / ".git").mkdir(parents=True)

    def run(agent, **e):
        return asyncio.run(service.handle(service.hook_payload(agent, e)))

    event = dict(cwd=str(root / "sub"), session_id="one", turn_id="a")
    assert not run("codex", **event, hook_event_name="UserPromptSubmit", prompt="secret question")
    assert not run("codex", **event, hook_event_name="Stop", last_assistant_message="secret answer")
    assert not store.turns(service.project(str(tmp_path / "repo!")))

    async def read(name, query, budget):
        (turn,) = store.turns(name)
        assert turn.text == "secret question"
        return turn.reply, 1

    monkeypatch.setattr(cli, "_context", read)
    second = dict(cwd=str(root), sessionId="one", promptId="a")
    out = run("grok", **second, hookEventName="UserPromptSubmit", prompt="remind me")
    assert "secret answer" in out["hookSpecificOutput"]["additionalContext"]
    run("grok", **second, hookEventName="Stop", lastAssistantMessage="ok")
    run("grok", **second, hookEventName="Stop", lastAssistantMessage="ok")
    assert service.report()["activity"]["grok.duplicate_stop"] == 1
    assert len(store.turns(service.project(str(root)))) == 2
    assert "secret" not in (tmp_path / "activity.jsonl").read_text()
    assert service.report()["successful_reads"] == 1


def test_service_missing_prompt_and_old_events(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "HOME", tmp_path)
    (tmp_path / "activity.jsonl").write_text(json.dumps(dict(time=0)) + "\n")
    asyncio.run(service.handle(dict(event="stop", cwd=str(tmp_path), session="s", agent="codex")))
    assert service.report()["errors"] == {"MissingPrompt": 1}


def test_extra_grok_stop_is_observable(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "HOME", tmp_path)
    asyncio.run(service.handle(dict(event="stop", cwd=str(tmp_path), session="s", agent="grok")))
    assert service.report()["missing_submissions"]
    assert not service.report()["errors"]
