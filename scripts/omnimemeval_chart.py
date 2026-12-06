"""The README chart: every system's OmniMemEval score on three benchmarks, light and dark SVGs.

python scripts/omnimemeval_chart.py data/vendor/OmniMemEval docs/img
"""

import re
import sys
from pathlib import Path

H = Path(sys.argv[1])  # an OmniMemEval checkout holding our three result runs
OUT = Path(sys.argv[2])
DOC = H / "docs/user_memory/benchmark_results"
THEMES = {
    "light": dict(ours="#257de0", other="#c4c9d0", ink="#1f2328", ink2="#59636e"),
    "dark": dict(ours="#338ced", other="#4a525c", ink="#e6edf3", ink2="#9198a1"),
}
PANEL, GAP = 304, 24  # three panels fill the 960-wide canvas
NAME, BAR = 98, 150  # name column; bar length of a score of 100
ROW, THICK = 16, 9
TOP = 112  # centre line of the first row
FONT = "system-ui, -apple-system, Segoe UI, sans-serif"
TITLE = "The same test for every memory system"
LEAD = (
    "OmniMemEval gives each one the same questions, the same answering model and the same judge. "
    "Score out of 100."
)
NOTE = (
    "Other systems: OmniMemEval's own reproduced results, 2026-12-04. "
    "memtech: our run, 2026-12-06, not reviewed by the bench's authors."
)


def table(page: str, score_col: str) -> dict[str, float]:
    s = (DOC / page).read_text().split("## Reproduced Results", 1)[1]
    s = s.split("## Published Reference Results", 1)[0]
    head, out = None, {}
    for line in s.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("| Backend"):
            head = cells
        elif line.startswith("| ") and not line.startswith("| ---") and head:
            row = dict(zip(head, cells, strict=False))
            score = row[score_col].split()[0]
            if score not in ("-", ""):
                out[{"graphiti-zep": "Zep"}.get(row["Backend"], row["Backend"])] = float(score)
    return out


def ours(bench: str, metric: str) -> float:
    r = (H / f"results/{bench}/memtech-flat-v1/exp_report.md").read_text()
    return float(re.search(rf"\| {metric} \| ([0-9.]+)", r)[1]) * 100


def el(tag: str, body: str = "", **attrs) -> str:
    a = " ".join(
        f'{k.replace("_", "-")}="{round(v, 1) if isinstance(v, float) else v}"'
        for k, v in attrs.items()
    )
    return f"<{tag} {a}>{body}</{tag}>" if body else f"<{tag} {a}/>"


def bar(x: float, y: float, w: float, r: float = 3) -> str:
    """Square at the baseline, rounded at the data end."""
    run, side = f"{w - r:.1f}", THICK - 2 * r
    return f"M{x},{y}h{run}a{r},{r} 0 0 1 {r},{r}v{side}a{r},{r} 0 0 1 -{r},{r}h-{run}z"


def panel(t: dict, x0: float, name: str, about: str, others: dict, mine: float) -> list[str]:
    rows = sorted([*others.items(), ("memtech", mine)], key=lambda kv: -kv[1])
    o = [
        el("text", name, x=x0, y=74, font_size=14, font_weight=600, fill=t["ink"]),
        el("text", about, x=x0, y=91, font_size=11.5, fill=t["ink2"]),
    ]
    for j, (system, score) in enumerate(rows):
        y = TOP + j * ROW
        us = system == "memtech"
        text = dict(font_size=11, fill=t["ink"] if us else t["ink2"])
        if us:
            text["font_weight"] = 600
        w = BAR * score / 100
        o.append(el("text", system, x=x0 + NAME - 8, y=y + 4, text_anchor="end", **text))
        o.append(el("path", d=bar(x0 + NAME, y - THICK / 2, w), fill=t["ours" if us else "other"]))
        o.append(el("text", f"{score:.1f}", x=x0 + NAME + w + 6, y=y + 4, **text))
    return o


def svg(t: dict, panels: list) -> str:
    height = TOP + max(len(p[2]) + 1 for p in panels) * ROW + 22
    width = 3 * PANEL + 2 * GAP
    o = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="{FONT}">',
        el("text", TITLE, x=0, y=24, font_size=17, font_weight=600, fill=t["ink"]),
        el("text", LEAD, x=0, y=44, font_size=12.5, fill=t["ink2"]),
    ]
    for i, p in enumerate(panels):
        o += panel(t, i * (PANEL + GAP), *p)
    o.append(el("text", NOTE, x=0, y=height - 8, font_size=11, fill=t["ink2"]))
    return "\n".join(o + ["</svg>"])


JUDGE = "LLM-as-Judge"
PANELS = [
    (
        "LoCoMo",
        "long everyday conversations",
        table("locomo.md", "Overall"),
        ours("locomo", JUDGE),
    ),
    (
        "LongMemEval-S",
        "facts spread over ~50 chat sessions",
        table("longmemeval.md", "Overall"),
        ours("lme", JUDGE),
    ),
    (
        "BEAM-100K",
        "ten memory skills, 100k-token chats",
        table("beam.md", "100K Nugget Score"),
        ours("beam", "Nugget Score"),
    ),
]
OUT.mkdir(parents=True, exist_ok=True)
for theme, colors in THEMES.items():
    (OUT / f"omnimemeval-{theme}.svg").write_text(svg(colors, PANELS))
