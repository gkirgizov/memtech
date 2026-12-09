import asyncio

import pytest

from memtech.dmm import data
from memtech.memgraph import arrays, build, walk
from memtech.memgraph.store import Graph


def _question() -> data.Question:
    turns = []
    for s in range(2):
        for i in range(12):
            gold = s == 1 and i == 3
            tid = f"{'answer_' if gold else ''}c1s{s}_{i}"
            text = "I moved to Lisbon in May" if gold else f"message {s}-{i} about cooking pasta"
            turns.append(
                data.Item(
                    tid, f"{'answer_' if s == 1 else ''}c1s{s}", text, f"2024-01-0{s + 1}", "ok"
                )
            )
    return data.Question(
        qid="beam1m-1-information_extraction-0",
        qtype="information_extraction",
        question="Which city did I move to?",
        answer="Lisbon",
        date="2024-02-01",
        answer_session_ids=("answer_c1s1",),
        turns=tuple(turns),
        sessions=(),
    )


LEDGER = [
    {
        "conv": "c1",
        "thread": "Move",
        "date": "2024-01-02",
        "fact": "moved to Lisbon",
        "block": "c1s1_0",
    },
    {
        "conv": "c1",
        "thread": "Move",
        "date": "2024-01-02",
        "fact": "found a flat there",
        "block": "c1s1_0",
    },
    {
        "conv": "c1",
        "thread": "Move",
        "date": "2024-01-02",
        "fact": "starts work there in June",
        "block": "c1s1_0",
    },
    {
        "conv": "c1",
        "thread": "Pasta",
        "date": "2024-01-01",
        "fact": "cooks pasta often",
        "block": "c1s0_0",
    },
]
RULES = [{"id": "c1s0_5", "rule": 0.9}]


def _graph(xp=None) -> tuple[Graph, data.Question]:
    q = _question()
    return build.build("none", "c1", q, LEDGER, RULES, xp), q


class Stub:
    async def score(self, g, q, level, nodes):
        gold = g.index["c1s1_3"]
        if level == "thread":
            return {n: (0.9 if g.payload[n].title == "Move" else 0.1) for n in nodes}
        return {
            n: (0.95 if n == gold or gold in g.descendants([n], "message") else 0.05) for n in nodes
        }

    async def lexical(self, g, q):
        return {m: float("Lisbon" in g.item[m]) for m in g.of_kind("message")}


@pytest.mark.parametrize("xp", [arrays.Numpy(), arrays.Torch()])
def test_structure(xp):
    g, q = _graph(xp)
    assert len(g.of_kind("session")) == 2 and len(g.of_kind("block")) == 4
    assert len(g.of_kind("message")) == 24 and len(g.of_kind("thread")) == 2
    s1 = g.index["c1s1"]
    assert g.descendants([s1], "message") == sorted(g.index[f"c1s1_{i}"] for i in range(12))
    move = g.index["c1/Move"]
    assert g.children("provenance", [move]) == [g.index["block:c1s1_0"]]
    assert g.flags["rule"] == {g.index["c1s0_5"]: 0.9}


def test_walk_reaches_gold_without_session_scan():
    g, q = _graph()
    cfg = walk.Config(sessions=None, thread_k=1, lexical_k=3, block_min=1)
    res = asyncio.run(walk.recall(g, q, Stub(), cfg))
    assert g.index["c1s1_3"] in res.messages_shown
    assert res.blocks_opened == [g.index["block:c1s1_0"]]
    assert [g.payload[t].title for t in res.threads_shown] == ["Move"]
    assert res.rules_shown == [g.index["c1s0_5"]]
    assert 0 < len(res.p_message) < 24 and res.tokens > 0
    text = walk.context_text(g, q, res)
    assert "Lisbon" in text and "Standing instructions" in text and "Thread: Move" in text


def test_gate_empties_context():
    g, q = _graph()

    class Low(Stub):
        async def score(self, g, q, level, nodes):
            return dict.fromkeys(nodes, 0.05)

    res = asyncio.run(walk.recall(g, q, Low(), walk.Config(sessions=None, thread_k=1, lexical_k=3)))
    assert res.empty and not res.messages_shown and walk.context_text(g, q, res) == ""


def test_cached_reports_missing_levels():
    g, q = _graph()
    with pytest.raises(walk.MissingScores):
        asyncio.run(walk.Cached("none").score(g, q, "message", g.of_kind("message")))


def test_live_scoring_refuses_a_session_item_the_graph_does_not_hold():
    scorer = walk.Hybrid("no-such-variant", None, session_gran="stopics")
    q = data.Question("q1", "", "?", "", "", (), (), ())
    with pytest.raises(RuntimeError, match="--gran stopics"):
        asyncio.run(scorer.score(None, q, "session", [0]))


def test_a_history_cheaper_to_read_whole_than_to_walk_is_read_whole():
    from memtech.memgraph import soft

    g, q = _graph()
    res = asyncio.run(soft.recall(g, q, Stub(), soft.SoftConfig(calibrated=False)))
    assert res.flat and set(res.p_message) == set(g.of_kind("message"))
    assert not res.blocks_opened and not res.p_session
    walked = asyncio.run(
        soft.recall(g, q, Stub(), soft.SoftConfig(calibrated=False, scan_budget=10))
    )
    assert not walked.flat and len(walked.p_message) < len(g.of_kind("message"))


def test_live_scores_come_back_in_the_order_asked_whichever_request_returns_first(tmp_path):
    import json

    import httpx

    from memtech.dmm.filter import SystemOne

    async def answer(request):
        qs = json.loads(request.content)["questions"]
        if len(qs) == 256:  # the first request returns last
            await asyncio.sleep(0.05)
        return httpx.Response(
            200, json={"answers": {k: {"noul": 0.5} for k in qs}, "usage": {"input_tokens": 1}}
        )

    g = Graph()
    nodes = [g.add(f"c1s0_{i}", "message", f"message {i}", "2024-01-01") for i in range(300)]
    client = SystemOne(
        "https://x",
        "m",
        None,
        cache_path=tmp_path / "c.sqlite",
        transport=httpx.MockTransport(answer),
    )
    out = asyncio.run(walk.Live(client).score(g, _question(), "message", nodes))
    assert list(out) == nodes


def test_a_long_session_opens_first_when_sessions_open_by_score():
    from memtech.memgraph import soft

    long_and_likely, short = (1, 0.9, 100), (2, 0.5, 10)  # node, score, tokens to open
    assert soft._greedy([long_and_likely, short], 100) == [2]
    assert soft._greedy([long_and_likely, short], 100, per_cost=False) == [1]
