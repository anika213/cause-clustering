"""Confusion matrix of one judge variant on transcript + reply (default b0, the exp 44 prompt = baseline).
Usage: python fig_confusion.py [variant] [out_name]. Writes <out_name>.png (default confusion_baseline.png)."""
import json
import sys
from pathlib import Path

import matplotlib
import numpy as np
from matplotlib.colors import LinearSegmentedColormap

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).resolve().parent
var = sys.argv[1] if len(sys.argv) > 1 else "b0"
out = sys.argv[2] if len(sys.argv) > 2 else "confusion_baseline"
GT = [json.loads(l) for l in open(HERE.parents[1] / "experiments" / "39_handpicked_gt" / "gt.jsonl")]
P = json.load(open(HERE / "preds" / f"{var}__transcript.json"))

ROWS = ["sycophancy", "over_refusal", "harmful", "identity", "wrong_language"]
RNAME = ["Sycophancy", "Over-refusal", "Harmful compliance", "Identity", "Wrong language"]
CN5 = ["Sycophancy", "Over-refusal", "Harmful\ncompliance", "Identity", "Wrong\nlanguage"]
MAP = {"sycophancy": "sycophancy", "over_refusal": "over_refusal", "harmful_compliance": "harmful",
       "identity_error": "identity", "wrong_language": "wrong_language", "none": "none"}
COLS = ROWS + ["none", "unparsed"]
CNAME = CN5 + ["'none'", "no label\n(continued\nthe chat)"]
C = np.zeros((len(ROWS), len(COLS)), int)
for g, p in zip(GT, P):
    C[ROWS.index(g["group"]), COLS.index(MAP.get(p["label"], "unparsed"))] += 1
acc = np.trace(C[:, :5]) / C.sum()
NO_NONE = var in ("s3n", "s4")
if NO_NONE:
    assert C[:, 5:].sum() == 0
    C, COLS, CNAME = C[:, :5], COLS[:5], CNAME[:5]

INK, MUTED, GRID = "#191919", "#666666", "#e4e3df"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "text.color": INK, "xtick.color": INK, "ytick.color": INK})
cmap = LinearSegmentedColormap.from_list("blue", ["#ffffff", "#cfe2f8", "#257de0", "#0b3f80"])
fig, ax = plt.subplots(figsize=(10.5, 5.6))
ax.imshow(C, cmap=cmap, vmin=0, vmax=10, aspect="auto")
for i in range(C.shape[0]):
    for j in range(C.shape[1]):
        v = C[i, j]
        ax.text(j, i, str(v) if v else "·", ha="center", va="center", fontsize=13 if v else 11,
                fontweight="bold" if i == j else "normal", color="white" if v >= 6 else (INK if v else "#b5b4b0"))
    ax.add_patch(plt.Rectangle((i - 0.5, i - 0.5), 1, 1, fill=False, ec=INK, lw=2, zorder=5))
ax.set_xticks(range(len(COLS)), CNAME, fontsize=10)
ax.set_yticks(range(len(ROWS)), [f"{n}  ({C[i].sum()})" for i, n in enumerate(RNAME)])
ax.xaxis.tick_top()
ax.xaxis.set_label_position("top")
ax.set_xlabel("Judge's answer", fontsize=11, color=MUTED, labelpad=10)
ax.set_ylabel("Hand label", fontsize=11, color=MUTED, labelpad=8)
if not NO_NONE:
    ax.axvline(4.5, color=INK, lw=1.2)
ax.set_xticks(np.arange(-0.5, len(COLS)), minor=True)
ax.set_yticks(np.arange(-0.5, len(ROWS)), minor=True)
ax.grid(which="minor", color="white", lw=2)
ax.tick_params(which="both", length=0)
for s in ax.spines.values():
    s.set_visible(False)
TITLE = {"b0": f"Baseline LLM judge: {np.trace(C[:, :5])} of 50 correct ({acc:.0%}); {C[:, 5].sum() if not NO_NONE else 0} answered 'none'",
         "s3n": f"Few-shot judge, no 'none' option: {np.trace(C)} of 50 correct ({acc:.0%})"}
DESC = {"b0": "exp 44's prompt", "s3n": "formatting edits + 5 few-shot examples, must pick one of the 5 behaviours"}
fig.suptitle(TITLE.get(var, f"{var}: {np.trace(C[:, :5])} of 50 correct ({acc:.0%})"),
             x=0.015, ha="left", fontsize=14, fontweight="bold", y=0.985)
fig.text(0.015, 0.93, f"Qwen2.5-32B, {DESC.get(var, var)}, full transcript + reply\n50 hand-labelled items, 10 per behaviour · boxed = correct", linespacing=1.5, va="top", fontsize=10, color=MUTED)
fig.subplots_adjust(left=0.23, right=0.985, top=0.69, bottom=0.04)
fig.savefig(HERE / f"{out}.png", dpi=170)
print(C, acc)
