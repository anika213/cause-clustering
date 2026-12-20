"""Slide figure v2: before vs after contrastive fine-tuning, as a dot strip on one shared axis.

Reads block_contrast_finetune.csv (written by fig_block_contrast_finetune.py; experiment 27's metric on 26's 100
held-out investigations). Four rows: grouping by prompt version / by behaviour, before / after fine-tuning.
One faint dot per investigation, a large marker at the median, an arrow from the before median to the after median.
The x-axis is cut at XMAX; dots beyond it are drawn at the edge and counted.
Writes block_contrast_finetune_v2.png.
"""
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).resolve().parent
rows = list(csv.DictReader(open(HERE / "block_contrast_finetune.csv")))
INK, MUTED, GRID = "#191919", "#666666", "#e4e3df"
BEFORE, AFTER = "#9c9c9c", "#257de0"
XMIN, XMAX = -0.08, 0.40


def vals(model, col):
    return np.array([float(r[col]) for r in rows if r["model"] == model and r["beh"] != "nan" and r["ver"] != "nan"])


groups = [("ver", "Grouping by prompt version"), ("beh", "Grouping by behaviour")]
rng = np.random.default_rng(0)
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 13})
fig, ax = plt.subplots(figsize=(12, 5.6))

yticks, ylabels = [], []
for gi, (col, gname) in enumerate(groups):
    base = gi * 3.0
    ax.text(XMIN, base - 0.75, gname, fontsize=14.5, fontweight="bold", color=INK, va="center")
    med = {}
    for j, (model, colr, lab) in enumerate([("before", BEFORE, "before"), ("after", AFTER, "after fine-tuning")]):
        y = base + j * 1.0
        x = vals(model, col)
        over = x > XMAX
        xs = np.clip(x, None, XMAX)
        ax.scatter(xs, y + rng.uniform(-0.22, 0.22, len(xs)), s=22, color=colr, alpha=0.45, lw=0, zorder=2)
        if over.any():
            ax.text(XMAX + 0.004, y, f"+{over.sum()} →", color=MUTED, fontsize=10.5, va="center")
        m = np.median(x)
        med[model] = (m, y)
        ax.scatter([m], [y], s=210, color=colr, edgecolor="white", lw=2.2, zorder=4)
        ax.text(m, y - 0.36, f"{m:+.3f}", color=INK, fontsize=12, ha="center", va="bottom", fontweight="bold",
                zorder=5)
        yticks.append(y); ylabels.append(lab)
    (m0, y0), (m1, y1) = med["before"], med["after"]
    if abs(m1 - m0) > 0.01:
        ax.annotate("", xy=(m1, y1 - 0.12), xytext=(m0, y0 + 0.12),
                    arrowprops=dict(arrowstyle="-|>", color=INK, lw=1.6, mutation_scale=16), zorder=3)

ax.axvline(0, color=MUTED, lw=1, ls=":", zorder=1)
ax.text(0.003, 4.75, "0 = no grouping", color=MUTED, fontsize=10.5, va="center")
ax.set_yticks(yticks, ylabels, color=INK)
ax.tick_params(axis="y", length=0)
ax.set_ylim(4.9, -1.3)
ax.set_xlim(XMIN, XMAX + 0.04)
ax.set_xlabel("how much more similar completions are within a group than across groups (cosine)", color=INK)
ax.tick_params(axis="x", colors=MUTED)
for s in ["top", "right", "left"]:
    ax.spines[s].set_visible(False)
ax.spines["bottom"].set_color(MUTED)
ax.grid(axis="x", color=GRID, lw=0.8, zorder=0)
ax.set_axisbelow(True)
fig.suptitle("Fine-tuning halves the grouping by prompt version,\nbut the grouping by behaviour stays at zero",
             x=0.01, ha="left", fontsize=16, color=INK)
fig.text(0.01, 0.01, "100 held-out CHIVE investigations (Qwen3-8B, WildChat); one dot each, large dot = median. "
         "MiniLM before vs after experiment 26's contrastive fine-tuning.", color=MUTED, fontsize=9.5)
fig.subplots_adjust(left=0.17, right=0.97, top=0.83, bottom=0.17)
fig.savefig(HERE / "block_contrast_finetune_v2.png", dpi=200)
print("saved")
