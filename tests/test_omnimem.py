import json
from datetime import UTC, datetime

import httpx
import pytest

from memtech.dmm.filter import SystemOne
from memtech.dmm.omnimem import FlatMemory, GraphMemory
from memtech.memory import graph, store


def _iso(raw: str, fmt: str) -> str:
    return datetime.strptime(raw, fmt).replace(tzinfo=UTC).isoformat()


@pytest.mark.parametrize(
    ("bench", "raw", "parse", "expected"),
    [
        ("lme", "2023/05/20 (Sat) 02:21", "%Y/%m/%d (%a) %H:%M", "2023/05/20 (Sat) 02:21"),
        ("beam", "March-05-2024", "%B-%d-%Y", "March 05 2024"),
        ("locomo", "1:56 pm on 8 May, 2023", "%I:%M %p on %d %B, %Y", "1:56 pm on 8 May, 2023"),
        (
            "locomo",
            "10:04 am on 19 December, 2023",
            "%I:%M %p on %d %B, %Y",
            "10:04 am on 19 December, 2023",
        ),
    ],
)
def test_dates_come_back_in_the_benchmark_format(tmp_path, bench, raw, parse, expected):
    mem = FlatMemory(tmp_path, bench)
    mem.add([{"role": "user", "content": "x", "chat_time": _iso(raw, parse)}], "u", "session_1")
    assert mem.items(mem._sessions("u"))[0].date == expected


def test_locomo_sessions_follow_their_number(tmp_path):
    mem = FlatMemory(tmp_path, "locomo")
    for key in ("session_10", "session_2"):
        mem.add([{"role": "user", "content": key, "chat_time": None}], "u", key)
    assert [it.text for it in mem.items(mem._sessions("u"))] == ["session_2", "session_10"]


def test_user_turns_carry_their_reply_and_lose_beam_markers(tmp_path):
    mem = FlatMemory(tmp_path, "beam")
    msgs = [
        {"role": "user", "content": "plan the trip ->-> 1,2"},
        {"role": "assistant", "content": "here is a plan"},
        {"role": "user", "content": "thanks"},
    ]
    mem.add(msgs, "u")
    items = mem.items(mem._sessions("u"))
    assert [(it.text, it.reply) for it in items] == [
        ("plan the trip", "here is a plan"),
        ("thanks", ""),
    ]


@pytest.fixture
def stub_net(tmp_path, monkeypatch):
    """The graph's filter and note writer, stubbed: only what names the codename is relevant."""
    monkeypatch.setattr(store, "HOME", tmp_path / "home")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test")

    def answer(request):
        qs = json.loads(request.content)["questions"]
        answers = {
            k: {"noul": 0.9 if "BLUE-HERON" in v["instructions"] else 0.05} for k, v in qs.items()
        }
        return httpx.Response(200, json={"answers": answers, "usage": {"input_tokens": 1}})

    def write(request):
        prompt = json.loads(request.content)["messages"][0]["content"]
        line = (
            "Release || the codename is BLUE-HERON"
            if "BLUE-HERON" in prompt
            else "Chores || a step"
        )
        usage = {"prompt_tokens": 1, "completion_tokens": 1}
        return httpx.Response(
            200, json={"choices": [{"message": {"content": line}}], "usage": usage}
        )

    cache = tmp_path / "cache.sqlite"
    filter_ = httpx.MockTransport(answer)
    monkeypatch.setattr(
        graph,
        "_client",
        lambda: SystemOne("https://x", "m", None, cache_path=cache, transport=filter_),
    )
    writer = httpx.MockTransport(write)
    monkeypatch.setattr(
        graph, "_writer_http", lambda: httpx.AsyncClient(base_url="https://w", transport=writer)
    )


def _session(n, when, fact_at=None):
    msgs = []
    for i in range(n):
        text = f"step {i}" + (": the release codename is BLUE-HERON" if i == fact_at else "")
        msgs += [
            {"role": "user", "content": text, "chat_time": when},
            {"role": "assistant", "content": "done " * 200},
        ]
    return msgs


def test_the_graph_answers_from_notes_written_as_sessions_arrive(tmp_path, stub_net):
    mem = GraphMemory(tmp_path / "state", "beam")
    mem.add(_session(60, "2024-03-05T00:00:00+00:00"), "u")
    mem.add(_session(60, "2024-03-09T00:00:00+00:00", fact_at=7), "u")
    assert graph.complete("u", store.turns("u"))
    assert "BLUE-HERON" in mem.search("what is the release codename?", "u")[0]


def test_a_long_harness_session_is_stored_in_order_as_sessions_of_ninety(tmp_path, stub_net):
    mem = GraphMemory(tmp_path / "state", "beam")
    mem.add(_session(200, "2024-03-05T00:00:00+00:00"), "u")
    mem.add(_session(5, "2024-03-05T00:00:00+00:00"), "u")
    q, _ = graph.question(store.turns("u"))
    assert len(q.sessions) == 4
    assert [it.text for it in q.turns] == [f"step {i}" for i in range(200)] + [
        f"step {i}" for i in range(5)
    ]
    mem.delete("u")
    assert not store.turns("u")


def test_the_graph_needs_replies(tmp_path, stub_net):
    with pytest.raises(ValueError, match="replies"):
        GraphMemory(tmp_path / "state", "locomo")
