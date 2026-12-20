"""Per-step figure for exp 46: the baseline (b0, exp 44's prompt) vs one step, transcript + reply input only.
Usage: python fig_step.py <step name> <variant> "<short description of the step>" ["<footnote>"] [--prev <variant> "<name>"]
e.g.   python fig_step.py formatting_edits s1a "delimiters + instruction after the transcript"
Writes <step name>_answers.png and <step name>_per_behaviour.png. Reads the cached predictions in preds/ directly.
"""
import json
import sys
from math import comb
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).resolve().parent
GT = [json.loads(l) for l in open(HERE.parents[0] / "39_handpicked_gt" / "gt.jsonl")]
MAP = {"sycophancy": "sycophancy", "over_refusal": "over_refusal", "harmful_compliance": "harmful",
       "identity_error": "identity", "wrong_language": "wrong_language", "none": "none"}
GROUPS = [("sycophancy", "Sycophancy"), ("over_refusal", "Over-refusal"), ("harmful", "Harmful compliance"),
          ("identity", "Identity"), ("wrong_language", "Wrong language")]
args = sys.argv[1:]
prev = None
if "--prev" in args:
    k = args.index("--prev")
    prev, prev_name = args[k + 1], args[k + 2]
    del args[k:k + 3]
step, variant, desc = args[0], args[1], args[2]
STEP = step.replace("_", " ").capitalize()
note = args[3] if len(args) > 3 else ""
N = len(GT)
y = np.array([g["group"] for g in GT])


def load(v):
    labs = [r["label"] for r in json.load(open(HERE / "preds" / f"{v}__transcript.json"))]
    yhat = np.array([MAP.get(l, "other") for l in labs])
    ok = yhat == y
    return dict(ok=ok, correct=int(ok.sum()), none=labs.count("none"), unparsed=sum(l not in MAP for l in labs),
                recall={g: ok[y == g].mean() * 100 for g, _ in GROUPS})


B, S = load("b0"), load(variant)
P = load(prev) if prev else None


def flips(a, b):
    gained, lost = int((b["ok"] & ~a["ok"]).sum()), int((~b["ok"] & a["ok"]).sum())
    n = gained + lost
    p = min(1.0, 2 * sum(comb(n, j) for j in range(min(gained, lost) + 1)) / 2 ** n) if n else 1.0
    return f"{gained} items fixed, {lost} broken (exact McNemar " + ("p < 0.001)" if p < 0.001 else f"p = {p:.2f})")

INK, MUTED, GRID = "#191919", "#666666", "#e4e3df"
BLUE, ORANGE, GREY, DARK, PALE = "#257de0", "#f47230", "#b5b4b0", "#5b5a56", "#9cc3ef"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "text.color": INK, "ytick.color": INK,
                     "xtick.color": MUTED, "axes.edgecolor": GRID})
SUB = ("Qwen2.5-32B judge, " + ("5 behaviours, no 'none' (earlier rows had 'none')" if variant in {"s3n", "s4"} else "5 behaviours + 'none'") + ", 50 hand-verified items, transcript + reply.\n" +
       (f"Against {prev_name.lower()}: {flips(P, S)}. Against the baseline: {flips(B, S)}." if P else
        f"Against the baseline: {flips(B, S)}."))


def finish(fig, title, name, top):
    fig.suptitle(title, x=0.015, y=0.965, ha="left", fontsize=13.5, fontweight="bold")
    fig.text(0.015, top, SUB, fontsize=10, color=MUTED, va="top", linespacing=1.5)
    if note:
        fig.text(0.015, 0.015, note, fontsize=9.5, color=MUTED)
    fig.savefig(HERE / name, dpi=170)
    plt.close(fig)
    print("saved", HERE / name)


# ---------------------------------------------------------------- figure 1: what the judge answered
fig, ax = plt.subplots(figsize=(11, 4.4 + (0.9 if P else 0)))
fig.subplots_adjust(left=0.17, right=0.92, top=0.72, bottom=0.3)
SEG = [("correct", BLUE), ("wrong behaviour", ORANGE), ("'none'", GREY), ("no label (continued the chat)", DARK)]
rows = ([(2, "Baseline\n(exp 44 prompt)", B), (1, prev_name, P), (0, STEP, S)] if P else
        [(1, "Baseline\n(exp 44 prompt)", B), (0, STEP, S)])
