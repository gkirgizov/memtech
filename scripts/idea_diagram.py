"""The README diagram: when a memory decides what matters, light and dark SVGs.

python scripts/idea_diagram.py docs/img
"""

import sys
from pathlib import Path

OUT = Path(sys.argv[1])
THEMES = {
    "light": dict(
        ink="#1f2328", ink2="#59636e", lane="#f6f8fa", edge="#d1d9e0", chip="#c4c9d0",
        need="#f47230", ours="#257de0", grey="#59636e", miss="#dc3c3d", hit="#0a8f1f", on="#ffffff",
    ),
    "dark": dict(
        ink="#e6edf3", ink2="#9198a1", lane="#151b23", edge="#30363d", chip="#4a525c",
        need="#e76624", ours="#338ced", grey="#6e7681", miss="#eb6263", hit="#3fb950", on="#ffffff",
    ),
}  # fmt: skip
W, H = 960, 350
FONT = "system-ui, -apple-system, Segoe UI, sans-serif"
STORE, ASK, OUTCOME = 190, 640, 694  # x of the first message, the question, the outcome
CHIP, GAP, N = 24, 7, 12
NEEDED = 7  # the message the question turns out to need
KEPT = {1, 4, 5, 9}  # what the early guess keeps
LANE_H = 126


def el(tag: str, body: str = "", **attrs) -> str:
    a = " ".join(f'{k.replace("_", "-")}="{v}"' for k, v in attrs.items())
    return f"<{tag} {a}>{body}</{tag}>" if body else f"<{tag} {a}/>"


def text(t: dict, body: str, x: float, y: float, size: float = 12, bold: bool = False, **kw) -> str:
    kw.setdefault("fill", t["ink"] if bold else t["ink2"])
    if bold:
        kw["font_weight"] = 600
    return el("text", body, x=x, y=y, font_size=size, **kw)


def pill(t: dict, x: float, y: float, fill: str) -> list[str]:
    """`decides here`, pointing up at (x, y)."""
    w, h = 98, 20
    return [
        el("path", d=f"M{x - 6},{y + 7}L{x},{y}L{x + 6},{y + 7}z", fill=fill),
        el("rect", x=x - w / 2, y=y + 6, width=w, height=h, rx=10, fill=fill),
        text(t, "decides here", x, y + 20, 11, True, fill=t["on"], text_anchor="middle"),
    ]


def mark(t: dict, x: float, y: float, found: bool) -> list[str]:
    color = t["hit"] if found else t["miss"]
    stroke = dict(stroke=t["on"], stroke_width=2.2, stroke_linecap="round", fill="none")
    sign = f"M{x - 5},{y}l3.5,3.8l6.5,-7.4" if found else f"M{x - 4},{y - 4}l8,8m0,-8l-8,8"
    return [el("circle", cx=x, cy=y, r=11, fill=color), el("path", d=sign, **stroke)]


def lane(t: dict, top: float, ours: bool) -> list[str]:
    cy = top + 42
    accent = t["ours"] if ours else t["grey"]
    o = [
        text(t, "memtech" if ours else "Most memory", 20, cy - 2, 15, True),
        text(t, "decides when you ask" if ours else "decides while storing", 20, cy + 16),
    ]
    span = N * CHIP + (N - 1) * GAP
    if ours:  # every message gets checked
        band = dict(x=STORE - 8, y=cy - 17, width=span + 16, height=34, rx=9)
        o.append(el("rect", fill=t["ours"], fill_opacity=0.14, **band))
    for i in range(N):
        box = dict(x=STORE + i * (CHIP + GAP), y=cy - 9, width=CHIP, height=18, rx=4)
        color = t["need"] if i == NEEDED else t["chip"]
        if ours or i in KEPT:
            o.append(el("rect", fill=color, **box))
        else:  # left out at storage: only its outline remains
            faint = dict(fill=color, fill_opacity=0.16) if i == NEEDED else dict(fill="none")
            o.append(el("rect", stroke=color, stroke_dasharray="3 3", **faint, **box))
    if ours:
        x = STORE + NEEDED * (CHIP + GAP)
        ring = dict(x=x - 4, y=cy - 13, width=CHIP + 8, height=26, rx=7)
        o.append(el("rect", fill="none", stroke=t["ours"], stroke_width=2.5, **ring))
    reach = STORE + span + (14 if ours else 8)
    o.append(el("path", d=f"M{ASK - 15},{cy}H{reach}", stroke=accent, stroke_width=1.5))
    o.append(el("path", d=f"M{reach - 1},{cy}l8,-4.5v9z", fill=accent))
    o.append(el("circle", cx=ASK, cy=cy, r=13, fill=accent))
    o.append(text(t, "?", ASK, cy + 5.5, 16, True, fill=t["on"], text_anchor="middle"))
    o += pill(t, ASK if ours else STORE + span / 2, cy + 22, accent)
    o += mark(t, OUTCOME + 11, cy, ours)
    if ours:
        o.append(text(t, "Found, in the exact words.", OUTCOME + 32, cy + 5, 14, True))
        o.append(text(t, "Nothing was left out.", OUTCOME + 32, cy + 24))
        note = "Keeps every message as written. When a question comes, checks each one against it."
    else:
        o.append(text(t, "Not there.", OUTCOME + 32, cy + 5, 14, True))
        o.append(text(t, "Left out before anyone asked.", OUTCOME + 32, cy + 24))
        note = "Keeps what looks important, before any question exists. The rest is left out."
    o.append(text(t, note, STORE, top + LANE_H - 14))
    return o


def svg(t: dict) -> str:
    key = STORE + 420
    o = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
        f'viewBox="0 0 {W} {H}" font-family="{FONT}">',
        text(t, "When does a memory decide what matters?", 0, 24, 17, True),
        el("rect", x=key, y=13, width=CHIP, height=14, rx=4, fill=t["need"]),
        text(t, "the detail you will need later", key + CHIP + 8, 24.5),
        text(t, "messages arrive", STORE, 54, 11.5),
        text(t, "a question arrives", ASK, 54, 11.5, text_anchor="middle"),
        el("path", d=f"M{STORE},64H{W - 24}", stroke=t["edge"], stroke_width=1.5),
        el("path", d=f"M{W - 24},64l-8,-4.5v9z", fill=t["edge"]),
    ]
    tops = (78, 78 + LANE_H + 14)
    for top, edge in zip(tops, (t["edge"], t["ours"]), strict=True):
        card = dict(x=0.75, y=top, width=W - 1.5, height=LANE_H, rx=10)
        o.append(el("rect", fill=t["lane"], stroke=edge, stroke_width=1.5, **card))
    line = dict(stroke=t["ink2"], stroke_opacity=0.55, stroke_dasharray="3 4")
    o.append(el("path", d=f"M{ASK},64V{tops[1] + 42}", **line))
    o += lane(t, tops[0], ours=False)
    o += lane(t, tops[1], ours=True)
    return "\n".join(o + ["</svg>"])


OUT.mkdir(parents=True, exist_ok=True)
for theme, colors in THEMES.items():
    (OUT / f"idea-{theme}.svg").write_text(svg(colors))
