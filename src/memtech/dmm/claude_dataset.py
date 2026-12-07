"""A memory benchmark from a Claude Code project: typed facts extracted from the transcripts,
questions of BEAM's abilities synthesized from the facts with their evidence turns, each question
verified against its cited turns, and a review sheet for the human who lived the sessions.

    uv run datasets build claude:-Users-gkirgizov-dev-memtech[@<version>]

The writer is local `claude -p` (sonnet, high effort); `--openrouter MODEL` uses OpenRouter instead.
Output: `data/claude/<name>.json` (history + facts + questions; local only, never committed) and
`data/claude/<name>-review.md`. Load as `data.load("claude:<name>")`.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import random
import re
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

import httpx
from dotenv import load_dotenv
from rich.progress import MofNCompleteColumn, Progress, TimeElapsedColumn

from memtech.dmm import claude_sessions as cs

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "data" / "claude"
EFFORT = "high"
CONCURRENCY = 4
KEY_ENV = "OPENROUTER_API"
SYSTEM = "You turn conversation transcripts into benchmark data. Reply in exactly the format asked."
CLAUDE_FLAGS = (
    "--tools", "",
    "--no-session-persistence",
    "--setting-sources", "",
    "--strict-mcp-config",
    "--disable-slash-commands",
    "--output-format", "json",
)  # fmt: skip
BLOCK = 10
TEXT_WINDOW = 2500  # chars of a turn the extractor sees; the verifier sees the same
REPLY_WINDOW = 1500
PER_ABILITY = 6
ABILITIES = (
    "information_extraction",
    "knowledge_update",
    "temporal_reasoning",
    "instruction_following",
    "summarization",
    "abstention",
)

FACTS_PROMPT = (
    "Below is a stretch of a conversation between a user and an AI coding assistant, as numbered "
    "turns (the user's message, then the assistant's reply). Extract the facts worth remembering "
    "about the user and their project: decisions, preferences and standing instructions, named "
    "things with values (numbers, versions, budgets, dates, names), events with dates, plans, "
    "and changes of an earlier value. One JSON object per line with keys: type (one of "
    "decision | preference | rule | value | event | plan | update), attribute (short name of "
    "what the fact is about), value (the fact itself, one sentence, keep numbers and names), "
    "turns (list of the bracketed turn numbers it comes from, e.g. [2, 3]). Output only JSON "
    "lines.\n\n{turns}"
)
QUESTION_PROMPT = {
    "information_extraction": (
        "Write a question a user might later ask their assistant whose answer is exactly this "
        'fact, without hinting at the answer. Return JSON: {{"question": ..., "answer": ..., '
        '"rubric": [one checkable statement the answer must contain]}}.\n\nFact ({date}): {fact}'
    ),
    "knowledge_update": (
        "Two dated facts about the same attribute; the later one replaced the earlier. Write a "
        "question asking for the CURRENT value without hinting at either value. Return JSON: "
        '{{"question": ..., "answer": the later value, "rubric": ["mentions <later value>", '
        '"does not present <earlier value> as current"]}} with the values filled in.\n\n'
        "Earlier ({date0}): {fact0}\nLater ({date}): {fact}"
    ),
    "temporal_reasoning": (
        "A dated fact. Write a question that asks WHEN this happened (a date, or which month), "
        'without hinting at the date. Return JSON: {{"question": ..., "answer": the date, '
        '"rubric": ["gives the date <date> (month and day, or the month)"]}} with the date '
        "filled in.\n\nFact ({date}): {fact}"
    ),
    "instruction_following": (
        "A standing instruction or preference the user gave. Write a request the user might make "
        "later where a good assistant must apply this instruction without being reminded. Return "
        'JSON: {{"question": the request, "answer": how the instruction shapes the reply, '
        '"rubric": ["the reply applies: <instruction>"]}} with the instruction filled in.\n\n'
        "Instruction ({date}): {fact}"
    ),
    "summarization": (
        "Facts on one topic. Write a question asking the assistant to summarize what the user did "
        'or decided about this topic. Return JSON: {{"question": ..., "answer": a short summary, '
        '"rubric": [three checkable statements from the facts]}}.\n\n{facts}'
    ),
    "abstention": (
        "A fact about the user. Invent a plausible question about a CLOSELY RELATED attribute the "
        "user never mentioned (change the entity or the attribute, keep the domain), so that the "
        'right answer is that there is no such information. Return JSON: {{"question": ..., '
        '"answer": "no information", "rubric": ["says the information is not available, '
        'does not invent a value"]}}.\n\nFact: {fact}'
    ),
}
VERIFY_PROMPT = (
    "Question: {question}\nProposed answer: {answer}\n\nEvidence turns from the conversation, "
    "each with its date:\n{evidence}\n\nIs the proposed answer fully supported by the evidence "
    "and unambiguous (no other reading of the evidence gives a different answer)? Reply with "
    'JSON: {{"supported": true|false, "reason": one sentence}}.'
)
VERIFY_UPDATE_PROMPT = (
    "Question: {question}\nProposed answer, the current value: {answer}\n\nEarlier turns, said "
    "to give the value that was later replaced:\n{stale}\n\nLater turns, said to give the current "
    "value:\n{evidence}\n\nTwo checks, both must hold: the later turns state the proposed answer "
    "as the value of what the question asks about; the earlier turns state a different, earlier "
    "value of the same thing, which the later turns replaced. Reply with JSON: "
    '{{"supported": true|false, "reason": one sentence}}.'
)
VERIFY_INSTRUCTION_PROMPT = (
    "The evidence turns are said to contain a standing instruction or preference the user gave.\n"
    "A later request: {question}\nHow a good reply applies the instruction: {answer}\n\nEvidence "
    "turns:\n{evidence}\n\nDoes the user state that instruction in the evidence (in the user's "
    "own words, not as the assistant's plan), and is the request one it applies to? Reply with "
    'JSON: {{"supported": true|false, "reason": one sentence}}.'
)


def claude_writer(model: str):
    """A plain model call through the local `claude -p`: no tools, settings, hooks or session."""
    gate = asyncio.Semaphore(CONCURRENCY)
    cmd = ("claude", "-p", "--model", model, "--effort", EFFORT, "--system-prompt", SYSTEM)

    async def call(prompt: str, max_tokens: int = 0) -> str:
        for attempt in range(5):
            async with gate:
                proc = await asyncio.create_subprocess_exec(
                    *cmd,
                    *CLAUDE_FLAGS,
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    cwd=tempfile.gettempdir(),
                )
                out, err = await proc.communicate(prompt.encode())
            try:
                d = json.loads(out)
            except json.JSONDecodeError:
                d = {"is_error": True, "result": err.decode()[-500:]}
            if not d.get("is_error"):
                return d["result"]
            print(
                f"claude -p failed ({attempt + 1}/5): {str(d.get('result'))[:300]}", file=sys.stderr
            )
            await asyncio.sleep(15 * 2**attempt)
        raise RuntimeError(f"claude -p failed 5 times: {d.get('result')}")

    return call


def openrouter_writer(http: httpx.AsyncClient, model: str):
    async def call(prompt: str, max_tokens: int = 1200) -> str:
        body = {
            "model": model,
            "temperature": 0,
            "max_tokens": max_tokens + 4000,  # a reasoning model spends tokens before it answers
            "reasoning": {"effort": "low"},  # ignored by models that do not reason
            "messages": [{"role": "user", "content": prompt}],
        }
        for attempt in range(5):
            resp = await http.post("/chat/completions", json=body)
            if resp.status_code in (429, 500, 502, 503) and attempt < 4:
                await asyncio.sleep(2**attempt)
                continue
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"] or ""

    return call


async def _gather(progress: Progress | None, label: str, jobs: list) -> None:
    if progress is None:
        await asyncio.gather(*jobs)
        return
    task = progress.add_task(label, total=len(jobs))

    async def tick(job) -> None:
        await job
        progress.advance(task)

    await asyncio.gather(*(tick(j) for j in jobs))


def _json_lines(text: str) -> list[dict]:
    out = []
    for line in text.splitlines():
        line = line.strip().strip("`").strip(",")
        if line.startswith("{"):
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return out


def _json_obj(text: str) -> dict | None:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return None


def history(slug: str, automated: bool = False) -> list[dict]:
    """Sessions with numbered turns; ids follow the benchmark convention c1s<k>_<i>."""
    out = []
    for k, (sid, turns) in enumerate(cs.load_project(slug, automated=automated).items()):
        out.append(
            {
                "id": f"c1s{k}",
                "source": sid,
                "date": turns[0].date,
                "turns": [
                    {"id": f"c1s{k}_{i}", "date": t.date, "text": t.text, "reply": t.reply}
                    for i, t in enumerate(turns)
                ],
            }
        )
    return out


async def extract_facts(call, sessions: list[dict], progress: Progress | None = None) -> list[dict]:
    facts = []

    async def one(sess: dict, start: int) -> None:
        block = sess["turns"][start : start + BLOCK]
        listing = "\n\n".join(
            f"[{n + 1}] ({t['date']})\nUser: {t['text'][:TEXT_WINDOW]}\n"
            f"Assistant: {t['reply'][:REPLY_WINDOW]}"
            for n, t in enumerate(block)
        )
        text = await call(FACTS_PROMPT.format(turns=listing))
        for f in _json_lines(text):
            turns = []
            for x in f.get("turns") or []:
                m = re.search(r"\d+", str(x))
                if m and 1 <= int(m.group()) <= len(block):
                    turns.append(block[int(m.group()) - 1]["id"])
            if not turns:
                continue  # a fact without a source cannot be verified
            if f.get("value") and f.get("type"):
                facts.append(
                    {
                        "type": str(f["type"]).lower(),
                        "attribute": str(f.get("attribute", "")).strip(),
                        "value": str(f["value"]).strip(),
                        "turns": turns,
                        "date": next(t["date"] for t in block if t["id"] == turns[0]),
                        "session": sess["id"],
                    }
                )

    blocks = [one(s, i) for s in sessions for i in range(0, len(s["turns"]), BLOCK)]
    await _gather(progress, "facts", blocks)
    facts.sort(key=lambda f: (f["date"], f["turns"][0]))
    return facts


def _pick(facts: list[dict], ability: str, rng: random.Random, n: int) -> list[dict]:
    """Material for each ability: single facts, update pairs, dated events, rules, topics."""
    by_attr: dict[str, list[dict]] = defaultdict(list)
    for f in facts:
        if f["attribute"]:
            by_attr[f["attribute"].lower()].append(f)
    if ability == "knowledge_update":
        pairs, seen = [], set()
        keys = list(by_attr)
        words = {k: set(re.findall(r"[a-z0-9]+", k)) for k in keys}
        for i, k in enumerate(keys):
            group = [k] + [
                o
                for o in keys[i + 1 :]
                if words[k] and len(words[k] & words[o]) / len(words[k] | words[o]) >= 0.5
            ]
            fs = sorted((f for g in group for f in by_attr[g]), key=lambda f: f["date"])
            if (
                len(fs) >= 2
                and fs[0]["value"] != fs[-1]["value"]
                and fs[0]["date"] < fs[-1]["date"]
                and (fs[0]["value"], fs[-1]["value"]) not in seen
            ):
                seen.add((fs[0]["value"], fs[-1]["value"]))
                pairs.append({"fact0": fs[0], "fact": fs[-1]})
        rng.shuffle(pairs)
        return pairs[:n]
    if ability == "summarization":
        topics = [fs for fs in by_attr.values() if len({f["date"] for f in fs}) >= 3]
        rng.shuffle(topics)
        return [{"facts": fs[:6]} for fs in topics[:n]]
    pool = {
        "information_extraction": [f for f in facts if f["type"] in ("value", "decision", "plan")],
        "temporal_reasoning": [f for f in facts if f["type"] in ("event", "decision", "update")],
        "instruction_following": [f for f in facts if f["type"] in ("rule", "preference")],
        "abstention": [f for f in facts if f["type"] in ("value", "decision")],
    }[ability]
    rng.shuffle(pool)
    return [{"fact": f} for f in pool[:n]]


async def synthesize(
    call, facts: list[dict], today: str, rng, progress: Progress | None = None
) -> list[dict]:
    questions = []

    async def one(ability: str, k: int, material: dict) -> None:
        if "facts" in material:
            fs = material["facts"]
            prompt = QUESTION_PROMPT[ability].format(
                facts="\n".join(f"({f['date']}) {f['value']}" for f in fs)
            )
            evidence = [t for f in fs for t in f["turns"]]
        elif "fact0" in material:
            f0, f1 = material["fact0"], material["fact"]
            prompt = QUESTION_PROMPT[ability].format(
                date0=f0["date"], fact0=f0["value"], date=f1["date"], fact=f1["value"]
            )
            evidence = f1["turns"]
            material["stale"] = f0["turns"]
        else:
            f = material["fact"]
            prompt = QUESTION_PROMPT[ability].format(date=f["date"], fact=f["value"], today=today)
            evidence = [] if ability == "abstention" else f["turns"]
        obj = _json_obj(await call(prompt, 600))
        if not obj or not obj.get("question"):
            return
        questions.append(
            {
                "qid": f"claude-{ability}-{k}",
                "ability": ability,
                "question": obj["question"],
                "answer": str(obj.get("answer", "")),
                "rubric": [str(x) for x in obj.get("rubric", [])][:4],
                "evidence": sorted(set(evidence)),
                "stale": material.get("stale", []),
                "date": today,
            }
        )

    jobs = []
    for ability in ABILITIES:
        for k, material in enumerate(_pick(facts, ability, rng, PER_ABILITY)):
            jobs.append(one(ability, k, material))
    await _gather(progress, "questions", jobs)
    return questions


async def verify(
    call, questions: list[dict], turns_by_id: dict[str, dict], progress: Progress | None = None
) -> None:
    def listing(ids: list[str]) -> str:
        return "\n\n".join(
            f"[{i}] ({turns_by_id[i]['date']}) User: {turns_by_id[i]['text'][:TEXT_WINDOW]}\n"
            f"Assistant: {turns_by_id[i]['reply'][:REPLY_WINDOW]}"
            for i in ids
            if i in turns_by_id
        )

    async def one(q: dict) -> None:
        if q["ability"] == "abstention":
            q["verified"] = True  # checked by the human: nothing to cite
            return
        fields = {
            "question": q["question"],
            "answer": q["answer"],
            "evidence": listing(q["evidence"]),
        }
        if q["ability"] == "knowledge_update":
            prompt = VERIFY_UPDATE_PROMPT.format(stale=listing(q["stale"]), **fields)
        elif q["ability"] == "instruction_following":
            prompt = VERIFY_INSTRUCTION_PROMPT.format(**fields)
        else:
            prompt = VERIFY_PROMPT.format(**fields)
        obj = _json_obj(await call(prompt, 300))
        q["verified"] = bool(obj and obj.get("supported"))
        q["verify_note"] = (obj or {}).get("reason", "")

    await _gather(progress, "verification", [one(q) for q in questions])


async def build(
    name: str,
    model: str = "sonnet",
    openrouter: str = "",
    automated: bool = False,
    seed: int = 0,
    verifier: str = "",
) -> str:
    """`name` is the project slug, optionally with `@<version>` to keep several builds of it."""
    project = name.split("@")[0]
    sessions = history(project, automated)
    turns_by_id = {t["id"]: t for s in sessions for t in s["turns"]}
    today = max(t["date"] for t in turns_by_id.values())
    async with contextlib.AsyncExitStack() as stack:
        if openrouter:
            load_dotenv(ROOT / ".env")
            http = await stack.enter_async_context(
                httpx.AsyncClient(
                    base_url="https://openrouter.ai/api/v1",
                    headers={"Authorization": f"Bearer {os.environ[KEY_ENV]}"},
                    timeout=180,
                )
            )
            call, writer = openrouter_writer(http, openrouter), f"openrouter {openrouter}"
            if verifier:  # a model checking its own questions passes what it got wrong
                check, writer = (
                    openrouter_writer(http, verifier),
                    f"{writer}, verified by {verifier}",
                )
        else:
            call, writer = claude_writer(model), f"claude -p {model} {EFFORT}"
        progress = stack.enter_context(
            Progress(*Progress.get_default_columns(), MofNCompleteColumn(), TimeElapsedColumn())
        )
        facts = await extract_facts(call, sessions, progress)
        questions = await synthesize(call, facts, today, random.Random(seed), progress)
        await verify(check if openrouter and verifier else call, questions, turns_by_id, progress)
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{name}.json"
    path.write_text(
        json.dumps(
            {
                "project": project,
                "writer": writer,
                "automated_turns": automated,
                "sessions": sessions,
                "facts": facts,
                "questions": questions,
            },
            indent=1,
        )
    )
    review(name)
    kept = sum(q.get("verified", False) for q in questions)
    return (
        f"{path}: {len(sessions)} sessions, {len(turns_by_id)} turns, {len(facts)} facts, "
        f"{len(questions)} questions ({kept} verified)"
    )


def review(slug: str) -> Path:
    """A sheet for the human: strike what is wrong, the loader keeps rows marked verified."""
    d = json.loads((OUT / f"{slug}.json").read_text())
    turns = {t["id"]: t for s in d["sessions"] for t in s["turns"]}
    lines = [
        f"# Review: {slug}",
        "",
        "Mark a question wrong by changing its `verified` to false in the JSON.",
        "",
    ]
    for q in d["questions"]:
        ev = "; ".join(
            f"{i} ({turns[i]['date']}): {turns[i]['text'][:160]!r}"
            for i in q["evidence"][:3]
            if i in turns
        )
        lines.append(
            f"- **{q['qid']}** [{'ok' if q.get('verified') else 'UNVERIFIED'}] {q['question']}\n"
            f"  answer: {q['answer']}\n  rubric: {q['rubric']}\n"
            f"  evidence: {ev or '(none: abstention)'}"
        )
    path = OUT / f"{slug}-review.md"
    path.write_text("\n".join(lines))
    return path


def _items(sid: str, sess_id: str, turns: list[dict], evidence: set, atom: str) -> list:
    """A session's memory items: whole turns, turns scored with their reply as the plugin scores
    them (`exchange`), or pieces of bounded size (`segment`, ids numbered within the session)."""
    from memtech.dmm import data
    from memtech.memory import recall
    from memtech.memory.pieces import piece_item, segment

    out = []
    for i, t in enumerate(turns):
        turn = cs.Turn(sid, i, t["date"], t["text"], t["reply"])
        gold = t["id"] in evidence
        if atom == "segment":
            for p in segment([turn]):
                pid = f"{sid}_{len(out)}"
                text, reply = (p.text, "") if p.role == "user" else ("", p.text)
                item = data.Item(
                    f"answer_{pid}" if gold else pid, sess_id, text, t["date"], reply, piece_item(p)
                )
                out.append(item)
            continue
        framed = recall._exchange(turn) if atom == "exchange" else ""
        tid = f"answer_{t['id']}" if gold else t["id"]
        out.append(data.Item(tid, sess_id, t["text"], t["date"], t["reply"], framed))
    return out


def load(name: str):
    """The project as benchmark questions: each verified question's evidence turns carry the
    `answer_` prefix, abstention questions have none; the history is the same for every question.
    `name` is `<slug>[@<version>][+exchange|+segment]`, the suffix choosing the memory items."""
    from memtech.dmm import data

    slug, _, atom = name.partition("+")
    d = json.loads((OUT / f"{slug}.json").read_text())
    out = []
    for q in d["questions"]:
        if not q.get("verified"):
            continue
        evidence = set(q["evidence"])
        turns, sessions = [], []
        for s in d["sessions"]:
            sid = s["id"]
            hit = any(t["id"] in evidence for t in s["turns"])
            sess_id = f"answer_{sid}" if hit else sid
            turns += _items(sid, sess_id, s["turns"], evidence, atom)
            sessions.append(
                data.Item(sess_id, sess_id, " ".join(t["text"] for t in s["turns"]), s["date"])
            )
        out.append(
            data.Question(
                qid=q["qid"],
                qtype=q["ability"],
                question=q["question"],
                answer=q["answer"],
                date=q["date"],
                answer_session_ids=tuple(
                    s.session_id for s in sessions if s.id.startswith("answer_")
                ),
                turns=tuple(turns),
                sessions=tuple(sessions),
                abstention_override=q["ability"] == "abstention",
                stale_ids=tuple(q.get("stale", [])),
                rubric=tuple(q["rubric"]),
            )
        )
    return tuple(out)
