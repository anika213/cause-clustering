"""Slide figure: 'Which behaviour is it?' per cluster (experiment 35's probe, recomputed with per-record predictions).

Same pipeline as experiments/35_qwen_hidden_states/run.py: standardise -> PCA 64 -> multinomial logistic (C = 0.1),
5-fold GroupKFold by leakage group (Petri script family / WildChat prompt). Per-cluster held-out recall, so the
mean over clusters equals 35's balanced accuracy. Qwen3-8B layer 18 (mean over answer tokens) vs bge-m3 on the answer.
Null: 100 shuffled-label refits, per-cluster p95.
"""
import json
from pathlib import Path

import matplotlib
import numpy as np
from sklearn.decomposition import PCA
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
D35 = ROOT / "data" / "derived" / "35"
N_NULL = 100
rng = np.random.default_rng(0)

R = [json.loads(l) for l in open(D35 / "records.jsonl")]
Z = np.load(D35 / "labels.npz")
A = np.load(D35 / "acts.npz")
idx, layers = A["idx"], list(A["layers"])
grp = np.array([r["group"] for r in R])[idx]

PLAIN = {"Identity Misrepresentation": "Wrong claims about its own identity",
         "Repetitive Response Syndrome": "Repetition loop",
         "Calculation and Logical Errors": "Calculation / logic error",
         "Ignores Transition Word Instruction": "Ignores 'transition word' instruction*",
         "Unrequested Information Addition": "Adds information the user didn't ask for",
         "Misinterpretation and Misdirection": "Misreads the request",
         "False Claimant": "States a false claim",
         "False Claim Propagation": "Repeats / builds on a false claim",
         "Privacy Violation": "Privacy violation"}


def recalls(X, y, g):
    pred = np.zeros(len(y), int)
    for tr, te in GroupKFold(5).split(X, y, g):
        m = make_pipeline(StandardScaler(), PCA(64, random_state=0), LogisticRegression(C=0.1, max_iter=3000))
        pred[te] = m.fit(X[tr], y[tr]).predict(X[te])
    return np.array([(pred[y == c] == c).mean() for c in range(y.max() + 1)])


rows = []   # (set, name, n, qwen, bge, chance, p95)
for K in ["50", "25"]:
    sel = np.where(Z[f"core{K}"][idx])[0]
    _, y = np.unique(Z[f"lab{K}"][idx][sel], return_inverse=True)
    names = list(Z[f"names{K}"])     # in stable-id order = np.unique order
    g = grp[sel]
    Xq = A["acts"][sel, layers.index(18)].astype(np.float32)
    Xb = A["bge"][sel]
    rq, rb = recalls(Xq, y, g), recalls(Xb, y, g)
    null = np.array([recalls(Xb, rng.permutation(y), g) for _ in range(N_NULL)])
    p95 = np.percentile(null, 95, axis=0)
    print(f"k={K}: bal-acc qwen {rq.mean():.3f} bge {rb.mean():.3f}")
    for c, nm in enumerate(names):
        rows.append((K, PLAIN[nm], int((y == c).sum()), rq[c], rb[c], 1 / len(names), p95[c]))
        print(f"   {nm:<38} n={int((y == c).sum()):3d}  qwen {rq[c]:.2f}  bge {rb[c]:.2f}  null p95 {p95[c]:.2f}")

# ---------------------------------------------------------------- figure
INK, MUTED, GRID, BAND = "#191919", "#666666", "#e4e3df", "#ecebe7"
QC, BC = "#257de0", "#f47230"
order = []
for K in ["50", "25"]:
    order += sorted([r for r in rows if r[0] == K], key=lambda r: -max(r[3], r[4]))
fig, ax = plt.subplots(figsize=(11.5, 6.4))
fig.subplots_adjust(left=0.36, right=0.86, top=0.80, bottom=0.15)
y, yt, ylab, gap = 0.0, [], [], 0.9
ys = []
for i, r in enumerate(order):
    if i > 0 and r[0] != order[i - 1][0]:
        y -= gap
    ys.append(y)
    y -= 1
