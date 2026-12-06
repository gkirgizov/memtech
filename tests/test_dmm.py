import asyncio
import json

import httpx
import pytest

from memtech.dmm import data, filter, metrics


def test_retrieval_matches_hand_computation():
    all_ids = ["a_1", "answer_x_1", "b_1", "answer_y_2"]
    m = metrics.retrieval(["answer_x_1", "a_1", "answer_y_2", "b_1"], all_ids, k=2)
    assert m["recall_any@2"] == 1.0
    assert m["recall_all@2"] == 0.0
    assert m["ndcg_any@2"] == pytest.approx(0.5)  # dcg 1 vs ideal 1 + 1/log2(2)
    m3 = metrics.retrieval(["answer_x_1", "a_1", "answer_y_2", "b_1"], all_ids, k=3)
    assert m3["recall_all@3"] == 1.0


def test_turn_to_session_extends_k_to_distinct_sessions():
    ranked = ["s1_1", "s1_2", "answer_s2_1", "s3_1"]
    m = metrics.turn_to_session(ranked, ranked, k=2)
    assert m["recall_all@2"] == 1.0  # two turns of s1 count as one session


def test_auroc_ece_isotonic():
    assert metrics.auroc([0.9, 0.8, 0.1, 0.2], [True, True, False, False]) == 1.0
    assert metrics.auroc([0.5, 0.5], [True, False]) == 0.5
    assert metrics.ece([1.0, 0.0], [True, False]) == 0.0
    f = metrics.fit_isotonic([0.1, 0.4, 0.35, 0.8], [False, True, False, True])
    out = f([0.0, 0.2, 0.5, 1.0])
    assert all(a <= b for a, b in zip(out, out[1:], strict=False))


def _mock(handler_log):
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        handler_log.append(body)
        answers = {
            k: {"noul": 0.9 if "gold" in v["instructions"] else 0.1}
            for k, v in body["questions"].items()
        }
        return httpx.Response(200, json={"answers": answers, "usage": {"input_tokens": 100}})

    return httpx.MockTransport(handler)


def _question():
    items = tuple(
        data.Item(f"s{i}_1", f"s{i}", "gold fact" if i == 2 else "noise", "2023/05/01")
        for i in range(5)
    )
    return data.Question(
        "q1", "single-session-user", "what?", "x", "2023/05/30", ("s2",), items, items
    ), items


def test_branch_scorer_and_cache(tmp_path):
    log = []
    client = filter.SystemOne(
        base_url="http://kev",
        api_key_env=None,
        cache_path=tmp_path / "c.sqlite",
        transport=_mock(log),
    )
    q, items = _question()
    s = asyncio.run(filter.scorer(client, "branches", max_n=2)(q, items))
    assert s.scores[2] == 0.9 and max(s.scores[:2] + s.scores[3:]) == 0.1
    assert s.requests == 3 and s.tokens == 300 and len(log) == 3
    s2 = asyncio.run(filter.scorer(client, "branches", max_n=2)(q, items))
    assert s2.extra["cache_hits"] == 3 and len(log) == 3


def test_split_is_stratified_and_stable():
    try:
        qs = data.load("s")
    except FileNotFoundError:
        pytest.skip("LongMemEval not downloaded")
    a, b = data.split(qs), data.split(qs)
    assert a == b
    assert 95 <= sum(v == "dev" for v in a.values()) <= 105


def _write_rows(path, qid, scores):
    row = {
        "qid": qid,
        "qtype": "single-session-user",
        "split": "test",
        "scorable": True,
        "gran": "turn",
        "scores": scores,
        "tokens": 100,
        "usd": 1.0,
        "requests": 1,
        "ms": 10.0,
    }
    path.write_text(json.dumps(row) + "\n")


def test_rerank_and_fuse(tmp_path, monkeypatch):
    from memtech.dmm import arms

    monkeypatch.setattr(arms, "RESULTS", tmp_path)
    monkeypatch.setattr(
        arms, "_texts", lambda v, g: {"q": {"a_1": 10, "answer_b_1": 10, "c_1": 20}}
    )
    first, filt = tmp_path / "s-turn-first.jsonl", tmp_path / "s-turn-filt.jsonl"
    _write_rows(first, "q", {"a_1": 3.0, "answer_b_1": 2.0, "c_1": 1.0})
    _write_rows(filt, "q", {"a_1": 0.1, "answer_b_1": 0.95, "c_1": 0.9})
    r = json.loads(arms.rerank(first, filt, top=2).read_text())
    assert r["metrics"]["turn"]["recall_all@1"] == 1.0  # b promoted inside the top 2
    assert r["read_share"] == 0.5
    f = json.loads(arms.fuse(first, filt).read_text())
    assert f["metrics"]["turn"]["recall_all@1"] == 1.0  # ranks 2 and 1 beat 1 and 3


def test_beam_10m_batches_become_sessions_in_plan_order():
    from memtech.dmm.beam import _sessions

    def msg(i):
        return {"role": "user", "content": str(i)}

    nested = {
        "plan-10": [{"turns": [[msg(3)]]}],
        "plan-2": [{"turns": [[msg(1)]]}, {"turns": [[msg(2)]]}],
        "plan-3": None,
    }
    got = [[m["content"] for m in session] for session in _sessions([[msg(0)], nested])]
    assert got == [["0"], ["1"], ["2"], ["3"]]
