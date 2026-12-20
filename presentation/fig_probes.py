"""Slide figure: Qwen3-8B activations vs bge-m3 vs length (experiments 40 and 35).

One Qwen setting fixed in advance (layer 18 of 36, mean over response tokens), not the best of the grid.
Left (40): within one investigation, held-out P-vs-N AUROC, difference-of-means direction.
Right (35): across investigations, held-out balanced accuracy of the cluster probe.
Grey band = from chance up to the shuffled-label 95th percentile (max over the three representations).
"""
import json
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
r40 = json.load(open(ROOT / "experiments" / "40_activation_probes" / "results.json"))["results"]
r35 = json.load(open(ROOT / "experiments" / "35_qwen_hidden_states" / "results.json"))

INK, MUTED, GRID, BAND = "#191919", "#666666", "#e4e3df", "#ecebe7"
SER = [("Qwen3-8B activations (layer 18)", "#257de0", "o"),
       ("bge-m3 on the text", "#f47230", "D"),
       ("length only", "#8c8c8c", "s")]

left = [("Any graded failure\n(all 1,033 prompts)", "pooled (all)"),
        ("False claim (77)", "false_claim"),
        ("Misinterpretation (34)", "misinterpretation"),
        ("Unrequested addition (21)", "unrequested_addition")]
L_rows = []
for lab, key in left:
    d = r40[key]
    vals = [d["Qwen L18 mean"]["diff-means"], d["bge-m3"]["diff-means"], d["length"]["diff-means"]]
    L_rows.append((lab, [v["auc"] for v in vals], 0.5, max(v["null_p95"] for v in vals)))

R_rows = []
for lab, K, chance in [("Which of 6 clusters\n(310 responses)", "50", 1 / 6), ("Which of 3 clusters\n(354 responses)", "25", 1 / 3)]:
    d = r35[K]
    vals = [d["Qwen L18"], d["bge-m3 (answer)"], d["log length"]]
    R_rows.append((lab, [v["bacc"] for v in vals], chance, max(v["bacc_p95"] for v in vals)))

fig = plt.figure(figsize=(14, 6.0))
gs = fig.add_gridspec(1, 2, width_ratios=[1.25, 1], wspace=0.62, left=0.155, right=0.9, top=0.74, bottom=0.19)


def panel(ax, rows, xlim, xlabel, title, sub, w_ratio=1.35):
    y = np.arange(len(rows))[::-1].astype(float)
    for yi, (lab, vals, chance, p95) in zip(y, rows):
        ax.add_patch(plt.Rectangle((chance, yi - 0.32), p95 - chance, 0.64, color=BAND, lw=0, zorder=0))
        ax.plot([chance, chance], [yi - 0.32, yi + 0.32], color="#b5b4af", lw=1, zorder=1)
        ax.plot([min(vals[:2]), max(vals[:2])], [yi, yi], color="#c9c8c3", lw=1.5, zorder=1)
        for z, ((name, col, mk), v) in zip([5, 4, 3], zip(SER, vals)):
            ax.scatter(v, yi, s=80, color=col, marker=mk, edgecolor="white", linewidth=1.4, zorder=z)
        ax.text(1.03, yi, f"{vals[0]:.2f}", transform=ax.get_yaxis_transform(), va="center", ha="left",
                fontsize=10.5, color=INK, fontweight="bold")
        ax.text(1.03 + 0.085 * 1.35 / w_ratio, yi, f" vs {vals[1]:.2f}", transform=ax.get_yaxis_transform(),
                va="center", ha="left", fontsize=10.5, color=MUTED)
    ax.set_yticks(y, [r[0] for r in rows], fontsize=10.5, color=INK)
    ax.set_ylim(-0.6, len(rows) - 0.4)
    ax.set_xlim(*xlim)
    ax.set_xlabel(xlabel, fontsize=10, color=INK)
    ax.grid(axis="x", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for s in ["top", "right", "left"]:
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#b5b4af")
    ax.tick_params(axis="y", length=0)
    ax.tick_params(axis="x", colors=MUTED, labelsize=9.5)
    ax.text(1.03, len(rows) - 0.45, "Qwen   vs  text", transform=ax.get_yaxis_transform(), fontsize=8.5, color=MUTED,
            ha="left", va="bottom")
    ax.text(0, 1.13, title, transform=ax.transAxes, fontsize=12.5, fontweight="bold", color=INK, ha="left")
    ax.text(0, 1.04, sub, transform=ax.transAxes, fontsize=9.8, color=MUTED, ha="left")


panel(fig.add_subplot(gs[0]), L_rows, (0.44, 0.76), "held-out AUROC: behaviour vs no-behaviour completion (0.5 = chance)",
      "Did the behaviour happen?  (same prompt, topic fixed)",
      "Experiment 40: difference-of-means direction, P vs N completions of one prompt", 1.25)
panel(fig.add_subplot(gs[1]), R_rows, (0.1, 0.9), "held-out balanced accuracy",
      "Which behaviour is it?  (across prompts)",
      "Experiment 35: linear probe on 34's stable clusters", 1.0)

fig.text(0.015, 0.955, "The model's own activations read behaviour about as well as a text embedding, no better",
         fontsize=15, fontweight="bold", color=INK)
handles = [plt.Line2D([], [], marker=mk, color=col, ls="", markersize=9, markeredgecolor="white") for _, col, mk in SER]
handles.append(plt.Rectangle((0, 0), 1, 1, color=BAND))
fig.legend(handles, [s[0] for s in SER] + ["chance → shuffled-label 95th pct"], loc="upper left",
           bbox_to_anchor=(0.01, 0.905), ncol=4, frameon=False, fontsize=10, handletextpad=0.4, columnspacing=1.6)
fig.text(0.015, 0.025, "Qwen3-8B reads the completions it wrote; one setting fixed in advance (layer 18 of 36, mean over response "
         "tokens).\nHeld out by prompt / script family; 200 (left) or 20 (right) shuffled-label refits. "
         "Behaviour labels: 34's LLM-description clusters.", fontsize=8.6, color=MUTED)
fig.savefig(HERE / "probes_qwen_vs_text.png", dpi=200)
print("saved")
