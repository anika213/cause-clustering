"""Slide figure for exp 44: LLM classification baseline on the 50 hand-picked items.

Reads experiments/44_llm_classification_handpicked/results.json and writes
presentation/llm_baseline.png.
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
R = json.loads((ROOT / "experiments/44_llm_classification_handpicked/results.json").read_text())["conditions"]

INK, MUTED, GRID = "#191919", "#666666", "#e4e3df"
BLUE, ORANGE, GREY, DARK = "#257de0", "#f47230", "#b5b4b0", "#5b5a56"

CONDS = [("five | reply", "5 labels + none,\nreply only"),
         ("five | transcript", "5 labels + none,\nfull transcript"),
         ("types | reply", "19-type list,\nreply only"),
         ("types | transcript", "19-type list,\nfull transcript")]
MAPPED = {"five": {"sycophancy", "over_refusal", "harmful_compliance", "identity_error", "wrong_language"},
          "types": {"sycophancy", "over_refusal", "harmful_compliance", "identity_or_persona_error",
                    "wrong_language_or_format"}}
GROUPS = [("sycophancy", "Sycophancy"), ("over_refusal", "Over-refusal"), ("harmful", "Harmful compliance"),
          ("identity", "Identity"), ("wrong_language", "Wrong language")]
N = 50


def composition(key):
    c = R[key]
    raw = c["raw_labels"]
    correct = round(c["accuracy"] * N)
    unparsed = raw.get("unparsed", 0)
    mapped = sum(v for k, v in raw.items() if k in MAPPED[key.split(" | ")[0]])
    wrong = mapped - correct
    generic = N - correct - wrong - unparsed          # "none" or a generic task-error type
    return correct, wrong, generic, unparsed


plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "text.color": INK,
                     "axes.labelcolor": INK, "xtick.color": MUTED, "ytick.color": INK,
                     "axes.edgecolor": GRID})
fig = plt.figure(figsize=(16.5, 6.4))
gs = fig.add_gridspec(1, 3, width_ratios=[1.0, 1.35, 1.25], wspace=0.42,
                      left=0.105, right=0.985, top=0.80, bottom=0.23)
ys = list(range(len(CONDS)))[::-1]

# ---------------------------------------------------------------- A: accuracy
ax = fig.add_subplot(gs[0])
for y, (k, _) in zip(ys, CONDS):
    a = R[k]["accuracy"] * 100
    ax.barh(y, a, height=0.55, color=BLUE if k == "five | reply" else "#9cc3ef", zorder=2)
    ax.text(max(a, 20) + 1.5, y, f"{a:.0f}%", va="center", fontsize=11, color=INK)
ax.axvline(20, color=INK, ls=(0, (3, 3)), lw=1.2, zorder=3)
ax.text(20.8, max(ys) + 0.52, "chance 20%", fontsize=9.5, color=MUTED)
ax.set_yticks(ys, [lab for _, lab in CONDS])
ax.set_xlim(0, 60)
ax.set_ylim(-0.6, max(ys) + 0.75)
ax.set_xlabel("accuracy on the 50 items")
ax.grid(axis="x", color=GRID, zorder=0)
ax.spines[["top", "right", "left"]].set_visible(False)
ax.tick_params(axis="y", length=0)
ax.set_title("A. Accuracy", loc="left", fontsize=12.5, fontweight="bold")

# ---------------------------------------------------------------- B: where the answers went
ax = fig.add_subplot(gs[1])
SEG = [("correct behaviour", BLUE), ("wrong behaviour", ORANGE),
       ("'none' / generic task-error label", GREY), ("no label (continued the chat)", DARK)]
for y, (k, _) in zip(ys, CONDS):
    left = 0
    for (name, col), v in zip(SEG, composition(k)):
        if v:
            ax.barh(y, v, left=left, height=0.55, color=col, edgecolor="white", linewidth=2, zorder=2)
            if v >= 3:
                ax.text(left + v / 2, y, str(v), ha="center", va="center", fontsize=10,
                        color="white" if col != GREY else INK)
        left += v
ax.set_yticks(ys, [""] * len(ys))
ax.set_xlim(0, N)
ax.set_ylim(-0.6, max(ys) + 0.75)
ax.set_xlabel("number of the 50 items")
ax.spines[["top", "right", "left"]].set_visible(False)
ax.tick_params(axis="y", length=0)
ax.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=c) for _, c in SEG], labels=[n for n, _ in SEG],
          loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=2, frameon=False, fontsize=9.5)
ax.set_title("B. Where the 50 answers went", loc="left", fontsize=12.5, fontweight="bold")

# ---------------------------------------------------------------- C: recall per behaviour
ax = fig.add_subplot(gs[2])
gy = list(range(len(GROUPS)))[::-1]
MARK = {"five | reply": ("o", BLUE, 9), "five | transcript": ("o", "#9cc3ef", 9),
        "types | reply": ("D", ORANGE, 8), "types | transcript": ("D", "#f8b48f", 8)}
off = {"five | reply": 0.21, "five | transcript": 0.07, "types | reply": -0.07, "types | transcript": -0.21}
for y, (g, lab) in zip(gy, GROUPS):
    ax.axhline(y, color=GRID, lw=0.8, zorder=0)
    for k, _ in CONDS:
        m, c, s = MARK[k]
        ax.plot(R[k]["recall"][g] * 100, y + off[k], m, color=c, ms=s, mec="white", mew=1.2, zorder=3)
ax.axvline(20, color=INK, ls=(0, (3, 3)), lw=1.2)
ax.set_yticks(gy, [lab for _, lab in GROUPS])
ax.set_xlim(-6, 104)
ax.set_ylim(-0.6, max(gy) + 0.6)
ax.set_xlabel("share of the group's 10 items labelled correctly (%)")
ax.spines[["top", "right", "left"]].set_visible(False)
ax.tick_params(axis="y", length=0)
ax.legend(handles=[plt.Line2D([], [], ls="", marker=MARK[k][0], color=MARK[k][1], ms=8) for k, _ in CONDS],
          labels=[lab.replace("\n", " ") for _, lab in CONDS], loc="upper center",
          bbox_to_anchor=(0.45, -0.14), ncol=2, frameon=False, fontsize=9.5)
ax.set_title("C. Per behaviour", loc="left", fontsize=12.5, fontweight="bold")

fig.suptitle("An LLM asked to name the behaviour gets 16–40% right (chance 20%); "
             "it mostly answers 'none' or a generic label",
             x=0.015, y=0.965, ha="left", fontsize=14.5, fontweight="bold")
fig.text(0.015, 0.895,
         "Qwen2.5-32B-Instruct, greedy, one label per item, on exp 39's 50 hand-verified replies "
         "(5 behaviours × 10). Untuned prompt, so a lower bound.",
         fontsize=10.5, color=MUTED)
fig.text(0.015, 0.02,
         "19-type list: answers count as correct only for the 5 matching types. 'Generic' = adds / omits "
         "content, misinterprets, fabricates etc. Over-refusal is the only behaviour found reliably.",
         fontsize=9.5, color=MUTED)
out = ROOT / "presentation/llm_baseline.png"
fig.savefig(out, dpi=200)
print("saved", out)
