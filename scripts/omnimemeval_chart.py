"""The README chart: OmniMemEval score against context tokens, light and dark SVGs.

python scripts/omnimemeval_chart.py data/vendor/OmniMemEval docs/img
"""

import math
import re
import sys
from pathlib import Path

H = Path(sys.argv[1])  # an OmniMemEval checkout holding our three result runs
OUT = Path(sys.argv[2])
DOC = H / "docs/user_memory/benchmark_results"
THEMES = {
    "light": dict(
        ours="#257de0", other="#808080", ring="#ffffff",
        ink="#191919", ink2="#666666", grid="#e7e7e7", axis="#c2c2c2",
    ),
    "dark": dict(
        ours="#338ced", other="#6e7681", ring="#0d1117",
        ink="#e6edf3", ink2="#9198a1", grid="#262c33", axis="#3d444d",
    ),
}  # fmt: skip
W, HGT = 960, 384
PW, PH = 262, 200  # plot area of one panel
X0S = (62, 380, 698)  # left edge of each plot area
Y0 = 116  # top of the plot areas
XMIN, XMAX = 500, 200_000
LEGEND = (
    "other systems, as OmniMemEval reproduced them with the same answerer and judge. "
    "Higher and further left is better."
)
NOTE = (
    "Score: LLM judge on LongMemEval-S and LoCoMo, nugget score on BEAM. Rival points: "
    "OmniMemEval reproduced results as of 2026-12-04, several contributor-run."
)


def table(page: str, score_col: str, tok_col: str) -> dict[str, tuple[float, float]]:
    s = (DOC / page).read_text().split("## Reproduced Results", 1)[1]
    s = s.split("## Published Reference Results", 1)[0]
    head, out = None, {}
    for line in s.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("| Backend"):
            head = cells
        elif line.startswith("| ") and not line.startswith("| ---") and head:
            row = dict(zip(head, cells, strict=False))
            score, tok = row[score_col].split()[0], row[tok_col].replace(",", "")
            if score not in ("-", "") and tok not in ("-", ""):
                name = {"graphiti-zep": "Zep"}.get(row["Backend"], row["Backend"])
                out[name] = (float(score), float(tok))
    return out


def ours(bench: str, metric: str) -> tuple[float, float]:
    r = (H / f"results/{bench}/memtech-flat-v1/exp_report.md").read_text()
    score = float(re.search(rf"\| {metric} \| ([0-9.]+)", r)[1]) * 100
    return score, float(re.search(r"\| Context Tokens \(avg\) \| ([0-9.]+)", r)[1])


def el(tag: str, body: str = "", **attrs) -> str:
    a = " ".join(
        f'{k.replace("_", "-")}="{round(v, 1) if isinstance(v, float) else v}"'
        for k, v in attrs.items()
    )
    return f"<{tag} {a}>{body}</{tag}>" if body else f"<{tag} {a}/>"


def xpos(x0: float, tok: float) -> float:
    span = math.log10(XMAX) - math.log10(XMIN)
    return x0 + PW * (math.log10(tok) - math.log10(XMIN)) / span


def panel(t: dict, x0: float, name: str, others: dict, mine: tuple[float, float]) -> list[str]:
    scores = [s for s, _ in others.values()] + [mine[0]]
    lo = 10 * math.floor((min(scores) - 3) / 10)
    hi = min(100, 10 * math.ceil((max(scores) + 3) / 10))

    def ypos(s: float) -> float:
        return Y0 + PH * (hi - s) / (hi - lo)

    rank = 1 + sum(s > mine[0] for s, _ in others.values())
    sub = f"memtech {mine[0]:.1f}, {rank} of {len(others) + 1}, {mine[1] / 1000:.1f}k tokens"
    o = [
        el("text", name, x=x0, y=Y0 - 26, font_size=13.5, font_weight=600, fill=t["ink"]),
        el("text", sub, x=x0, y=Y0 - 10, font_size=12, fill=t["ink2"]),
    ]
    for g in range(lo, hi + 1, 10 if hi - lo <= 50 else 20):
        y = ypos(g)
        o.append(el("line", x1=x0, x2=x0 + PW, y1=y, y2=y, stroke=t["grid"], stroke_width=1))
        o.append(
            el("text", str(g), x=x0 - 8, y=y + 4, font_size=11, text_anchor="end", fill=t["ink2"])
        )
    base = Y0 + PH
    o.append(el("line", x1=x0, x2=x0 + PW, y1=base, y2=base, stroke=t["axis"], stroke_width=1))
    for tick, label in ((1_000, "1k"), (10_000, "10k"), (100_000, "100k")):
        x = xpos(x0, tick)
        o.append(el("line", x1=x, x2=x, y1=base, y2=base + 4, stroke=t["axis"], stroke_width=1))
        o.append(
            el("text", label, x=x, y=base + 17, font_size=11, text_anchor="middle", fill=t["ink2"])
        )
    for s, tok in others.values():
        cx, cy = xpos(x0, tok), ypos(s)
        o.append(el("circle", cx=cx, cy=cy, r=4, fill=t["other"], stroke=t["ring"], stroke_width=2))
    best = max(others, key=lambda k: others[k][0])
    bs, bt = others[best]
    label = f"{best} {bs:.1f}"
    o.append(el("text", label, x=xpos(x0, bt) + 9, y=ypos(bs) - 8, font_size=11, fill=t["ink2"]))
    cx, cy = xpos(x0, mine[1]), ypos(mine[0])
    o.append(el("circle", cx=cx, cy=cy, r=6, fill=t["ours"], stroke=t["ring"], stroke_width=2))
    return o


def svg(t: dict, panels: list) -> str:
    left = X0S[0] - 40
    title = "Accuracy against memory context, every system in one harness"
    o = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{HGT}" '
        f'viewBox="0 0 {W} {HGT}" font-family="system-ui, -apple-system, Segoe UI, sans-serif">',
        el("text", title, x=left, y=26, font_size=16, font_weight=600, fill=t["ink"]),
        el("circle", cx=left + 6, cy=48, r=5.5, fill=t["ours"]),
        el("text", "memtech", x=left + 16, y=52, font_size=12.5, fill=t["ink2"]),
        el("circle", cx=left + 94, cy=48, r=4, fill=t["other"]),
        el("text", LEGEND, x=left + 104, y=52, font_size=12.5, fill=t["ink2"]),
    ]
    for x0, (name, others, mine) in zip(X0S, panels, strict=True):
        o += panel(t, x0, name, others, mine)
    axis = "tokens of memory context per question (log scale)"
    mid = X0S[1] + PW / 2
    o.append(
        el("text", axis, x=mid, y=Y0 + PH + 40, font_size=12, text_anchor="middle", fill=t["ink2"])
    )
    o.append(el("text", NOTE, x=left, y=HGT - 12, font_size=11, fill=t["ink2"]))
    return "\n".join(o + ["</svg>"])


COLS = ("Overall", "Context Tokens")
BEAM = table("beam.md", "100K Nugget Score", "100K Context Tokens")
PANELS = [
    ("LongMemEval-S", table("longmemeval.md", *COLS), ours("lme", "LLM-as-Judge")),
    ("BEAM-100K", BEAM, ours("beam", "Nugget Score")),
    ("LoCoMo", table("locomo.md", *COLS), ours("locomo", "LLM-as-Judge")),
]  # fmt: skip
OUT.mkdir(parents=True, exist_ok=True)
for theme, colors in THEMES.items():
    (OUT / f"omnimemeval-{theme}.svg").write_text(svg(colors, PANELS))
