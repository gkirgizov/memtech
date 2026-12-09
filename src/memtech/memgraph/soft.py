"""The soft read path: every cap replaced by confidence-weighted allocation under one budget.

Every scored node carries a calibrated probability (calib.py), a scoring cost (its children's
items) and a reading cost (its payload). At each level candidates open in order of probability
per scoring token until the level's share of the scan budget is spent; threads are scanned in
proportion to their theme's probability; the context admits messages and threads by calibrated
probability alone, after the standing-rules slot. When nothing clears the gate the scan budget
doubles once before the context is left empty.
"""

from __future__ import annotations

import asyncio
import dataclasses
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

from memtech.dmm import data, ledger

from . import calib, walk
from .store import Graph


@dataclass
class SoftConfig:
    budget: int = 16000  # context chars
    scan_budget: int = 30000  # filter tokens per query across all levels (flat at 1M ≈ 156k)
    shares: dict = field(
        default_factory=lambda: {
            "session": 0.30,
            "thread": 0.20,
            "block": 0.15,
            "message": 0.35,
        }
    )
    lexical_k: int = 20
    adaptive: float | None = None  # open nodes in score order until this share of the score mass is
    # covered, within the level's budget (a cap that keeps spend predictable); None = budget only
    gate: float = 0.3
    gate_floor: float | None = None  # after widening, fill when the best score is above this
    widen: float = 2.0
    rules_chars: int = 2000
    rules_tau: float = 0.5
    rules_flag: str = "rule"  # rule = the v1 flag; rule2 = strict flag with revisions retired
    session_gran: str = "stopics"  # session item: its thread titles (7× cheaper) | shead = openings
    calibrated: bool = True  # calibrated probabilities for scan allocation and the gate
    calibrated_context: bool = False  # cross-level admission needs a utility model, not just p
    first_block: bool = False  # "first / initial / earliest" questions also open the earliest
    # candidate block whose score clears 0.3 (repair 7)
    themes: bool = True  # scan threads through themes when the graph has them
    thread_scan_cap: int = 150  # score every thread up to this many; above, themes allocate
    thread_mass: float | None = None  # keep threads in score order up to this share of their mass
    adaptive_levels: tuple[str, ...] = ("session", "block")  # where the stop rule applies
    stop_rule: str = "mass"  # mass: share of raw score mass; remaining: calibrated expected
    # evidence left unopened falls below `remaining_eps`
    remaining_eps: float = 0.5
    thread_share: float = 0.5  # most of the context budget threads may take (1.0 = no cap)
    block_per_cost: bool = False  # by P, as uneven blocks need; True: P per token (held out: same)
    session_per_cost: bool = True  # False: sessions open by P alone, whatever their size
    screen_path: Path | None = None  # the session screen's weights, where results/dmm is absent


REF_MESSAGE_TOKENS = 197  # the costliest messages the read path was benchmarked on (BEAM-1M)


def _unit(g: Graph) -> float:
    """Block and message budgets buy messages. Where a message costs more than on any benchmarked
    corpus they grow with it, so the walk opens as many blocks and scores as many messages."""
    ms = g.of_kind("message")
    return max(1.0, walk.est_tokens(g, "message", ms) / len(ms) / REF_MESSAGE_TOKENS) if ms else 1.0


_FIRST = re.compile(r"\b(first|initial(ly)?|earliest|originally|at first)\b", re.I)


def _p(level: str, p: dict, cfg: SoftConfig) -> dict:
    return calib.apply(level, p) if cfg.calibrated else p


def _greedy(
    cands: list[tuple[int, float, int]],
    budget: float,
    mass: float | None = None,
    remaining: float | None = None,
    per_cost: bool = True,
) -> list[int]:
    """Open nodes by probability per cost until the budget is spent. `mass`: stop once the opened
    nodes hold that share of the probability mass. `remaining`: stop once the probability mass
    still unopened (calibrated: expected evidence nodes left) falls below it."""
    out, spent, got = [], 0, 0.0
    total = sum(p for _, p, _ in cands) or 1.0
    for n, prob, c in sorted(cands, key=lambda x: -x[1] / max(1, x[2]) if per_cost else -x[1]):
        if out and mass is not None and got >= mass * total:
            break
        if out and remaining is not None and total - got < remaining:
            break
        if spent + c > budget and out:
            continue
        out.append(n)
        spent += c
        got += prob
    return out


def _stop(cfg: SoftConfig, level: str) -> dict:
    if level not in cfg.adaptive_levels or cfg.adaptive is None:
        return {}
    if cfg.stop_rule == "remaining":
        return {"remaining": cfg.remaining_eps}
    return {"mass": cfg.adaptive}


