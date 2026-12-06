"""A turn cut into pieces of bounded size, each framed for the filter on its own.

A coding session's turns run from a word to thousands of characters of logs and code. Pieces make a
16k context hold about 30 targeted excerpts instead of three or four whole exchanges.
"""

from __future__ import annotations

from dataclasses import dataclass

from memtech.dmm.claude_sessions import Turn

SEG = 600  # characters of a piece: a 16k context then holds about 30 of them
HEAD = 200  # characters of the user's message shown with a piece of the reply
SEG_RELEVANCE = "Does this excerpt contain information needed to answer the user's question?"


@dataclass
class Piece:
    turn: Turn
    role: str  # user | assistant
    k: int
    n: int
    text: str


def pieces(text: str, size: int = SEG) -> list[str]:
    """Lines packed into pieces of at most `size` chars, closed early at a paragraph break."""
    lines = [ln[i : i + size] for ln in text.split("\n") for i in range(0, max(len(ln), 1), size)]
    out, cur, used = [], [], 0
    for line in lines:
        if cur and (used + len(line) + 1 > size or (not line.strip() and used >= size // 2)):
            out.append("\n".join(cur).strip())
            cur, used = [], 0
        cur.append(line)
        used += len(line) + 1
    out.append("\n".join(cur).strip())
    return [p for p in out if p]


def segment(turns: list[Turn]) -> list[Piece]:
    out = []
    for t in turns:
        for role, text in (("user", t.text), ("assistant", t.reply)):
            ps = pieces(text)
            out += [Piece(t, role, k, len(ps), p) for k, p in enumerate(ps)]
    return out


def _head(t: Turn) -> str:
    one = " ".join(t.text.split())
    return one if len(one) <= HEAD else one[:HEAD] + " […]"


def piece_item(p: Piece) -> str:
    part = f"Part {p.k + 1} of {p.n} of " if p.n > 1 else ""
    when = f"in an earlier conversation ({p.turn.date})"
    if p.role == "user":
        what = f"{part}a message the user wrote" if part else "A message the user wrote"
        return f'{what} {when}:\n"""{p.text}"""\n\n{SEG_RELEVANCE}'
    what = f"{part}the assistant's reply" if part else "The assistant's reply"
    return (
        f'{what} {when}. The user had written:\n"""{_head(p.turn)}"""\n'
        f'The reply{", in part" if part else ""}:\n"""{p.text}"""\n\n{SEG_RELEVANCE}'
    )
