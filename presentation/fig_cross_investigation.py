"""Slide figure + table for the 'next step' (experiment 36): contrastive training with positives from OTHER
investigations of the same behaviour type. Numbers read from experiments/36_cross_investigation_contrastive/results.json.
Metric: nearest neighbour (one vector per investigation = mean of its behaviour completions) has the same LLM
behaviour type, macro over 4 types (chance 25%). Band = label-shuffle null, mean to p95.
The collapsed cross-investigation triplet row (last-epoch weights) and the "unrelated-pair cosine" column come from
collapse_check.json (collapse_check.py). Writes cross_investigation_results.png and cross_investigation_table.png.
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
R = json.load(open(ROOT / "experiments" / "36_cross_investigation_contrastive" / "results.json"))
E, S = R["step2_eval"], R["step2b"]
C = json.load(open(HERE / "collapse_check.json"))["rows"]
COLL = C["Cross-investigation triplets (last epoch)"]
INK, MUTED, GRID, BAND = "#191919", "#666666", "#e4e3df", "#ecebe7"
BLUE, ORANGE, GREY = "#257de0", "#f47230", "#9c9c9c"

frozen = E["MiniLM frozen"]
rows = [  # label, results or None (collapsed), colour, marker
    ("MiniLM, no training", frozen, GREY, "o"),
    ("Within-investigation triplets (exp 26)", E["26 fine-tune (within-investigation)"], GREY, "o"),
    ("Cross-investigation triplets\n(positive: other investigation, same type;\nnegative: same prompt, no behaviour)", COLL, GREY, "o"),
    ("Cross-investigation SupCon\n(all same-type items in the batch are positives)", S["real"], BLUE, "o"),
    ("SupCon with shuffled types (control)", S["shuffled"], GREY, "o"),
    ("bge-m3, no training (reference)", E["bge-m3 frozen (reference)"], ORANGE, "D"),
]
panels = [("train_inv", "Training investigations (234)", "what the model was trained on"),
          ("test_inv", "Held-out investigations (71)", "new investigations: the real test")]

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11})
fig, axes = plt.subplots(1, 2, figsize=(14, 6.2), sharey=True)
fig.subplots_adjust(left=0.27, right=0.98, top=0.78, bottom=0.17, wspace=0.08)
for ax, (key, title, sub) in zip(axes, panels):
    for i, (name, res, col, mk) in enumerate(rows):
        x = res[key]
        if res is COLL and key == "train_inv":
            ax.text(0.37, i, f"collapsed: unrelated responses at cosine {COLL['unrelated_cos']:.2f}",
                    va="center", fontsize=9.4, color=MUTED, style="italic")
        ax.plot([x["null_mean"], x["null_p95"]], [i, i], color=BAND, lw=13, solid_capstyle="butt", zorder=1)
        ax.scatter([x["nn"]], [i], s=120, color=col, marker=mk, edgecolor="white", lw=1.8, zorder=3)
        ax.text(x["nn"] + 0.012, i, f"{x['nn']:.0%}", va="center", fontsize=10.5, color=INK,
                fontweight="bold" if col == BLUE else "normal")
    ax.axvline(0.25, color=MUTED, lw=1, ls=":")
    ax.set_xlim(0.15, 0.68)
    ax.set_ylim(len(rows) - 0.5, -0.6)
    ax.grid(axis="x", color=GRID, lw=0.7)
    ax.set_axisbelow(True)
    ax.tick_params(colors=MUTED)
    ax.tick_params(axis="y", length=0)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#b5b4af")
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:.0%}"))
    ax.text(0, 1.1, title, transform=ax.transAxes, fontsize=12.5, fontweight="bold", color=INK)
    ax.text(0, 1.04, sub, transform=ax.transAxes, fontsize=10, color=MUTED)
axes[0].set_yticks(range(len(rows)), [r[0] for r in rows], color=INK, fontsize=10.3)
axes[0].tick_params(axis="y", length=0)
fig.text(0.625, 0.085, "nearest neighbour has the same behaviour type (4 types; chance 25%, dotted)",
         ha="center", fontsize=10.5, color=INK)
fig.text(0.015, 0.955, "Positives from other investigations: learns the training set (61%), not new investigations (33%)",
         fontsize=14.5, fontweight="bold", color=INK)
fig.text(0.015, 0.905, "Held out, every trained model sits inside the shuffled-label band; untrained bge-m3 is still best",
         fontsize=11, color=MUTED)
fig.text(0.015, 0.02, "Experiment 36. Qwen3-8B WildChat investigations (exp 26's split), response text only, MiniLM base. "
         "Labels: LLM behaviour type (fabricates content, ignores instruction,\nmisinterprets request, states incorrect fact). "
         "One vector per investigation = mean of its behaviour completions. Grey band = label-shuffle null (mean to 95th percentile). One seed.",
         fontsize=8.6, color=MUTED)
fig.savefig(HERE / "cross_investigation_results.png", dpi=200)

# ---------------------------------------------------------------- table
def pct(r, k):
    return f"{r[k]['nn']:.0%}"


trows = [
    ["MiniLM, no training", "-", "-", pct(frozen, "train_inv"), pct(frozen, "test_inv"), f"{frozen['test_inv']['null_p95']:.0%}"],
    ["Within-investigation triplets (26)", "same investigation", "same prompt, no behaviour",
     pct(E["26 fine-tune (within-investigation)"], "train_inv"), pct(E["26 fine-tune (within-investigation)"], "test_inv"),
     f"{E['26 fine-tune (within-investigation)']['test_inv']['null_p95']:.0%}"],
    ["Cross-investigation triplets", "other investigation,\nsame type", "same prompt, no behaviour", pct(COLL, "train_inv"),
     pct(COLL, "test_inv"), f"{COLL['test_inv']['null_p95']:.0%}"],
    ["Cross-investigation SupCon", "every same-type item\nin the batch", "every other-type item", pct(S["real"], "train_inv"),
     pct(S["real"], "test_inv"), f"{S['real']['test_inv']['null_p95']:.0%}"],
    ["SupCon, shuffled types (control)", "random", "random", pct(S["shuffled"], "train_inv"), pct(S["shuffled"], "test_inv"),
     f"{S['shuffled']['test_inv']['null_p95']:.0%}"],
    ["bge-m3, no training", "-", "-", pct(E["bge-m3 frozen (reference)"], "train_inv"),
     pct(E["bge-m3 frozen (reference)"], "test_inv"), f"{E['bge-m3 frozen (reference)']['test_inv']['null_p95']:.0%}"],
]
cols = ["Model", "Positive", "Negative", "Training\ninvestigations", "Held-out\ninvestigations", "Held-out\nnull p95",
        "Cosine between\nunrelated responses"]
for row, key in zip(trows, ["MiniLM, no training", "Within-investigation triplets (26)", "Cross-investigation triplets (last epoch)",
                            "Cross-investigation SupCon", "SupCon, shuffled types (control)", "bge-m3, no training"]):
    row.append(f"{C[key]['unrelated_cos']:.2f}")
fig2, ax = plt.subplots(figsize=(13.5, 4.2))
fig2.subplots_adjust(left=0.01, right=0.99, top=0.86, bottom=0.14)
ax.axis("off")
t = ax.table(cellText=trows, colLabels=cols, loc="upper left", cellLoc="left", colLoc="left",
             colWidths=[0.21, 0.15, 0.18, 0.11, 0.11, 0.09, 0.15], bbox=[0, 0, 1, 1])
t.auto_set_font_size(False)
for (r, c), cell in t.get_celld().items():
    cell.set_edgecolor(GRID)
    cell.set_linewidth(0.8)
    cell.set_fontsize(10.3)
    cell.PAD = 0.03
    if r == 0:
        cell.set_facecolor("#f4f3f0")
        cell.set_text_props(fontweight="bold", color=INK)
    else:
        cell.set_text_props(color=INK)
        if r == 4:
            cell.set_facecolor("#eaf2fc")
            if c in (3, 4):
                cell.set_text_props(fontweight="bold", color=INK)
        if r == 3 and c == 6:
            cell.set_text_props(fontweight="bold", color=INK)
fig2.text(0.01, 0.92, "Contrastive training with cross-investigation positives (experiment 36)", fontsize=13.5,
          fontweight="bold", color=INK)
fig2.text(0.01, 0.025, "Training / held-out columns: nearest neighbour has the same LLM behaviour type, 4 types (chance 25%); a held-out "
          "score must beat the null p95 to count. Last column: mean cosine between responses\nfrom two different held-out "
          "investigations (near 1 = every response looks the same, i.e. collapse; compare within a model, bge-m3 runs higher by default). "
          "MiniLM base, Qwen3-8B WildChat, one seed.", fontsize=8.6, color=MUTED)
fig2.savefig(HERE / "cross_investigation_table.png", dpi=200)
print("saved")
