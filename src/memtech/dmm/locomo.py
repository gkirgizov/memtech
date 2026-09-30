"""LoCoMo (Maharana et al., ACL 2024) in the LongMemEval shapes used by the rest of the pipeline.

Unit = one dialogue turn of either speaker (there is no assistant side); a shared photo is kept as
its caption. Evidence ids `D<session>:<turn>` map to turns; ids follow LongMemEval's convention so
`metrics` works unchanged. Adversarial questions (category 5) ask about something never said, so
they count as abstention for retrieval metrics.
"""

from __future__ import annotations

import json
import re
from functools import cache
from pathlib import Path

from memtech.dmm.data import Item, Question

DATA = Path(__file__).resolve().parents[3] / "data" / "locomo" / "locomo10.json"
CATEGORY = {1: "multi-hop", 2: "temporal", 3: "open-domain", 4: "single-hop", 5: "adversarial"}
_ID = re.compile(r"D(\d+):(\d+)")


def _text(turn: dict) -> str:
    text = f"{turn['speaker']}: {turn['text']}"
    if turn.get("blip_caption"):
        text += f" [shares a photo: {turn['blip_caption']}]"
    return text


@cache
def load(conversations: int | None = None) -> tuple[Question, ...]:
    out = []
    for c, row in enumerate(json.loads(DATA.read_text())[:conversations], start=1):
        conv = row["conversation"]
        sessions = sorted(
            int(k.split("_")[1]) for k in conv if re.fullmatch(r"session_\d+", k) and conv[k]
        )
        dates = {s: conv[f"session_{s}_date_time"] for s in sessions}
        for n, qa in enumerate(row["qa"]):
            gold = {(int(s), int(t)) for s, t in _ID.findall(" ".join(map(str, qa["evidence"])))}
            gold_sessions = {s for s, _ in gold}
            turns, items = [], []
            for s in sessions:
                sname = f"answer_c{c}s{s}" if s in gold_sessions else f"c{c}s{s}"
                texts = []
                for turn in conv[f"session_{s}"]:
                    s_id, t_id = map(int, _ID.fullmatch(turn["dia_id"]).groups())
                    tid = f"{sname}_{t_id}"
                    if s in gold_sessions and (s_id, t_id) not in gold:
                        tid = tid.replace("answer", "noans")
                    turns.append(Item(tid, sname, _text(turn), dates[s]))
                    texts.append(_text(turn))
                items.append(Item(sname, sname, " ".join(texts), dates[s]))
            cat = int(qa["category"])
            out.append(
                Question(
                    qid=f"locomo-{c}-{n}",
                    qtype=CATEGORY[cat],
                    question=qa["question"],
                    answer=str(qa.get("answer", qa.get("adversarial_answer", ""))),
                    date=dates[sessions[-1]],
                    answer_session_ids=tuple(sorted(f"answer_c{c}s{s}" for s in gold_sessions)),
                    turns=tuple(turns),
                    sessions=tuple(items),
                    abstention_override=cat == 5,
                )
            )
    return tuple(out)
