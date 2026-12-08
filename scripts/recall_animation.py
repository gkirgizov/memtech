"""The README animation: a question scores every kept message, light and dark SVGs.

python scripts/recall_animation.py docs/img
"""

import sys
from collections.abc import Iterator
from html import escape
from pathlib import Path

OUT = Path(sys.argv[1])
THEMES = {
    "light": dict(ink="#1f2328", ink2="#59636e", bar="#c4c9d0", read="#79828b", ours="#257de0"),
    "dark": dict(ink="#e6edf3", ink2="#9198a1", bar="#4a525c", read="#7c838c", ours="#338ced"),
}
FONT = "ui-monospace, SFMono-Regular, Menlo, Consolas, Liberation Mono, monospace"
KEPT = [
    "the cache hides stale prices",
    "rename the worker to ingest",
    "postgres on 5433, 5432 is taken",
    "tests pass on my machine",
    "no cache before invalidation",
    "ship the hotfix on friday",
    "ok, 5433 in every config",
    "node 22 bump broke the build",
    "add a retry around the upload",
]
ASKS = {  # a question, and the probability each message gets for it; all made up for the picture
    "which port did we pick?": [0.02, 0.01, 0.97, 0.03, 0.02, 0.01, 0.81, 0.04, 0.02],
    "why did we drop the cache?": [0.94, 0.02, 0.03, 0.01, 0.78, 0.03, 0.01, 0.02, 0.05],
    "what broke the build?": [0.03, 0.02, 0.01, 0.11, 0.01, 0.06, 0.02, 0.98, 0.04],
}
FLOOR = 0.3  # as in memtech.memory.recall: a message below it does not come back
STEP, SIZE = 10, 16.5  # a character's cell; the type size at which most monospace fonts fill it
LINE, THICK, PAD = 26, 5, 16  # a row, a bar, the margin
SCORE = max(map(len, KEPT)) + 3  # column of the probabilities
ASK = len(KEPT) + 0.7  # row of the question
W, H = 2 * PAD + (SCORE + 4) * STEP, round(2 * PAD + (ASK + 1) * LINE)
ROUND = 5.2  # seconds one question takes
LOOP = ROUND * len(ASKS)
TYPING, FADING = (0.2, 0.95), (4.5, 4.9)  # seconds of a round: the question is typed; it all fades
OPENS = 3.8  # the loop starts at this second, on a question answered: a thumbnail shows that frame
HIDE = dict(opacity=0)


def read_at(i: int) -> float:
    """Seconds into a round at which message `i` is read."""
    return 1.2 + 0.12 * i


def el(tag: str, body: str = "", **attrs) -> str:
    a = " ".join(f'{k.rstrip("_").replace("_", "-")}="{v}"' for k, v in attrs.items())
    return f"<{tag} {a}>{body}</{tag}>" if body else f"<{tag} {a}/>"


def cells(line: str) -> Iterator[tuple[str, int]]:
    """Each word of a line with the column it starts at."""
    col = 0
    for word in line.split():
        yield word, col
        col += len(word) + 1


def text(body: str, chars: int, col: int, row: float, **kw) -> str:
    """Text over `chars` cells from `col`, spread to fill them: any font keeps to the grid."""
    y = PAD + (row + 0.5) * LINE + 0.32 * SIZE
    fit = dict(textLength=chars * STEP) if chars > 1 else {}  # one character has no gaps to spread
    return el("text", body, x=PAD + col * STEP, y=f"{y:.1f}", **fit, **kw)


def frames(name: str, prop: str, *stops: tuple[float, object], of: float = LOOP) -> str:
    """Keyframes moving `prop` through (second, value) stops; the last value holds to the end."""
    held = [*stops, (of, stops[-1][1])]
    return f"@keyframes {name}{{{''.join(f'{100 * s / of:.2f}%{{{prop}:{v}}}' for s, v in held)}}}"


def starts(*seconds: float, of: float = LOOP) -> dict:
    """The delays that begin each of an element's animations at these seconds of the loop."""
    delays = ",".join(f"{(s - OPENS - of) % -of:.2f}s" for s in seconds)
    return dict(style=f"animation-delay:{delays}")