def _child_cost(g: Graph, level: str, node: int) -> int:
    return walk.est_tokens(g, level, g.children("child", [node]))


async def recall(g: Graph, q: data.Question, scorer: walk.Scorer, cfg: SoftConfig) -> walk.Result:
    res = walk.Result()
    block_of = g.parent_of()
    bm = await scorer.lexical(g, q)
    lexical = sorted(bm, key=lambda k: -bm[k])[: cfg.lexical_k]
    scan = cfg.scan_budget
    unit = _unit(g)
    walk_cost = sum(
        v * scan * (unit if k in ("block", "message") else 1) for k, v in cfg.shares.items()
    )
    ms = g.of_kind("message")
    if walk.est_tokens(g, "message", ms) <= walk_cost:
        res.p_message = await scorer.score(g, q, "message", ms)
        res.tokens += walk.est_tokens(g, "message", ms)
        res.flat = True
        assemble(g, q, res, cfg)
        return res

    async def pass_(scan: float, opened_blocks: set[int]) -> None:
        candidates: set[int] = {block_of[m] for m in lexical}

        async def sessions() -> None:
            ss = g.of_kind("session")
            if len(ss) <= 1:
                res.sessions_opened = ss
            else:
                if not res.p_session:
                    res.p_session = await scorer.score(g, q, "session", ss)
                    res.tokens += walk.est_tokens(g, "session", ss)
                model = cfg.screen_path or (
                    walk.screen.MODEL
                    if cfg.session_gran == "shead"
                    else walk.RESULTS / f"screen-{cfg.session_gran}-lf0.0.json"
                )
                p = walk._screen(g, res.p_session, bm, model)
                cands = [(s, p[s], _child_cost(g, "block", s)) for s in ss]
                res.sessions_opened = _greedy(
                    cands,
                    cfg.shares["session"] * scan,
                    per_cost=cfg.session_per_cost,
                    **_stop(cfg, "session"),
                )
            candidates.update(g.children("child", res.sessions_opened))

        async def threads() -> None:
            ts = [t for t in g.of_kind("thread") if len(g.payload[t].facts) >= ledger.MIN_FACTS]
            themes = g.of_kind("theme")
            budget = cfg.shares["thread"] * scan
            use_themes = cfg.themes and themes and len(ts) > cfg.thread_scan_cap
            if use_themes:
                if not res.p_theme:
                    res.p_theme = await scorer.score(g, q, "theme", themes)
                    res.tokens += walk.est_tokens(g, "theme", themes)
                pt = _p("theme", res.p_theme, cfg)
                res.themes_opened = [t for t in themes if pt[t] >= 0.1]
                chosen: list[int] = []
                for th in sorted(themes, key=lambda t: -pt[t]):
                    members = [m for m in g.children("member", [th]) if m in set(ts)]
                    members.sort(key=lambda m: -len(g.payload[m].facts))
                    chosen += members[: math.ceil(pt[th] * len(members))] if pt[th] >= 0.1 else []
                ts = list(dict.fromkeys(chosen))
            if not ts:
                return
            prior = {}
            if use_themes:  # a thread's prior is its theme's probability
                for th in themes:
                    for m in g.children("member", [th]):
                        prior[m] = max(prior.get(m, 0.0), pt[th])
            cands = [(t, prior.get(t, 1.0), walk.est_tokens(g, "thread", [t])) for t in ts]
            ts = _greedy(cands, budget, **_stop(cfg, "thread")) if use_themes else ts
            new = [t for t in ts if t not in res.p_thread]
            if new:
                res.p_thread.update(await scorer.score(g, q, "thread", new))
                res.tokens += walk.est_tokens(g, "thread", new)
            if "thread" in cfg.adaptive_levels and res.p_thread:  # keep the confident mass only
                pt_ = res.p_thread
                if cfg.stop_rule == "remaining":
                    pt_ = calib.apply("thread", res.p_thread)
                keep = _greedy(
                    [(t, pt_[t], 1) for t in res.p_thread], 10**9, **_stop(cfg, "thread")
                )
                res.p_thread = {t: res.p_thread[t] for t in keep}

        await asyncio.gather(sessions(), threads())
        cand = sorted(candidates - set(res.p_block))
        if cand:
            res.p_block.update(await scorer.score(g, q, "block", cand))
            res.tokens += walk.est_tokens(g, "block", cand)
        pb = _p("block", res.p_block, cfg)
        if cfg.stop_rule == "remaining":  # the stop needs calibrated probabilities
            pb = calib.apply("block", res.p_block)
        cands = [(b, pb[b], _child_cost(g, "message", b)) for b in pb if b not in opened_blocks]
        opened = _greedy(
            cands,
            cfg.shares["block"] * scan * unit,
            per_cost=cfg.block_per_cost,
            **_stop(cfg, "block"),
        )
        if cfg.first_block and _FIRST.search(q.question):
            early = [b for b in pb if pb[b] >= 0.3]
            if early:
                opened.append(min(early))  # node ids follow storage order
        opened_blocks.update(opened)
        res.blocks_opened = sorted(opened_blocks)
        wanted = set(g.children("child", res.blocks_opened)) | set(lexical)
        new = sorted(wanted - set(res.p_message))
        cands = [(m, pb.get(block_of[m], 0.5), walk.est_tokens(g, "message", [m])) for m in new]
        to_score = _greedy(cands, cfg.shares["message"] * scan * unit) if new else []
        if to_score:
            res.p_message.update(await scorer.score(g, q, "message", to_score))
            res.tokens += walk.est_tokens(g, "message", to_score)

    opened: set[int] = set()
    await pass_(scan, opened)
    if not _clears_gate(res, cfg) and cfg.widen:
        res.widened = True
        await pass_(scan * cfg.widen, opened)
    assemble(g, q, res, cfg)
    return res


