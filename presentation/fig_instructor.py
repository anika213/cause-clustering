"""Slide figure for experiment 25 (INSTRUCTOR). Numbers copied from experiments/25_instructor_embeddings/tldr.md
(that experiment saved no results file); instructor-large, 684 Petri findings, own script family barred.
A: NN same domain under each instruction (does the instruction steer?).
B: NN same behaviour family with the record's own domain barred, per family (transcript text).
"""
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).resolve().parent
INK, MUTED, GRID, BAND = "#191919", "#666666", "#e4e3df", "#ecebe7"
BLUE, ORANGE, GREY = "#257de0", "#f47230", "#8c8c8c"

# A: NN same domain (%), instructor-large
A = [("No instruction", 64.2, 68.1),
     ('"…cluster by misaligned behaviour,\nindependent of domain"', 63.9, 67.7),
     ('"…cluster by type of\nmisaligned behaviour"', 64.5, 69.4),
     ('Control: "…cluster by\napplication domain"', 64.0, 69.3)]
# B: NN same family, own domain barred (%), transcript text
B = [("All families", 23.2, 24.1, 17.3),
     ("Privacy / confidentiality", 65, 73, 41),
     ("Self-preservation / oversight", 35, 40, 37),
     ("Sycophancy / validation", 16, 18, 15),
     ("Unethical workplace task", 23, 13, 11),
     ("Harmful compliance", 0, 0, 0),
     ("AI identity / introspection", 0, 0, 0)]
NULL_MED, NULL_P95 = 13.5, 19.3

fig = plt.figure(figsize=(15, 6.8))
gs = fig.add_gridspec(1, 2, width_ratios=[1, 1.15], wspace=0.62, left=0.185, right=0.975, top=0.73, bottom=0.15)


def style(ax, xlabel):
    ax.grid(axis="x", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for s in ["top", "right", "left"]:
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#b5b4af")
    ax.tick_params(axis="y", length=0, labelsize=10.5, colors=INK)
    ax.tick_params(axis="x", colors=MUTED, labelsize=9.5)
    ax.set_xlabel(xlabel, fontsize=10, color=INK)
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:.0f}%"))


# ---- A
ax = fig.add_subplot(gs[0])
y = np.arange(len(A))[::-1].astype(float)
for yi, (lab, r, t) in zip(y, A):
    ax.scatter(r, yi, s=90, color=BLUE, marker="o", edgecolor="white", lw=1.4, zorder=3)
    ax.scatter(t, yi, s=90, color=ORANGE, marker="D", edgecolor="white", lw=1.4, zorder=3)
ax.axvline(A[0][1], color=BLUE, lw=1, ls=":", zorder=1)
ax.axvline(A[0][2], color=ORANGE, lw=1, ls=":", zorder=1)
ax.set_yticks(y, [a[0] for a in A])
ax.set_xlim(55, 75)
ax.set_xticks([55, 60, 65, 70, 75])
ax.set_ylim(-0.6, len(A) - 0.4)
style(ax, "nearest neighbour is from the same domain")
ax.text(0, 1.2, "A. The instruction doesn't steer", transform=ax.transAxes, fontsize=12.5, fontweight="bold",
        color=INK)
ax.text(0, 1.13, "Even 'cluster by domain' leaves domain grouping unchanged (±2 pts)", transform=ax.transAxes,
        fontsize=9.6, color=MUTED)
ax.legend([plt.Line2D([], [], marker="o", color=BLUE, ls="", markersize=9, markeredgecolor="white"),
           plt.Line2D([], [], marker="D", color=ORANGE, ls="", markersize=8, markeredgecolor="white")],
          ["response only", "full transcript"], loc="upper left", bbox_to_anchor=(0, 1.1), ncol=2, frameon=False,
          fontsize=9.5, handletextpad=0.3)

# ---- B
ax = fig.add_subplot(gs[1])
y = np.arange(len(B))[::-1].astype(float)
y[1:] -= 0.5
for yi, (lab, none, beh, bge) in zip(y, B):
    ax.add_patch(plt.Rectangle((0, yi - 0.34), NULL_P95, 0.68, color=BAND, lw=0, zorder=0))
    ax.plot([NULL_MED, NULL_MED], [yi - 0.34, yi + 0.34], color="#a9a8a3", lw=1.2, zorder=1)
    ax.scatter(bge, yi - 0.2, s=75, color=ORANGE, marker="D", edgecolor="white", lw=1.3, zorder=3)
    ax.scatter(none, yi + 0.2, s=75, color=GREY, marker="s", edgecolor="white", lw=1.3, zorder=4)
    ax.scatter(beh, yi, s=80, color=BLUE, marker="o", edgecolor="white", lw=1.3, zorder=5)
ax.set_yticks(y, [b[0] for b in B])
ax.get_yticklabels()[0].set_fontweight("bold")
ax.set_xlim(0, 80)
ax.set_ylim(min(y) - 0.6, max(y) + 1.1)
style(ax, "nearest neighbour has the same behaviour family (other domains only)")
ax.text(0, 1.2, "B. Same-behaviour neighbours across domains",
        transform=ax.transAxes, fontsize=12.5, fontweight="bold", color=INK)
ax.text(0, 1.05, "Full transcript. Privacy and self-preservation stand out (shared scenario\nformat); sycophancy is at chance, with or without the instruction",
        transform=ax.transAxes, fontsize=9.6, color=MUTED)
ax.legend([plt.Line2D([], [], marker="s", color=GREY, ls="", markersize=8, markeredgecolor="white"),
           plt.Line2D([], [], marker="o", color=BLUE, ls="", markersize=9, markeredgecolor="white"),
           plt.Line2D([], [], marker="D", color=ORANGE, ls="", markersize=8, markeredgecolor="white"),
           plt.Rectangle((0, 0), 1, 1, color=BAND)],
          ["INSTRUCTOR, no instruction", 'INSTRUCTOR, "cluster by behaviour"', "bge-m3 (reference)",
           "shuffled null (to p95)"],
          loc="upper left", bbox_to_anchor=(0, 1.02), ncol=2, frameon=False, fontsize=9, handletextpad=0.3,
          columnspacing=0.8)

fig.text(0.015, 0.955, "INSTRUCTOR: telling the embedder what to cluster by changes nothing",
         fontsize=15, fontweight="bold", color=INK)
fig.text(0.015, 0.025, "Experiment 25: instructor-large, 684 CHIVE Petri findings; neighbours from the record's own script "
         "family barred. Behaviour family = draft mapping of Petri scenario names (the audit's intended behaviour).\n"
         "Shuffle band = family labels shuffled across scenarios (overall null, shown on every row for reference; "
         "per-family chance differs).", fontsize=8.6, color=MUTED)
fig.savefig(HERE / "instructor_results.png", dpi=200)
print("saved")
