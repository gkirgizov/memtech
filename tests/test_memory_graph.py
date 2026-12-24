import asyncio
import io
import json
import re
import sys
from dataclasses import asdict

import httpx
import pytest

from memtech.dmm.claude_sessions import Turn
from memtech.dmm.filter import SystemOne
from memtech.memory import cli, graph, recall, store

A, B = "aaaaaaaa-0000-0000-0000-000000000001", "bbbbbbbb-0000-0000-0000-000000000002"
CODENAME = "the release codename is BLUE-HERON"
RULE = "always run the linters before every commit"


def _store(project, sessions):
    d = store.HOME / "projects" / project
    d.mkdir(parents=True, exist_ok=True)
    for s, turns in sessions.items():
        rows = [asdict(Turn(s, i, ts, text, reply)) for i, (ts, text, reply) in enumerate(turns)]
        (d / f"{s}.json").write_text(json.dumps({"stamp": [1, 0, 0], "turns": rows}))


def _history(n, size):
    """Two sessions, the later one written first; one exchange holds the codename."""
    filler = "the build log scrolls past with nothing much to report " * (size // 55)
    early = [(f"2026-11-0{1 + i // 40}T10:{i % 60:02d}:00Z", f"step {i}", filler) for i in range(n)]
    late = [(f"2026-11-20T10:{i % 60:02d}:00Z", f"later step {i}", filler) for i in range(n)]
    early[3] = (early[3][0], f"note that {CODENAME}", "noted")
    early[5] = (early[5][0], RULE, "will do")
    return {B: late, A: early}


@pytest.fixture
def net(tmp_path, monkeypatch):
    """The filter and the ledger writer, stubbed: the filter rates what names the codename or a
    lasting rule highly, the writer notes one fact per block."""
    monkeypatch.setattr(store, "HOME", tmp_path / "memtech")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    calls = {"writer": 0}

    def answer(request):
        qs = json.loads(request.content)["questions"]

        def p(text):
            if "lasting instruction" in text:
                return 0.9 if RULE in text else 0.05
            return 0.9 if "BLUE-HERON" in text else 0.05

        answers = {k: {"noul": p(v["instructions"])} for k, v in qs.items()}
        return httpx.Response(200, json={"answers": answers, "usage": {"input_tokens": 1}})

    def write(request):
        calls["writer"] += 1
        prompt = json.loads(request.content)["messages"][0]["content"]
        m = re.search(r"step (\d+)", prompt)  # the block, whichever builder asks
        n = m.group(1) if m else "last"
        line = f"Release plan || release checklist item {n} was reviewed and signed off"
        if "BLUE" in prompt:
            line += f"\nRelease plan || {CODENAME} and ships on friday"
        usage = {"prompt_tokens": 1, "completion_tokens": 1}
        return httpx.Response(
            200, json={"choices": [{"message": {"content": line}}], "usage": usage}
        )

    def client():
        cache = tmp_path / "cache.sqlite"
        transport = httpx.MockTransport(answer)
        return SystemOne("https://x", "m", None, cache_path=cache, transport=transport)

    calls["writer_transport"] = httpx.MockTransport(write)
    real = httpx.AsyncClient
    monkeypatch.setattr(graph, "_client", client)
    monkeypatch.setattr(graph, "_writer_http", lambda: real(
        base_url="https://w", transport=calls["writer_transport"]
    ))  # fmt: skip
    calls["real_client"] = real
    return calls


def test_the_history_lays_out_sessions_in_time_order_with_stable_ids(net):
    _store("p", _history(6, 100))
    q, turn_of = graph.question(store.turns("p"))
    assert [s.id for s in q.sessions] == ["c1saaaaaaaa0000", "c1sbbbbbbbb0000"]
    assert q.turns[0].id == "c1saaaaaaaa0000_0" and turn_of[q.turns[0].id].session == A
    assert "The assistant replied" in q.turns[0].framed


def test_the_walk_pays_only_past_its_budget(net):
    _store("small", _history(10, 300))
    _store("large", _history(80, 3000))
    assert not graph.walk_pays(store.turns("small"))
    assert graph.walk_pays(store.turns("large"))


def test_a_build_writes_up_each_block_once_and_catches_up_with_a_resumed_session(net):
    _store("p", _history(12, 100))
    assert not graph.complete("p", store.turns("p"))
    assert asyncio.run(graph.build("p")) == 4  # two sessions of 12: blocks of 10 and 2
    assert graph.complete("p", store.turns("p"))
    state = graph._load("p")
    assert any(r["thread"] == "Release plan" for r in state["rows"])
    assert sorted(v for v in state["rules"].values() if v > 0.5) == [0.9]
    assert asyncio.run(graph.build("p")) == 0
    history = _history(12, 100)
    history[A].append(("2026-11-01T11:00:00Z", "one more step", "done"))
    _store("p", history)
    assert not graph.complete("p", store.turns("p"))
    assert asyncio.run(graph.build("p")) == 1
    assert graph._load("p")["built"]["c1saaaaaaaa0000_10"] == 3


def test_classic_reader_shows_rules_notes_and_exchanges(net, monkeypatch):
    monkeypatch.setenv("MEMTECH_GRAPH_READ", "classic")
    _store("p", _history(60, 3000))
    asyncio.run(graph.build("p"))
    context, n = asyncio.run(graph.read("p", "what is the release codename?", "2026-12-01"))
    assert CODENAME in context and RULE in context and "Release plan" in context
    assert n >= 3 and "Does this exchange contain" not in context
    short, _ = asyncio.run(graph.read("p", "what is the release codename?", "2026-12-01", 600))
    assert 500 < recall.units(short) <= 600 and RULE in short


def _hook(monkeypatch, capsys, event):
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(event)))
    cli.hook()
    out = capsys.readouterr().out
    return json.loads(out) if out else None