def _clears_gate(res: walk.Result, cfg: SoftConfig) -> bool:
    """The raw-scale gate, expressed per level in calibrated units when calibration is on."""
    pm, pt = _p("message", res.p_message, cfg), _p("thread", res.p_thread, cfg)
    gm = calib.gate("message", cfg.gate) if cfg.calibrated else cfg.gate
    gt = calib.gate("thread", cfg.gate) if cfg.calibrated else cfg.gate
    return max(pm.values(), default=0.0) >= gm or max(pt.values(), default=0.0) >= gt


def _above_floor(res: walk.Result, cfg: SoftConfig) -> bool:
    if cfg.gate_floor is None:
        return False
    pm, pt = _p("message", res.p_message, cfg), _p("thread", res.p_thread, cfg)
    fm = calib.gate("message", cfg.gate_floor) if cfg.calibrated else cfg.gate_floor
    ft = calib.gate("thread", cfg.gate_floor) if cfg.calibrated else cfg.gate_floor
    return max(pm.values(), default=0.0) >= fm or max(pt.values(), default=0.0) >= ft


def assemble(g: Graph, q: data.Question, res: walk.Result, cfg: SoftConfig) -> None:
    from memtech.dmm import qa

    if not _clears_gate(res, cfg) and not _above_floor(res, cfg):
        res.empty = True
        return
    ctx = dataclasses.replace(cfg, calibrated=cfg.calibrated and cfg.calibrated_context)
    pm, pt = _p("message", res.p_message, ctx), _p("thread", res.p_thread, ctx)
    # with calibrated admission a relevant thread counts for the evidence blocks it cites (dev
    # mean); with raw admission units are the filter's own scale and threads enter after messages
    k_thread = calib.param("thread_blocks_per_hit", 1.0) if ctx.calibrated else 1.0
    rule_p = g.flags.get(cfg.rules_flag) or g.flags.get("rule", {})
    used = 0
    flagged = [m for m, v in rule_p.items() if v >= cfg.rules_tau]
    for m in sorted(flagged, key=lambda m: -rule_p[m]):
        if used + len(walk.rule_text(g, m)) > cfg.rules_chars:
            break
        res.rules_shown.append(m)
        used += len(walk.rule_text(g, m))
    by_id = {t.id: t for t in q.turns}
    qid_of = {g.ids[n]: t.id for n, t in ((g.index[walk.canon(t.id)], t) for t in q.turns)}
    # ordered by expected evidence, not per char: evidence messages run longer than average, and
    # a per-char order fills the context with short confident messages (measured: −0.2 coverage)
    items: list[tuple[float, str, int, int]] = []  # expected evidence blocks, kind, node, chars
    for t, p in pt.items():
        items.append((p * k_thread, "thread", t, len(walk.thread_text(g, t))))
    for m, p in pm.items():
        if m in set(res.rules_shown):
            continue
        t = by_id[qid_of[g.ids[m]]]
        items.append((p, "message", m, len(t.text) + min(len(t.reply), qa.REPLY_CAP) + 40))
    spent, thread_chars = used, 0
    for _value, kind, n, chars in sorted(items, key=lambda x: -x[0]):
        if spent + chars > cfg.budget:
            continue
        if kind == "thread" and thread_chars + chars > cfg.thread_share * cfg.budget:
            continue
        spent += chars
        if kind == "thread":
            thread_chars += chars
        (res.threads_shown if kind == "thread" else res.messages_shown).append(n)
    res.p_message, res.p_thread = pm, pt  # the values the context was filled with
