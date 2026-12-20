"""Figure for experiment 36 from results.json: NN same behaviour type, held-out vs train, per model.
Leaves out the step-2 triplet models: they collapsed and the kept weights are the frozen ones (identical rows).
Writes nn_same_type.png.
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
R = json.load(open(HERE / "results.json"))
E = R["step2_eval"]
rows = [("MiniLM, frozen", E["MiniLM frozen"], "#9c9c9c"),
        ("MiniLM, 26 fine-tune (within-investigation)", E["26 fine-tune (within-investigation)"], "#9c9c9c"),
        ("MiniLM, SupCon cross-investigation", R["step2b"]["real"], "#257de0"),
        ("MiniLM, SupCon, shuffled types (null)", R["step2b"]["shuffled"], "#9c9c9c"),
        ("bge-m3, frozen", E["bge-m3 frozen (reference)"], "#191919")]
panels = [("test_inv", "Held-out investigations"), ("test_completion", "Held-out completions\n(neighbours from other investigations)"),
          ("train_inv", "Training investigations\n(memorisation check)")]
INK, MUTED, GRID, BAND = "#191919", "#666666", "#e4e3df", "#ecebe7"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11})
fig, axes = plt.subplots(1, 3, figsize=(15, 4.4), sharey=True)
for ax, (key, title) in zip(axes, panels):
    for i, (name, res, col) in enumerate(rows):
        x = res[key]
        ax.plot([x["null_mean"], x["null_p95"]], [i, i], color=BAND, lw=9, solid_capstyle="round", zorder=1)
        ax.scatter([x["nn"]], [i], s=110, color=col, edgecolor="white", lw=1.8, zorder=3)
        ax.text(x["nn"], i - 0.3, f"{x['nn']:.0%}", ha="center", fontsize=10.5, color=INK)
    ax.axvline(0.25, color=MUTED, lw=1, ls=":")
    ax.set_xlim(0.15, 0.68)
    ax.set_title(title, loc="left", fontsize=12, color=INK, pad=10)
    ax.set_ylim(len(rows) - 0.5, -0.95)
    ax.grid(axis="x", color=GRID, lw=0.6); ax.set_axisbelow(True)
    ax.tick_params(colors=MUTED)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(MUTED)
axes[0].set_yticks(range(len(rows)), [r[0] for r in rows], color=INK)
axes[0].tick_params(axis="y", length=0)

axes[1].set_xlabel("nearest neighbour has the same behaviour type (macro over 4 types; chance 25%, dotted)", color=MUTED)
fig.suptitle("Cross-investigation SupCon learns the training investigations (61%) but not new ones; frozen bge-m3 is best held-out",
             x=0.01, ha="left", fontsize=13, color=INK)
fig.text(0.01, 0.01, f"Shaded band = label-shuffle null (mean to p95). Held-out: {R['step2_eval']['MiniLM frozen']['test_inv']['n']} "
         f"investigations; train: {R['step2_eval']['MiniLM frozen']['train_inv']['n']}. Types: "
         + ", ".join(R["types"]) + ".", color=MUTED, fontsize=9)
fig.tight_layout(rect=(0, 0.04, 1, 0.95))
fig.savefig(HERE / "nn_same_type.png", dpi=170)
print("saved nn_same_type.png")