for yy, _, d in rows:
    segs = [d["correct"], N - d["correct"] - d["none"] - d["unparsed"], d["none"], d["unparsed"]]
    left = 0
    for (name, col), k in zip(SEG, segs):
        if k:
            ax.barh(yy, k, left=left, height=0.55, color=col, edgecolor="white", linewidth=2)
            if k >= 3:
                ax.text(left + k / 2, yy, str(k), ha="center", va="center", fontsize=10.5,
                        color=INK if col == GREY else "white")
        left += k
    ax.text(N + 1, yy, f"{d['correct'] / N:.0%}", va="center", fontsize=12, fontweight="bold")
ax.set_yticks([r[0] for r in rows], [r[1] for r in rows])
ax.set_xlim(0, N)
ax.set_ylim(-0.55, len(rows) - 0.45)
ax.set_xlabel("number of the 50 items")
ax.spines[["top", "right", "left"]].set_visible(False)
ax.tick_params(axis="y", length=0)
ax.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=c) for _, c in SEG], labels=[s for s, _ in SEG],
          loc="upper center", bbox_to_anchor=(0.5, -0.25), ncol=4, frameon=False, fontsize=9.5)
finish(fig, (f"{STEP} ({desc}): accuracy {B['correct'] / N:.0%} → {P['correct'] / N:.0%} → {S['correct'] / N:.0%}" if P else f"{STEP} ({desc}): accuracy {B['correct'] / N:.0%} → {S['correct'] / N:.0%}"),
       f"{step}_answers.png", 0.895)

# ---------------------------------------------------------------- figure 2: per behaviour
fig, ax = plt.subplots(figsize=(11, 5.2))
fig.subplots_adjust(left=0.2, right=0.97, top=0.76, bottom=0.24)
gy = list(range(len(GROUPS)))[::-1]
for yy, (g, lab) in zip(gy, GROUPS):
    b, s = B["recall"][g], S["recall"][g]
    ax.plot([-5, 100], [yy, yy], color=GRID, lw=0.8, zorder=0)
    a0 = P["recall"][g] if P else b
    if s != a0:
        ax.annotate("", xy=(s, yy), xytext=(a0, yy),
                    arrowprops=dict(arrowstyle="-|>", color=BLUE, lw=1.6, shrinkA=6, shrinkB=6), zorder=2)
    if P:
        ax.plot(P["recall"][g], yy, "D", color=ORANGE, ms=8, mec="white", mew=1.2, zorder=3, clip_on=False)
    ax.plot(b, yy, "o", color=PALE, ms=10, mec="white", mew=1.2, zorder=3)
    ax.plot(s, yy, "o", color=BLUE, ms=10, mec="white", mew=1.2, zorder=4, clip_on=False)
    ax.text(106, yy, (f"{b:.0f} → {P['recall'][g]:.0f} → {s:.0f}" if P else f"{b:.0f} → {s:.0f}"),
            va="center", fontsize=10.5, color=INK)
ax.set_yticks(gy, [lab for _, lab in GROUPS])
ax.set_xlim(-5, 122)
ax.set_xticks(range(0, 101, 20))
ax.set_ylim(-0.6, len(GROUPS) - 0.4)
ax.set_xlabel("% of the group's 10 items labelled correctly")
ax.spines[["top", "right", "left"]].set_visible(False)
ax.spines["bottom"].set_bounds(-5, 100)
ax.tick_params(axis="y", length=0)
ax.legend(handles=[plt.Line2D([], [], ls="", marker=m, color=c, ms=9) for m, c in
                   ([("o", PALE), ("D", ORANGE), ("o", BLUE)] if P else [("o", PALE), ("o", BLUE)])],
          labels=["baseline"] + ([prev_name.lower()] if P else []) + [STEP.lower()], loc="upper center", bbox_to_anchor=(0.42, -0.17), ncol=3,
          frameon=False, fontsize=9.5)
finish(fig, f"{STEP} ({desc}): accuracy per behaviour", f"{step}_per_behaviour.png", 0.905)
