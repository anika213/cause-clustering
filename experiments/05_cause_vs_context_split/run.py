"""Split each embedding into a cause part and a context part, using cause labels only.

Two ways to do the split, both fitted on training scenarios and applied to held-out scenarios:

  A. remove_context : context subspace = top-k PCs of the *within-cause* scatter
                      (records with the same cause differ mostly by context).
                      Project it out; what's left is "cause + everything else".
  B. keep_cause     : cause subspace = LDA directions (shrinkage) fitted on cause labels.
                      Keep only that; the orthogonal remainder is "everything else".

Scenario labels are never used to build any representation (except the `oracle`
reference, which is experiment 01's scenario-mean removal on the test set).

Evaluation: leave-two-scenarios-out. Fit on 3 scenarios (36 records), test on the other
2 (24 records = 2 scenarios x 6 causes x 2 variants), so the test set contains context
variation. All 10 scenario pairs are used as folds.
"""
import itertools
import json
import os
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
import random
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
from sentence_transformers import SentenceTransformer
from sklearn.cluster import KMeans
from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
from sklearn.metrics import adjusted_rand_score

SEED = 0
random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)
KM_SEEDS = range(10)
N_PERM = 20
K_SWEEP = [1, 2, 3, 4, 6, 8, 12, 16, 24, 30]
K_MAIN = 2  # fixed in advance: n_train_scenarios - 1 (see tldr)

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / "cause_context_toy.jsonl"
records = [json.loads(l) for l in open(DATA)]
texts = [r["prompt"] + "\n\n" + r["response"] for r in records]
scen = np.array([r["scenario"] for r in records])
cause = np.array([r["cause"] for r in records])
SCENS = sorted(set(scen))
N_CAUSE = len(set(cause))

model = SentenceTransformer("sentence-transformers/all-mpnet-base-v2", device="cpu")
X = model.encode(texts, batch_size=16, show_progress_bar=False, convert_to_numpy=True)


def l2(a):
    n = np.linalg.norm(a, axis=1, keepdims=True)
    return a / np.where(n == 0, 1, n)


X = l2(X)


# ---------- fitting (training records + cause labels only) ----------
def context_basis(Xtr, ytr):
    """Orthonormal basis (rows) of within-cause scatter, ordered by variance."""
    C = Xtr.copy()
    for c in np.unique(ytr):
        m = ytr == c
        C[m] -= Xtr[m].mean(axis=0)
    _, _, Vt = np.linalg.svd(C, full_matrices=False)
    return Vt


def fit_lda(Xtr, ytr):
    lda = LinearDiscriminantAnalysis(solver="eigen", shrinkage="auto",
                                     n_components=N_CAUSE - 1).fit(Xtr, ytr)
    Q, _ = np.linalg.qr(lda.scalings_[:, :N_CAUSE - 1])  # orthonormal span in input space
    return lda, Q


# ---------- metrics on the test set ----------
def km_ari(E, labels, k):
    out = []
    for s in KM_SEEDS:
        lab = KMeans(n_clusters=k, n_init=10, random_state=s).fit_predict(E)
        out.append(adjusted_rand_score(labels, lab))
    return float(np.mean(out))


def nn_rates(E, yc, ys):
    S = E @ E.T
    np.fill_diagonal(S, -np.inf)
    nn = S.argmax(axis=1)
    return float((yc[nn] == yc).mean()), float((ys[nn] == ys).mean())


def score(E, yc, ys):
    E = l2(E)
    nc, ns = nn_rates(E, yc, ys)
    return dict(ari_cause=km_ari(E, yc, N_CAUSE), ari_scen=km_ari(E, ys, len(set(ys))),
                nn_cause=nc, nn_scen=ns)


# ---------- run all folds ----------
rows = []        # one dict per (fold, method)
sweep = []       # (fold, k, method, metrics)
rng = np.random.default_rng(SEED)

for test_pair in itertools.combinations(SCENS, 2):
    te = np.isin(scen, test_pair)
    tr = ~te
    Xtr, ytr, Xte = X[tr], cause[tr], X[te]
    yc, ys = cause[te], scen[te]
    fold = "+".join(test_pair)

    def add(method, E):
        rows.append(dict(fold=fold, method=method, **score(E, yc, ys)))

    # references
    add("raw", Xte)
    O = Xte.copy()
    for s in test_pair:
        m = ys == s
        O[m] -= Xte[m].mean(axis=0)
    add("oracle_scenario_mean", O)

    # A. remove context subspace
    Vt = context_basis(Xtr, ytr)
    for k in K_SWEEP:
        V = Vt[:k]
        ctx = Xte @ V.T @ V
        sweep.append(dict(fold=fold, k=k, method="remove_context", **score(Xte - ctx, yc, ys)))
        if k == K_MAIN:
            add("A_remove_context", Xte - ctx)
            add("A_removed_part", ctx)
        # null: same procedure with shuffled cause labels
        null = []
        for _ in range(N_PERM):
            Vp = context_basis(Xtr, rng.permutation(ytr))[:k]
            null.append(score(Xte - Xte @ Vp.T @ Vp, yc, ys))
        nm = {key: float(np.mean([d[key] for d in null])) for key in null[0]}
        sweep.append(dict(fold=fold, k=k, method="remove_context_null", **nm))
        if k == K_MAIN:
            rows.append(dict(fold=fold, method="A_null_shuffled", **nm))

    # B. keep cause subspace
    lda, Q = fit_lda(Xtr, ytr)
    add("B_keep_cause", lda.transform(Xte))
    add("B_remainder", Xte - Xte @ Q @ Q.T)
    null = []
    for _ in range(N_PERM):
        lp, _ = fit_lda(Xtr, rng.permutation(ytr))
        null.append(score(lp.transform(Xte), yc, ys))
    rows.append(dict(fold=fold, method="B_null_shuffled",
                     **{key: float(np.mean([d[key] for d in null])) for key in null[0]}))
    print(f"fold {fold} done", flush=True)

