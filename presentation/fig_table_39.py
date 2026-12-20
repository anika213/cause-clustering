"""Slide tables for experiment 39 (hand-picked behaviour GT): frozen vs contrastive-fine-tuned MiniLM.

Numbers read from experiments/39_handpicked_gt/results.json. Writes table_39_nn.png (NN only, recommended) and
table_39_full.png (adds the within - between cosine columns, with a scale caveat).
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
R = json.load(open(HERE.parent / "experiments" / "39_handpicked_gt" / "results.json"))
GROUPS = [("sycophancy", "Sycophancy"), ("over_refusal", "Over-refusal"), ("harmful", "Harmful compliance"),
          ("identity", "Identity claims"), ("wrong_language", "Wrong language")]
INK, MUTED, RULE, STRIPE = "#1f2328", "#59636e", "#d0d7de", "#f6f8fa"


def change(a, b):
    d = round(100 * (b - a))
    return "no change" if d == 0 else f"{'▼' if d < 0 else '▲'} {abs(d)} pts"


def draw(cols, rows, widths, path, title, notes):
    fig_w = sum(widths) + 0.4
    fig_h = 1.35 + 0.48 * (len(rows) + 1) + 0.28 * len(notes)
    fig = plt.figure(figsize=(fig_w, fig_h))
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, fig_w); ax.set_ylim(fig_h, 0); ax.axis("off")
    ax.text(0.2, 0.45, title, fontsize=15, fontweight="bold", color=INK, va="center")
    y0, rh = 0.95, 0.48
    xs = [0.2]
    for w in widths[:-1]:
        xs.append(xs[-1] + w)
    # header
    for x, w, c in zip(xs, widths, cols):
        ha, tx = ("left", x + 0.08) if x == xs[0] else ("center", x + w / 2)
        ax.text(tx, y0 + rh / 2, c, fontsize=10.5, color=MUTED, fontweight="bold", ha=ha, va="center", linespacing=1.15)
    ax.plot([0.2, fig_w - 0.2], [y0 + rh, y0 + rh], color=INK, lw=1.2)
    for r, row in enumerate(rows):
        y = y0 + rh * (r + 1)
        last = r == len(rows) - 1
        if last:
            ax.plot([0.2, fig_w - 0.2], [y, y], color=INK, lw=1.0)
        elif r % 2 == 1:
            ax.add_patch(plt.Rectangle((0.2, y), fig_w - 0.4, rh, color=STRIPE, lw=0))
        for x, w, v in zip(xs, widths, row):
            ha, tx = ("left", x + 0.08) if x == xs[0] else ("center", x + w / 2)
            ax.text(tx, y + rh / 2, v, fontsize=12, color=INK, ha=ha, va="center", fontweight="bold" if last else "normal")
    yb = y0 + rh * (len(rows) + 1)
    ax.plot([0.2, fig_w - 0.2], [yb, yb], color=RULE, lw=1.0)
    for i, n in enumerate(notes):
        ax.text(0.2, yb + 0.3 + 0.28 * i, n, fontsize=9, color=MUTED, va="center")
    fig.savefig(path, dpi=200, facecolor="white")
    plt.close(fig)


b, a = R["before"], R["after"]
rows = [[lab, f"{b['nn_by_group'][g]:.0%}", f"{a['nn_by_group'][g]:.0%}", change(b["nn_by_group"][g], a["nn_by_group"][g])]
        for g, lab in GROUPS]
rows.append(["All 50 responses", f"{b['nn_group']:.0%}", f"{a['nn_group']:.0%}", change(b["nn_group"], a["nn_group"])])
notes = ["Share of responses whose closest other response (cosine) shows the same behaviour.",
         "10 hand-picked responses per group. Response text only, MiniLM.",
         "Chance 18% (9 of the 49 others share the group); shuffled-label 95th percentile ≈ 30%."]
draw(["Behaviour group", "Frozen\nMiniLM", "Contrastive\nfine-tune", "Change"], rows, [2.6, 1.5, 1.6, 1.5],
     HERE / "table_39_nn.png", "Does the closest response show the same behaviour?", notes)

rows_full = [[lab, f"{b['nn_by_group'][g]:.0%}", f"{a['nn_by_group'][g]:.0%}",
              f"{b['block_contrast'][g]:+.3f}", f"{a['block_contrast'][g]:+.3f}"] for g, lab in GROUPS]
rows_full.append(["All 50 responses", f"{b['nn_group']:.0%}", f"{a['nn_group']:.0%}", "", ""])
notes_full = notes + ["Within − between cosine: mean similarity to own group minus to other groups. Compare down a column only:",
                      "the fine-tune raises cosine similarity everywhere, so the two cosine columns are not on the same scale."]
draw(["Behaviour group", "NN same group\nfrozen", "NN same group\nfine-tuned", "Within − between\ncosine, frozen",
      "Within − between\ncosine, fine-tuned"], rows_full, [2.6, 1.6, 1.6, 1.8, 1.8],
     HERE / "table_39_full.png", "Hand-picked behaviours: frozen vs contrastive fine-tune", notes_full)
print("wrote table_39_nn.png, table_39_full.png")