def test_hooks_build_in_the_background_and_recall_flat_until_the_graph_is_complete(
    net, tmp_path, monkeypatch, capsys
):
    _store("-repo", _history(60, 3000))
    started = []
    monkeypatch.setattr(graph, "start_build", started.append)

    async def flat(query, turns, transport=None):
        return [0.9 if "BLUE-HERON" in t.text else 0.05 for t in turns]

    monkeypatch.setattr(recall, "score", flat)
    transcript = tmp_path / "projects" / "-repo" / "live.jsonl"
    event = {
        "hook_event_name": "UserPromptSubmit",
        "session_id": "live",
        "transcript_path": str(transcript),
        "prompt": "what is the release codename?",
    }
    out = _hook(monkeypatch, capsys, event)
    assert started == ["-repo"] and CODENAME in out["hookSpecificOutput"]["additionalContext"]
    asyncio.run(graph.build("-repo"))
    out = _hook(monkeypatch, capsys, {**event, "session_id": "next"})
    assert started == ["-repo"] and "Release plan" in out["hookSpecificOutput"]["additionalContext"]


def test_a_background_build_reaches_a_project_named_as_claude_code_names_them(net, monkeypatch):
    spawned, built = [], []
    monkeypatch.setattr(graph.subprocess, "Popen", lambda argv, **_: spawned.append(argv))
    graph.start_build("-Users-me-dev-app")

    async def build(project):
        built.append(project)
        return 0

    monkeypatch.setattr(graph, "build", build)
    monkeypatch.setattr(sys, "argv", ["memtech-memory", *spawned[0][3:]])
    cli.main()
    assert built == ["-Users-me-dev-app"]