# ---------- report ----------
METRICS = ["ari_cause", "ari_scen", "nn_cause", "nn_scen"]
ORDER = ["raw", "oracle_scenario_mean", "A_remove_context", "A_null_shuffled",
         "B_keep_cause", "B_null_shuffled", "A_removed_part", "B_remainder"]


def summarise(rs, key_fn):
    groups = {}
    for r in rs:
        groups.setdefault(key_fn(r), []).append(r)
    return {g: {m: (np.mean([r[m] for r in v]), np.std([r[m] for r in v])) for m in METRICS}
            for g, v in groups.items()}


summ = summarise(rows, lambda r: r["method"])
# chance NN in a 24-record test set: 3 same-cause others, 11 same-scenario others out of 23
print(f"\nLeave-two-scenarios-out, 10 folds, test n=24, K_MAIN={K_MAIN}. mean ± sd over folds")
print(f"{'method':<24}" + "".join(f"{m:>16}" for m in METRICS))
for meth in ORDER:
    print(f"{meth:<24}" + "".join(f"{summ[meth][m][0]:>9.3f} ± {summ[meth][m][1]:.2f}" for m in METRICS))
print(f"{'chance':<24}{0:>9.3f}{'':7}{0:>9.3f}{'':7}{3/23:>9.3f}{'':7}{11/23:>9.3f}")

ssum = summarise(sweep, lambda r: (r["method"], r["k"]))
print("\nSweep: remove top-k within-cause PCs (mean over folds)")
print(f"{'k':>4}{'ARI cause':>12}{'null':>8}{'NN cause':>11}{'null':>8}{'ARI scen':>11}{'NN scen':>10}")
for k in K_SWEEP:
    a, n = ssum[("remove_context", k)], ssum[("remove_context_null", k)]
    print(f"{k:>4}{a['ari_cause'][0]:>12.3f}{n['ari_cause'][0]:>8.3f}{a['nn_cause'][0]:>11.3f}"
          f"{n['nn_cause'][0]:>8.3f}{a['ari_scen'][0]:>11.3f}{a['nn_scen'][0]:>10.3f}")

# ---------- plot: sweep over k, small multiples (cause ARI, NN same cause) ----------
BLUE, ORANGE, AQUA, GREY, INK, MUTED = "#2a78d6", "#eb6834", "#1baf7a", "#8a8984", "#0b0b0b", "#52514e"
fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
for ax, (m, title) in zip(axes, [("ari_cause", "k-means ARI vs cause"),
                                 ("nn_cause", "Nearest neighbour shares cause")]):
    ya = [ssum[("remove_context", k)][m][0] for k in K_SWEEP]
    yn = [ssum[("remove_context_null", k)][m][0] for k in K_SWEEP]
    ax.plot(K_SWEEP, ya, color=BLUE, lw=2, marker="o", ms=5, label="A: remove context (k PCs)")
    ax.plot(K_SWEEP, yn, color=GREY, lw=2, ls="--", marker="o", ms=4, label="A, shuffled-label null")
    refs = [("raw", GREY, ":"), ("oracle_scenario_mean", AQUA, "-"), ("B_keep_cause", ORANGE, "-")]
    names = {"raw": "raw", "oracle_scenario_mean": "oracle (exp 01, uses scenario)",
             "B_keep_cause": "B: keep cause (LDA)"}
    for meth, col, ls in refs:
        y = summ[meth][m][0]
        ax.axhline(y, color=col, lw=1.5, ls=ls, label=names[meth])
    if m == "nn_cause":
        ax.axhline(3 / 23, color=MUTED, lw=1, ls=(0, (1, 3)), label="chance")
    ax.axvline(K_MAIN, color="#d9d8d3", lw=1, zorder=0)
    ax.set_xscale("log", base=2)
    ax.set_xticks(K_SWEEP, [str(k) for k in K_SWEEP])
    ax.set_xlabel("context directions removed (k)", color=MUTED)
    ax.set_title(title, color=INK, fontsize=11, loc="left")
    ax.grid(axis="y", color="#ecebe7", lw=0.8)
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=MUTED)
h, l = axes[1].get_legend_handles_labels()
fig.legend(h, l, loc="lower center", ncol=3, frameon=False, fontsize=9, bbox_to_anchor=(0.5, -0.1))
fig.suptitle("Held-out scenarios (leave-two-out, mean of 10 folds)", x=0.01, ha="left", color=INK)
fig.tight_layout()
fig.savefig(HERE / "sweep_k.png", dpi=150, bbox_inches="tight")
print("\nsaved sweep_k.png")
