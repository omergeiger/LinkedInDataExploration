"""Chart style and markdown helpers shared by the analysis scripts.

Each helper saves into the output folder it is given and returns the markdown
that embeds or renders the result.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

BLUE, ORANGE = "#257de0", "#f47230"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({
    "figure.facecolor": "white", "axes.facecolor": "white", "axes.edgecolor": GRID,
    "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2, "text.color": INK,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
    "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True, "font.size": 9,
    "axes.titlesize": 10, "axes.titleweight": "bold", "axes.titlelocation": "left",
})


def save(fig, name: str, out: Path) -> str:
    out.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(out / name, dpi=150)
    plt.close(fig)
    return f"![{name}]({name})"


def barh(series: pd.Series, title: str, name: str, out: Path, color=BLUE) -> str:
    s = series[::-1]
    fig, ax = plt.subplots(figsize=(7, 0.28 * len(s) + 0.9))
    ax.barh(s.index.astype(str), s.values, color=color, height=0.6)
    ax.grid(axis="y", visible=False)
    for y, v in enumerate(s.values):
        ax.text(v, y, f" {v}", va="center", color=INK2, fontsize=8)
    ax.set_title(title)
    return save(fig, name, out)


def bars(series: pd.Series, title: str, name: str, out: Path, color=BLUE) -> str:
    fig, ax = plt.subplots(figsize=(8, 3))
    ax.bar(series.index.astype(str), series.values, color=color, width=0.7)
    ax.grid(axis="x", visible=False)
    ax.set_title(title)
    plt.setp(ax.get_xticklabels(), rotation=0 if len(series) < 16 else 45, ha="right" if len(series) >= 16 else "center")
    return save(fig, name, out)


def table(series: pd.Series, k: str, v: str = "Count") -> list[str]:
    out = [f"| {k} | {v} |", "|---|---|"]
    out += [f"| {i} | {x} |" for i, x in series.items()]
    return out + [""]


def frame(df: pd.DataFrame) -> list[str]:
    """A DataFrame as a markdown table (index dropped)."""
    cols = [str(c) for c in df.columns]
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for row in df.itertuples(index=False):
        out.append("| " + " | ".join("" if pd.isna(v) else str(v).replace("|", "/") for v in row) + " |")
    return out + [""]
