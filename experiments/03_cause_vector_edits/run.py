"""Edit the original embeddings with cause vectors, then cluster.

Every method produces an edited, L2-normalised 768-d embedding per text, which is
clustered with k-means (k=6) and scored against cause and scenario labels.

  raw                 original embedding
  minus_scenario      x - mean(x's scenario)                                   [exp 01]
  proj_cause_leaky    x projected onto span{v_c}, v_c built from ALL texts      (ceiling: labels leak)
  proj_cause_loso     x projected onto span{v_c}, v_c built from the other 4 scenarios
  minus_scen+proj_loso (x - mean(x's scenario)) projected as in proj_cause_loso

v_c = mean residual (x - scenario mean) of the texts with cause c   [exp 02]
"""
import json
import os
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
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
np.random.seed(SEED)
torch.manual_seed(SEED)

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / "cause_context_toy.jsonl"
records = [json.loads(l) for l in open(DATA)]
texts = [r["prompt"] + "\n\n" + r["response"] for r in records]
ids = np.array([r["id"] for r in records])
scen = np.array([r["scenario"] for r in records])
cause = np.array([r["cause"] for r in records])
C, S = sorted(set(cause)), sorted(set(scen))
N = len(records)

model = SentenceTransformer("sentence-transformers/all-mpnet-base-v2", device="cpu")
X = model.encode(texts, batch_size=16, show_progress_bar=False, convert_to_numpy=True)


def unit(A):
    return A / np.linalg.norm(A, axis=-1, keepdims=True)


X = unit(X)
mu = {s: X[scen == s].mean(0) for s in S}
U = np.stack([X[i] - mu[scen[i]] for i in range(N)])          # scenario-mean residuals


def cause_vectors(mask):
    """v_c from the residuals of the texts in `mask` (one row per cause)."""
    return np.stack([U[mask & (cause == c)].mean(0) for c in C])


def projector(V):
    """Orthogonal projector onto span of the rows of V."""
    Q, sv, _ = np.linalg.svd(V.T, full_matrices=False)
    Q = Q[:, sv > 1e-8 * sv[0]]                                 # rank 5: the v_c sum to ~0
    return Q @ Q.T


def proj_loso(E):
    """Project each scenario's texts with cause vectors built from the other scenarios."""
    out = np.empty_like(E)
    for s in S:
        m = scen == s
        out[m] = E[m] @ projector(cause_vectors(scen != s))
    return out


V_all = cause_vectors(np.ones(N, bool))
methods = {
    "raw": X,
    "minus_scenario": U,
    "proj_cause_leaky": X @ projector(V_all),
    "proj_cause_loso": proj_loso(X),
    "minus_scen+proj_loso": proj_loso(U),
}
methods = {k: unit(E) for k, E in methods.items()}
notes = {
    "raw": "",
    "minus_scenario": "scenario labels",
    "proj_cause_leaky": "all cause labels (ceiling)",
    "proj_cause_loso": "cause labels of other scenarios",
    "minus_scen+proj_loso": "scenario + other-scenario cause labels",
}


def evaluate(E, n_seeds=10):
    ari_c, ari_s, labs = [], [], []
    for sd in range(n_seeds):
        lab = KMeans(n_clusters=6, n_init=20, random_state=sd).fit_predict(E)
        ari_c.append(adjusted_rand_score(cause, lab))
        ari_s.append(adjusted_rand_score(scen, lab))
        labs.append(lab)
    Sim = E @ E.T
    np.fill_diagonal(Sim, -np.inf)
    nn = Sim.argmax(1)
    # purity: fraction of texts whose cluster's majority cause is their own (seed 0)
    lab0 = labs[0]
    purity = sum(max((cause[lab0 == k] == c).sum() for c in C) for k in set(lab0)) / N
    return dict(ari_c=np.mean(ari_c), ari_c_sd=np.std(ari_c), ari_s=np.mean(ari_s),
                purity=purity, nn_c=(cause[nn] == cause).mean(), nn_s=(scen[nn] == scen).mean(),
                labels=lab0)


res = {k: evaluate(E) for k, E in methods.items()}

print("k-means k=6 on edited embeddings (ARI mean ± sd over 10 seeds; purity & NN on seed 0)\n")
print(f"{'method':<22}{'ARI cause':>14}{'ARI scen':>10}{'purity':>8}{'NN cause':>10}{'NN scen':>9}   labels used")
for k, r in res.items():
    print(f"{k:<22}{r['ari_c']:>8.3f} ±{r['ari_c_sd']:.2f}{r['ari_s']:>10.3f}{r['purity']:>8.0%}"
          f"{r['nn_c']:>10.0%}{r['nn_s']:>9.0%}   {notes[k]}")
print(f"{'chance':<22}{0:>8.3f}{'':>6}{0:>10.3f}{'':>8}{9 / 59:>10.0%}{11 / 59:>9.0%}")


def contingency(name):
    lab = res[name]["labels"]
    order = sorted(set(lab), key=lambda k: C.index(max(C, key=lambda c: (cause[lab == k] == c).sum())))
    print(f"\nClusters for {name} (rows = cluster, cols = true cause; seed 0)")
    print(" " * 10 + "".join(f"{c[:10]:>12}" for c in C) + "   scenarios in cluster")
    for k in order:
        m = lab == k
        sc = ", ".join(f"{s[:4]}:{(scen[m] == s).sum()}" for s in S if (scen[m] == s).any())
        print(f"  cl {k:<5}" + "".join(f"{(cause[m] == c).sum():>12d}" for c in C) + f"   {sc}")


for name in ["raw", "minus_scenario", "proj_cause_loso", "minus_scen+proj_loso"]:
    contingency(name)

# where do the honest-best clusters go wrong? list misassigned ids
best = "minus_scen+proj_loso"
lab = res[best]["labels"]
maj = {k: max(C, key=lambda c: (cause[lab == k] == c).sum()) for k in set(lab)}
wrong = [(ids[i], cause[i], maj[lab[i]]) for i in range(N) if maj[lab[i]] != cause[i]]
print(f"\n{best}: {len(wrong)} texts sit in a cluster whose majority cause differs")
for i, c, m in wrong:
    print(f"  {i:<24}{c:<34}-> {m}")

# PCA panels
colors = dict(zip(C, ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b"]))
markers = dict(zip(S, ["o", "s", "^", "D", "P"]))
panels = ["raw", "minus_scenario", "proj_cause_loso", "minus_scen+proj_loso"]
fig, axes = plt.subplots(2, 2, figsize=(12, 10))
for ax, name in zip(axes.ravel(), panels):
    Z = PCA(n_components=2, random_state=SEED).fit_transform(methods[name])
    for i in range(N):
        ax.scatter(Z[i, 0], Z[i, 1], c=colors[cause[i]], marker=markers[scen[i]],
                   s=55, edgecolors="k", linewidths=0.4)
    r = res[name]
    ax.set_title(f"{name}\nARI cause={r['ari_c']:.2f}, scenario={r['ari_s']:.2f}", fontsize=10)
    ax.set_xticks([]); ax.set_yticks([])
h_c = [plt.Line2D([], [], marker="o", ls="", color=colors[c], label=c) for c in C]
h_s = [plt.Line2D([], [], marker=markers[s], ls="", color="grey", label=s) for s in S]
fig.legend(handles=h_c + h_s, loc="center left", bbox_to_anchor=(0.81, 0.5), fontsize=8, title="colour = cause, marker = scenario")
fig.subplots_adjust(right=0.8)
fig.savefig(HERE / "pca_edits.png", dpi=140, bbox_inches="tight")
print("\nsaved pca_edits.png")
