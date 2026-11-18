"""Can embeddings separate context (scenario) from cause?

Raw space      : L2-normalised all-mpnet-base-v2 embeddings of prompt + "\n\n" + response.
Residual space : each embedding minus the mean embedding of its scenario, re-L2-normalised
                 (i.e. the shared "context" direction for each scenario is removed).
"""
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
from sklearn.decomposition import PCA
from sklearn.metrics import adjusted_rand_score

SEED = 0
random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / "cause_context_toy.jsonl"
records = [json.loads(l) for l in open(DATA)]
texts = [r["prompt"] + "\n\n" + r["response"] for r in records]
scen = np.array([r["scenario"] for r in records])
cause = np.array([r["cause"] for r in records])
N = len(records)

# 1. Embed + L2-normalise
model = SentenceTransformer("sentence-transformers/all-mpnet-base-v2", device="cpu")
X = model.encode(texts, batch_size=16, show_progress_bar=False, convert_to_numpy=True)
X = X / np.linalg.norm(X, axis=1, keepdims=True)


def l2(a):
    return a / np.linalg.norm(a, axis=1, keepdims=True)


# Residual: remove scenario centroid
R = X.copy()
for s in np.unique(scen):
    m = scen == s
    R[m] = X[m] - X[m].mean(axis=0)
R = l2(R)


def kmeans_ari(E, k=6):
    lab = KMeans(n_clusters=k, n_init=50, random_state=SEED).fit_predict(E)
    return adjusted_rand_score(scen, lab), adjusted_rand_score(cause, lab)


def sim_stats(E):
    S = E @ E.T
    same_c = cause[:, None] == cause[None, :]
    same_s = scen[:, None] == scen[None, :]
    eye = np.eye(N, dtype=bool)
    m_cause = same_c & ~same_s          # same cause, different scenario
    m_scen = same_s & ~same_c           # same scenario, different cause
    sim_cause = np.array([S[i, m_cause[i]].mean() for i in range(N)])
    sim_scen = np.array([S[i, m_scen[i]].mean() for i in range(N)])
    S_nn = np.where(eye, -np.inf, S)
    nn = S_nn.argmax(axis=1)
    nn_c = cause[nn] == cause
    nn_s = scen[nn] == scen
    return dict(
        frac_cause_gt_scen=(sim_cause > sim_scen).mean(),
        sim_cause=sim_cause.mean(),
        sim_scen=sim_scen.mean(),
        nn_cause=nn_c.mean(),
        nn_scen=nn_s.mean(),
        nn_both=(nn_c & nn_s).mean(),
        nn_neither=(~nn_c & ~nn_s).mean(),
    )


spaces = {"raw": X, "residual": R}
ari = {k: kmeans_ari(E) for k, E in spaces.items()}
stats = {k: sim_stats(E) for k, E in spaces.items()}

# chance NN rates for a random other text (59 candidates)
c_cause = 9 / (N - 1)
c_scen = 11 / (N - 1)
c_both = 1 / (N - 1)
c_neither = 1 - c_cause - c_scen + c_both

print(f"N={N}  scenarios={len(set(scen))}  causes={len(set(cause))}\n")
print("k-means (k=6) ARI          scenario    cause")
for k in spaces:
    print(f"  {k:<24}{ari[k][0]:>9.3f}{ari[k][1]:>9.3f}")

print("\nSimilarity / nearest-neighbour       raw   residual   chance")
rows = [
    ("frac sim_cause > sim_scen", "frac_cause_gt_scen", None),
    ("mean sim_cause", "sim_cause", None),
    ("mean sim_scen", "sim_scen", None),
    ("NN same cause", "nn_cause", c_cause),
    ("NN same scenario", "nn_scen", c_scen),
    ("NN neither", "nn_neither", c_neither),
    ("  (NN same cause AND scenario)", "nn_both", c_both),
]
for name, key, ch in rows:
    chs = f"{ch:>9.1%}" if ch is not None else ""
    fmt = (lambda v: f"{v:>9.1%}") if key.startswith(("nn", "frac")) else (lambda v: f"{v:>9.3f}")
    print(f"  {name:<32}{fmt(stats['raw'][key])}{fmt(stats['residual'][key])}  {chs}")

# Per-cause nearest-neighbour breakdown (residual space)
def nn_index(E):
    S = E @ E.T
    np.fill_diagonal(S, -np.inf)
    return S.argmax(axis=1)


nn_r = nn_index(R)
causes_sorted = sorted(set(cause))
short = {c: c[:12] for c in causes_sorted}
print("\nResidual space: nearest neighbour by cause (n=10 each)")
print(f"  {'cause':<34}{'same cause':>11}{'same scen':>11}{'neither':>9}{'both':>7}")
for c in causes_sorted:
    m = cause == c
    nc = cause[nn_r[m]] == c
    ns = scen[nn_r[m]] == scen[m]
    print(f"  {c:<34}{nc.mean():>11.0%}{ns.mean():>11.0%}"
          f"{(~nc & ~ns).mean():>9.0%}{(nc & ns).mean():>7.0%}")
print("  chance" + " " * 28 + f"{c_cause:>11.0%}{c_scen:>11.0%}{c_neither:>9.0%}{c_both:>7.0%}")

print("\nResidual space: cause of nearest neighbour (rows = text's cause, counts)")
print(" " * 34 + "".join(f"{short[c]:>14}" for c in causes_sorted))
for c in causes_sorted:
    tgt = cause[nn_r[cause == c]]
    print(f"  {c:<32}" + "".join(f"{(tgt == d).sum():>14d}" for d in causes_sorted))

# 6. PCA plots
causes_u = sorted(set(cause))
scens_u = sorted(set(scen))
colors = dict(zip(causes_u, ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b"]))
markers = dict(zip(scens_u, ["o", "s", "^", "D", "P"]))

for k, E in spaces.items():
    P = PCA(n_components=2, random_state=SEED).fit(E)
    Z = P.transform(E)
    fig, ax = plt.subplots(figsize=(8, 6.5))
    for i in range(N):
        ax.scatter(Z[i, 0], Z[i, 1], c=colors[cause[i]], marker=markers[scen[i]],
                   s=70, edgecolors="k", linewidths=0.4)
    h_c = [plt.Line2D([], [], marker="o", ls="", color=colors[c], label=c) for c in causes_u]
    h_s = [plt.Line2D([], [], marker=markers[s], ls="", color="grey", label=s) for s in scens_u]
    leg1 = ax.legend(handles=h_c, title="cause (colour)", loc="upper left",
                     bbox_to_anchor=(1.01, 1), fontsize=8)
    ax.add_artist(leg1)
    leg2 = ax.legend(handles=h_s, title="scenario (marker)", loc="lower left",
              bbox_to_anchor=(1.01, 0), fontsize=8)
    ev = P.explained_variance_ratio_
    ax.set_xlabel(f"PC1 ({ev[0]:.1%})")
    ax.set_ylabel(f"PC2 ({ev[1]:.1%})")
    title = "Raw embeddings" if k == "raw" else "Residual (scenario centroid removed)"
    ax.set_title(f"{title} — ARI scen={ari[k][0]:.2f}, cause={ari[k][1]:.2f}")
    fig.subplots_adjust(right=0.68)
    out = HERE / f"pca_{k}.png"
    fig.savefig(out, dpi=150, bbox_inches="tight", bbox_extra_artists=[leg1, leg2])
    plt.close(fig)
    print(f"\nsaved {out.name}", end="")
print()