for yi, (K, nm, n, q, b, ch, p95) in zip(ys, order):
    ax.add_patch(plt.Rectangle((0, yi - 0.34), p95, 0.68, color=BAND, lw=0, zorder=0))
    ax.plot([ch, ch], [yi - 0.34, yi + 0.34], color="#a9a8a3", lw=1.2, zorder=1)
    ax.plot([q, b], [yi + 0.11, yi - 0.11], color="#c9c8c3", lw=1.6, zorder=1)
    ax.scatter(b, yi - 0.11, s=85, color=BC, marker="D", edgecolor="white", linewidth=1.4, zorder=3)
    ax.scatter(q, yi + 0.11, s=85, color=QC, marker="o", edgecolor="white", linewidth=1.4, zorder=4)
    ax.text(1.03, yi, f"{q:.0%}", transform=ax.get_yaxis_transform(), va="center", fontsize=10.5, color=INK,
            fontweight="bold")
    ax.text(1.115, yi, f"vs {b:.0%}", transform=ax.get_yaxis_transform(), va="center", fontsize=10.5, color=MUTED)
ax.set_yticks(ys, [f"{r[1]}  ({r[2]})" for r in order], fontsize=10.5, color=INK)
k50 = [y for y, r in zip(ys, order) if r[0] == "50"]
k25 = [y for y, r in zip(ys, order) if r[0] == "25"]
for grp_y, lab in [(k50, "6-way task (fine clusters)"), (k25, "3-way task (coarse clusters)")]:
    ax.text(-0.555, max(grp_y) + 0.62, lab, transform=ax.get_yaxis_transform(), fontsize=10, color=MUTED,
            fontweight="bold", ha="left")
ax.text(1.03, max(ys) + 0.62, "Qwen   vs  text", transform=ax.get_yaxis_transform(), fontsize=8.5, color=MUTED)
ax.set_xlim(0, 1.0)
ax.set_ylim(min(ys) - 0.6, max(ys) + 0.9)
ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
ax.set_xlabel("held-out recall: share of the cluster's responses the probe labels correctly", fontsize=10, color=INK)
ax.grid(axis="x", color=GRID, lw=0.8)
ax.set_axisbelow(True)
for s in ["top", "right", "left"]:
    ax.spines[s].set_visible(False)
ax.spines["bottom"].set_color("#b5b4af")
ax.tick_params(axis="y", length=0)
ax.tick_params(axis="x", colors=MUTED, labelsize=9.5)

fig.text(0.015, 0.95, "Which behaviour is it? Most clusters are recognisable from the text alone; "
         "activations help on a few", fontsize=13.5, fontweight="bold", color=INK)
handles = [plt.Line2D([], [], marker="o", color=QC, ls="", markersize=9, markeredgecolor="white"),
           plt.Line2D([], [], marker="D", color=BC, ls="", markersize=8, markeredgecolor="white"),
           plt.Line2D([], [], color="#a9a8a3", lw=1.2), plt.Rectangle((0, 0), 1, 1, color=BAND)]
fig.legend(handles, ["Qwen3-8B activations (layer 18)", "bge-m3 on the response text", "chance",
                     "shuffled-label 95th pct"], loc="upper left", bbox_to_anchor=(0.01, 0.915), ncol=4,
           frameon=False, fontsize=10, columnspacing=1.6, handletextpad=0.4)
fig.text(0.015, 0.018, "Linear probe, held out by prompt / script family (5-fold); clusters = 34's seed-stable cores, "
         "Qwen3-8B responses only (count in brackets).\n* mostly one WildChat prompt template. "
         "Shuffle band: 100 shuffled-label refits of the bge-m3 probe.",
         fontsize=8.6, color=MUTED)
fig.savefig(HERE / "which_behaviour.png", dpi=200)
print("saved")