def test_the_plugin_writes_up_a_block_as_the_benchmarked_builder_does(net, tmp_path, monkeypatch):
    from memtech.dmm import claude_dataset, data
    from memtech.memgraph import attach

    _store("p", _history(12, 100))
    turns = store.turns("p")
    q, _ = graph.question(turns)
    sessions = []
    for s in q.sessions:
        ts = [t for t in q.turns if t.session_id == s.id]
        rows = [{"id": t.id, "date": t.date, "text": t.text, "reply": t.reply} for t in ts]
        sessions.append({"id": s.id, "date": s.date, "turns": rows})
    dataset = {"sessions": sessions, "questions": [{"qid": "q", "ability": "abstention"}]}
    dataset["questions"][0] |= {"question": "?", "answer": "", "date": "2026-12-01"}
    dataset["questions"][0] |= {"evidence": [], "rubric": [], "verified": True}
    (tmp_path / "p.json").write_text(json.dumps(dataset))
    monkeypatch.setattr(claude_dataset, "OUT", tmp_path)
    monkeypatch.setattr(attach, "RESULTS", tmp_path)
    monkeypatch.setattr(attach.ledger, "RESULTS", tmp_path)
    real, writer = net["real_client"], net["writer_transport"]
    monkeypatch.setattr(  # the research builder makes its own writer client
        attach.httpx, "AsyncClient", lambda **kw: real(**{"transport": writer, **kw})
    )
    data.load.cache_clear()
    asyncio.run(
        attach.build(
            "claude:p+exchange",
            (),
            graph._client(),
            ("w", "https://w", "OPENROUTER_API_KEY"),
            mode="titles",
        )
    )
    data.load.cache_clear()
    research = [
        json.loads(line) for line in (tmp_path / "ledger-titles-claude:p+exchange.jsonl").open()
    ]
    asyncio.run(graph.build("p"))
    plugin = graph._load("p")["rows"]
    assert [(r["thread"], r["fact"], r["block"]) for r in plugin] == [
        (r["thread"], r["fact"], r["block"]) for r in research
    ]


def test_an_exchange_that_sets_a_rule_and_answers_the_question_keeps_its_reply(net, monkeypatch):
    monkeypatch.setenv("MEMTECH_GRAPH_READ", "classic")
    history = _history(60, 3000)
    history[A][3] = (
        history[A][3][0],
        f"{RULE}; also {CODENAME}",
        "noted, and the code freeze starts on monday",
    )
    _store("p", history)
    asyncio.run(graph.build("p"))
    context, _ = asyncio.run(graph.read("p", "what is the release codename?", "2026-12-01"))
    assert "Standing instructions" in context and "code freeze starts on monday" in context


def test_default_reader_reuses_index_and_handles_hook_budget(net, monkeypatch):
    from memtech.memory import combined

    monkeypatch.delenv("MEMTECH_GRAPH_READ", raising=False)
    _store("p", _history(60, 3000))
    asyncio.run(graph.build("p"))
    count = net["writer"]
    state = graph._load("p")
    assert len(state["subjects"]) == 2
    asyncio.run(graph.build("p"))
    assert net["writer"] == count
    context, n = asyncio.run(graph.read("p", "what is the release codename?", budget=9910))
    assert CODENAME in context and combined.HEADER in context and RULE in context
    assert "AI-assisted sessions" in context and recall.units(context) <= 9910 and n >= 3
    # A new fact invalidates only its own session index.
    q, _ = graph.question(store.turns("p"))
    state["rows"][0]["fact"] += " (changed)"
    assert not combined.ready(q, state)

    async def refresh():
        async with graph._writer_http() as http:
            await combined.index("p", q, state, http)

    asyncio.run(refresh())
    assert net["writer"] == count + 1 and combined.ready(q, state)


def test_upgrade_of_existing_graph_serves_classic_while_building(net, monkeypatch):
    from memtech.memory import combined

    _store("p", _history(60, 3000))
    monkeypatch.setenv("MEMTECH_GRAPH_READ", "classic")
    asyncio.run(graph.build("p"))
    assert "subjects" not in graph._load("p")
    monkeypatch.delenv("MEMTECH_GRAPH_READ")
    builds = []
    monkeypatch.setattr(graph, "start_build", builds.append)
    text, _ = asyncio.run(graph.read("p", "what is the release codename?"))
    assert CODENAME in text and builds == ["p"] and combined.HEADER not in text
    (store.HOME / "classic").touch()
    assert not combined.enabled()
    monkeypatch.setenv("MEMTECH_GRAPH_READ", "combined")
    assert combined.enabled()


def test_combined_packing_counts_surrogate_pairs(net):
    from memtech.memory import combined

    units = [(0.99, None, 0, "🌿" * 500), (0.81, None, 1, "🌀" * 70), (0.29, None, 2, "reject")]
    out, n = combined.pack(None, units, "", 700)
    assert n == 1 and out.endswith("🌀" * 70) and recall.units(out) <= 700
