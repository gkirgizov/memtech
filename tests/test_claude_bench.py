import json

from memtech.dmm import claude_sessions as cs
from memtech.dmm.claude_bench import quoted, render_pieces
from memtech.dmm.claude_sessions import Turn
from memtech.memory.pieces import SEG, piece_item, pieces, segment


def test_pieces_are_bounded_and_lose_nothing():
    text = "one line of a status report\n" * 40 + "\n" + "x" * 1500 + "\n\nthe tail"
    ps = pieces(text)
    assert all(len(p) <= SEG for p in ps)
    assert "".join(ps).replace("\n", "") == text.replace("\n", "")


def test_a_piece_of_a_reply_says_what_it_answers():
    t = Turn("s", 0, "2026-09-13", "set the budget cap to 40 dollars", "Done, the cap is $40.")
    user, reply = segment([t])
    assert "the user wrote" in piece_item(user)
    assert "set the budget cap" in piece_item(reply) and "assistant's reply" in piece_item(reply)


def test_render_shows_pieces_of_one_turn_together_best_turn_first():
    a = Turn("s", 0, "2026-09-13", "which db?", "postgres 16\n\n" + "noise\n" * 200)
    b = Turn("s", 1, "2026-09-14", "and the replica?", "eu-west")
    pa, pb = segment([a]), segment([b])
    hits = [(pb[1], 0.9), (pa[1], 0.8), (pa[0], 0.5), (pa[2], 0.1)]
    context, chosen = render_pieces(hits)
    assert len(chosen) == 3
    assert context.index("eu-west") < context.index("which db?") < context.index("postgres 16")
    assert context.count("[2026-09-13") == 1


def test_a_quote_must_come_from_the_context():
    context = "Assistant: Done. The cap is now $40 for the whole run."
    assert quoted("the cap is now $40", context)
    assert not quoted("the cap is now $50 for each run", context)


def test_a_project_includes_sessions_recovered_after_cleanup(tmp_path, monkeypatch):
    saved, live = tmp_path / "saved", tmp_path / "projects" / "p"
    saved.mkdir()
    live.mkdir(parents=True)
    turns = [{"id": f"x_{i}", "date": "2026-09-01", "text": f"t{i}", "reply": ""} for i in range(3)]
    old = {"id": "c1s0", "source": "old-session", "date": "2026-09-01", "turns": turns}
    (saved / "p.typed-turns.json").write_text(json.dumps({"sessions": [old]}))
    monkeypatch.setattr(cs, "SAVED", saved)
    monkeypatch.setattr(cs, "PROJECTS", tmp_path / "projects")
    assert list(cs.load_project("p", min_turns=1)) == ["old-session"]


def test_a_project_loads_as_turns_exchanges_or_pieces(tmp_path, monkeypatch):
    from memtech.dmm import claude_dataset, data
    from memtech.memgraph import build, walk

    turns = [
        {"id": "c1s0_0", "date": "2026-09-01", "text": "set the cap to 40", "reply": "Done."},
        {"id": "c1s0_1", "date": "2026-09-02", "text": "status?", "reply": "accuracy 0.71"},
    ]
    q = {"qid": "q", "ability": "information_extraction", "question": "accuracy?", "answer": "0.71"}
    q |= {"date": "2026-09-03", "evidence": ["c1s0_1"], "rubric": ["0.71"], "verified": True}
    d = {"sessions": [{"id": "c1s0", "date": "2026-09-01", "turns": turns}], "questions": [q]}
    (tmp_path / "p.json").write_text(json.dumps(d))
    monkeypatch.setattr(claude_dataset, "OUT", tmp_path)
    data.load.cache_clear()
    plain, exchange, pieces_ = (data.load(f"claude:p{a}")[0] for a in ("", "+exchange", "+segment"))
    assert [t.gold for t in plain.turns] == [False, True]
    assert [t.gold for t in pieces_.turns] == [False, False, True, True]
    g = build.build("claude:p+exchange", "c1", exchange)
    assert "The assistant replied" in walk.wrap(g, "message", g.of_kind("message")[1])
    data.load.cache_clear()


def test_the_context_is_judged_on_facts_not_on_the_answers_conduct():
    from memtech.dmm.claude_bench import facts_needed

    rubric = ["mentions the cap is $40", "does not present $30 as current"]
    assert facts_needed(rubric) == ["mentions the cap is $40"]
    assert facts_needed(["the reply applies: use just"]) == [
        "the user's standing instruction: use just"
    ]


def test_a_quote_matches_a_context_rendered_as_json():
    context = json.dumps([{"role": "assistant", "content": "pushed `dev` — at b8dd596.\nDone."}])
    assert quoted("pushed `dev` — at b8dd596. Done.", context)