def style(t: dict) -> str:
    loop = f"{LOOP:g}s linear infinite"
    fade, gone = FADING
    css = [
        f".t{{animation:typed {loop}}}.q{{animation:asked {loop}}}",
        f".r{{animation:read {ROUND:g}s linear infinite}}",
        frames("typed", "fill-opacity", (0, 1), (gone, 1), (gone + 0.01, 0)),
        frames("asked", "opacity", (0, 1), (fade, 1), (gone, 0)),
        frames("read", "fill", (0, t["bar"]), (0.1, t["read"]), (0.4, t["bar"]), of=ROUND),
        frames("fresh", "fill", (0, t["ours"]), (0.7, t["ours"]), (1.5, t["ink"])),
    ]
    for i in range(len(KEPT)):
        on, off = read_at(i) + 0.2, read_at(i) + 0.1
        css += [
            f".s{i}{{animation:s{i} {loop}}}.f{i}{{animation:s{i} {loop},fresh {loop}}}",
            f".b{i}{{animation:b{i} {loop}}}",
            frames(f"s{i}", "opacity", (0, 0), (on, 0), (on + 0.25, 1), (fade, 1), (gone, 0)),
            frames(f"b{i}", "opacity", (0, 1), (off, 1), (off + 0.12, 0), (gone, 0), (ROUND, 1)),
        ]
    css.append("@media (prefers-reduced-motion:reduce){*{animation:none!important}}")
    return f"<style>{''.join(css)}</style>"


def message(t: dict, i: int, line: str) -> list[str]:
    y = PAD + (i + 0.5) * LINE - THICK / 2
    rects = [
        el("rect", x=PAD + col * STEP + 1, y=y, width=len(word) * STEP - 2, height=THICK)
        for word, col in cells(line)
    ]
    bars = el("g", "".join(rects), fill=t["bar"], class_="r", **starts(read_at(i), of=ROUND))
    words = "".join(text(escape(word), len(word), col, i) for word, col in cells(line))
    o = []
    for r, p in enumerate(ASKS.values()):
        begin = r * ROUND
        # with no animation running, the picture is the first question, answered
        shown, closed = (HIDE, {}) if r else ({}, HIDE)
        ink = dict(fill=t["ink2"], fill_opacity=0.6)
        if p[i] >= FLOOR:  # a found message swaps its bars for its words while its question is up
            bars = el("g", bars, class_=f"b{i}", **closed, **starts(begin))
            delays = starts(begin, begin + read_at(i))
            o.append(el("g", words, fill=t["ink"], class_=f"f{i}", **shown, **delays))
            ink = dict(fill=t["ours"])
        o.append(text(f"{p[i]:.2f}", 4, SCORE, i, class_=f"s{i}", **ink, **shown, **starts(begin)))
    return [bars, *o]


def question(t: dict, r: int, ask: str) -> str:
    begin, (first, last) = r * ROUND, TYPING
    words = ""
    for word, col in cells(ask):
        typed = ""
        for k, c in enumerate(word, col):
            at = begin + first + (last - first) * k / len(ask)
            typed += el("tspan", escape(c), class_="t", **starts(at))
        words += text(typed, len(word), 2 + col, ASK)
    return el("g", words, fill=t["ink"], class_="q", **(HIDE if r else {}), **starts(begin))


def svg(t: dict) -> str:
    o = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
        f'font-family="{FONT}" font-size="{SIZE}">',
        style(t),
    ]
    for i, line in enumerate(KEPT):
        o += message(t, i, line)
    o.append(text("&gt;", 1, 0, ASK, fill=t["ink2"]))
    o += [question(t, r, ask) for r, ask in enumerate(ASKS)]
    return "\n".join(o + ["</svg>"])


OUT.mkdir(parents=True, exist_ok=True)
for theme, colors in THEMES.items():
    (OUT / f"recall-{theme}.svg").write_text(svg(colors))
