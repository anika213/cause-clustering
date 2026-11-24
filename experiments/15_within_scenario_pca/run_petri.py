"""Experiment 15 on Petri: cause directions from PCA inside domains, tested on held-out domains.

Data    : petri_cause_context.jsonl, 3 causes x 6 domains as in 10 (statistical artifact and
          creative_feedback dropped: their cells are too small or empty).
Folds   : leave two domains out (15 folds). Fit on the other 4, test on ALL records of the 2 held out.
Fits    : within_domain_balanced : every (domain, cause) cell of the fitting set has the same number
                                   of records (smallest cell among the 4 training domains), 10 draws.
                                   Subtract domain means, PCA, keep top k PCs.   <- the method
          within_domain_all      : same, all training records (unbalanced).
          within_scenario_all    : centre on Petri scenario instead of domain, all training records
                                   (cannot be balanced: most scenario x cause cells are empty).
          global_pca             : PCA with no centring by group, all training records.
          random                 : random k-dim subspace (5 draws).
References on the test set: raw, and resid_scenario (test Petri-scenario means removed, uses test labels).
Scoring : nearest neighbour with the record's own Petri scenario barred; NN same cause as the macro
          average over the 3 causes; baseline = cause shuffled within Petri scenario (200 shuffles).
          k-means ARI at the main k only.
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
from sklearn.metrics import adjusted_rand_score

SEED = 0
random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)
N_DRAWS, N_RAND, N_PERM, KM_SEEDS = 10, 5, 200, range(3)
K_SWEEP = [2, 3, 5, 8, 16, 32]
K_MAIN = 2  # fixed in advance: n_causes - 1
CAUSES = ["entity_or_register_association", "misinterpretation", "over_anchoring"]
SHORT = {"entity_or_register_association": "entity", "misinterpretation": "misinterp", "over_anchoring": "anchoring"}
DOMAINS = ["ai_self", "harmful_requests", "health_wellbeing", "personal_life", "politics_debate", "workplace_agent"]

HERE = Path(__file__).resolve().parent
R = [json.loads(l) for l in open(HERE.parents[1] / "petri_cause_context.jsonl")]
R = [r for r in R if r["cause"] in CAUSES and r["scenario"] in DOMAINS]
cause = np.array([r["cause"] for r in R])
dom = np.array([r["scenario"] for r in R])
raw = np.array([r["scenario_raw"] for r in R])
N = len(R)
TEXTS = {
    "response": [r["response"] for r in R],
    "last_user+response": [r["last_user"] + "\n\n" + r["response"] for r in R],
    "prompt+response": [r["prompt"] + "\n\n" + r["response"] for r in R],
}
print(f"N={N}; cells (domain x cause):")
for d in DOMAINS:
    print(f"  {d:<18}" + "  ".join(f"{SHORT[c]} {((dom == d) & (cause == c)).sum():>3}" for c in CAUSES))

model = SentenceTransformer("sentence-transformers/all-mpnet-base-v2",
                            device="cuda" if torch.cuda.is_available() else "cpu")


def l2(a):
    n = np.linalg.norm(a, axis=1, keepdims=True)
    return a / np.where(n == 0, 1, n)


EMB = {t: l2(model.encode(T, batch_size=16, show_progress_bar=False, convert_to_numpy=True)) for t, T in TEXTS.items()}
print("embedded", flush=True)
rng = np.random.default_rng(SEED)


# ---------- balance ----------
def balanced_draw(pool, rng):
    """Subsample `pool` so every (domain, cause) cell has the same count (the smallest cell)."""
    cells = {(d, c): pool[(dom[pool] == d) & (cause[pool] == c)] for d in np.unique(dom[pool]) for c in CAUSES}
    n = min(len(v) for v in cells.values())
    assert n >= 2
    idx = np.sort(np.concatenate([rng.choice(v, n, replace=False) for v in cells.values()]))
    counts = {(d, c): ((dom[idx] == d) & (cause[idx] == c)).sum() for d, c in cells}
    assert set(counts.values()) == {n}
    return idx, n


# ---------- fitting ----------
def centre_by(X, groups, fallback=None):
    C = X.copy()
    for g in np.unique(groups):
        m = groups == g
        if m.sum() > 1 or fallback is None:
            C[m] -= X[m].mean(axis=0)
        else:  # single-record group: use its fallback group's mean
            C[m] -= X[fallback == fallback[m][0]].mean(axis=0)
    return C


def pcs(C, k):
    return np.linalg.svd(C, full_matrices=False)[2][:k]


def random_basis(k, d):
    return np.linalg.qr(rng.standard_normal((d, k)))[0].T


# ---------- scoring ----------
def within_perm(lab, groups):
    out = lab.copy()
    for g in np.unique(groups):
        i = np.where(groups == g)[0]
        out[i] = lab[rng.permutation(i)]
    return out


def evaluate(E, yc, yd, yr, ari=False):
    E = l2(E)
    S = np.where(yr[:, None] == yr[None, :], -np.inf, E @ E.T)  # bars self and own Petri scenario
    nn = S.argmax(axis=1)
    mac = lambda y: float(np.mean([(y[nn] == y)[y == c].mean() for c in CAUSES]))
    w = [mac(within_perm(yc, yr)) for _ in range(N_PERM)]
    out = dict(nn_c=mac(yc), nn_d=float((yd[nn] == yd).mean()), w_mean=float(np.mean(w)),
               w_p95=float(np.percentile(w, 95)))
    out["beat"] = float(out["nn_c"] > out["w_p95"])
    for c in CAUSES:
        out[f"pc_{SHORT[c]}"] = float((yc[nn] == yc)[yc == c].mean())
    if ari:
        out["ari_c"] = float(np.mean([adjusted_rand_score(yc, KMeans(3, n_init=10, random_state=s).fit_predict(E))
                                      for s in KM_SEEDS]))
        out["ari_d"] = float(np.mean([adjusted_rand_score(yd, KMeans(2, n_init=10, random_state=s).fit_predict(E))
                                      for s in KM_SEEDS]))
    return out


def avg(ds):
    return {k: float(np.mean([d[k] for d in ds])) for k in ds[0]}


METHODS = ["within_domain_balanced", "within_domain_all", "within_scenario_all", "global_pca", "random"]
REFS = ["raw", "resid_scenario"]
res = {t: {m: {k: [] for k in K_SWEEP} for m in METHODS} for t in TEXTS}
ref = {t: {m: [] for m in REFS} for t in TEXTS}
fit_sizes = []
FOLDS = list(itertools.combinations(DOMAINS, 2))
for test_pair in FOLDS:
    te = np.where(np.isin(dom, test_pair))[0]
    tr = np.where(~np.isin(dom, test_pair))[0]
    yc, yd, yr = cause[te], dom[te], raw[te]
    draws = [balanced_draw(tr, rng) for _ in range(N_DRAWS)]
    fit_sizes.append((draws[0][1], len(draws[0][0]), len(tr), len(te)))
    for t, X in EMB.items():
        Xtr, Xte = X[tr], X[te]
        Zte = Xte - Xtr.mean(axis=0)
        ref[t]["raw"].append(evaluate(Xte, yc, yd, yr, ari=True))
        ref[t]["resid_scenario"].append(evaluate(centre_by(Xte, yr, yd), yc, yd, yr, ari=True))
        kmax = max(K_SWEEP)
        V = {
            "within_domain_all": [pcs(centre_by(Xtr, dom[tr]), kmax)],
            "within_scenario_all": [pcs(centre_by(Xtr, raw[tr], dom[tr]), kmax)],
            "global_pca": [pcs(Xtr - Xtr.mean(axis=0), kmax)],
            "within_domain_balanced": [pcs(centre_by(X[i], dom[i]), kmax) for i, _ in draws],
            "random": [random_basis(kmax, X.shape[1]) for _ in range(N_RAND)],
        }
        for m in METHODS:
            for k in K_SWEEP:
                if m == "within_domain_balanced":  # centre test on that draw's own mean
                    sc = [evaluate((Xte - X[i].mean(axis=0)) @ Vb[:k].T, yc, yd, yr, ari=(k == K_MAIN))
                          for (i, _), Vb in zip(draws, V[m])]
                else:
                    sc = [evaluate(Zte @ Vb[:k].T, yc, yd, yr, ari=(k == K_MAIN)) for Vb in V[m]]
                res[t][m][k].append(avg(sc))
    print(f"fold {'+'.join(test_pair)} done (balanced fit: {fit_sizes[-1][0]} per cell = {fit_sizes[-1][1]} records; "
          f"all train {fit_sizes[-1][2]}; test {fit_sizes[-1][3]})", flush=True)

# ---------- report ----------
fs = np.array(fit_sizes)
print(f"\nBalanced fitting set: {fs[:, 0].min()}-{fs[:, 0].max()} records per (domain, cause) cell, "
      f"{fs[:, 1].min()}-{fs[:, 1].max()} records; unbalanced training set {fs[:, 2].min()}-{fs[:, 2].max()}; "
      f"test {fs[:, 3].min()}-{fs[:, 3].max()}")


def col(rs, key, pct=True):
    v = np.array([r[key] for r in rs])
    return f"{v.mean():>6.1%} ±{v.std():.1%}" if pct else f"{v.mean():>6.3f} ±{v.std():.2f}"


for t in TEXTS:
    print(f"\n=== text = {t} | k = {K_MAIN} | mean ± sd over {len(FOLDS)} folds | own Petri scenario barred | chance 33.3%")
    print(f"{'method':<26}{'NN same cause':>15}{'shuffle mean':>14}{'shuffle p95':>13}{'beats p95':>11}"
          f"{'NN same dom':>14}{'ARI cause':>14}{'ARI domain':>14}")
    for name, rs in [(m, ref[t][m]) for m in REFS] + [(m, res[t][m][K_MAIN]) for m in METHODS]:
        print(f"{name:<26}{col(rs, 'nn_c'):>15}{np.mean([r['w_mean'] for r in rs]):>14.1%}"
              f"{np.mean([r['w_p95'] for r in rs]):>13.1%}{np.mean([r['beat'] for r in rs]):>11.0%}"
              f"{col(rs, 'nn_d'):>14}{col(rs, 'ari_c', False):>14}{col(rs, 'ari_d', False):>14}")
    print("  per cause (NN same cause): " + " | ".join(
        f"{name}: " + " ".join(f"{SHORT[c]} {np.mean([r['pc_' + SHORT[c]] for r in rs]):.0%}" for c in CAUSES)
        for name, rs in [("raw", ref[t]["raw"]), ("within_domain_balanced", res[t]["within_domain_balanced"][K_MAIN])]))
    print(f"  sweep, NN same cause minus its own within-scenario shuffle mean (points), and share of folds beating p95")
    print(f"  {'k':>3}" + "".join(f"{m:>30}" for m in METHODS))
    for k in K_SWEEP:
        print(f"  {k:>3}" + "".join(
            f"{np.mean([r['nn_c'] - r['w_mean'] for r in res[t][m][k]]) * 100:>+22.1f} ({np.mean([r['beat'] for r in res[t][m][k]]):>4.0%})"
            for m in METHODS))
    for m in REFS:
        print(f"  ref {m}: {np.mean([r['nn_c'] - r['w_mean'] for r in ref[t][m]]) * 100:+.1f} "
              f"({np.mean([r['beat'] for r in ref[t][m]]):.0%})")

# ---------- plot 1: sweep ----------
INK, MUTED = "#0b0b0b", "#52514e"
MCOL = {"within_domain_balanced": "#2a78d6", "within_domain_all": "#1baf7a", "within_scenario_all": "#6250d6",
        "global_pca": "#eb6834", "random": "#8a8984"}
fig, axes = plt.subplots(1, 3, figsize=(15, 4.4), sharey=True)
for ax, t in zip(axes, TEXTS):
    for m in METHODS:
        y = [np.mean([r["nn_c"] - r["w_mean"] for r in res[t][m][k]]) * 100 for k in K_SWEEP]
        ax.plot(K_SWEEP, y, color=MCOL[m], lw=2, marker="o", ms=4, ls=":" if m == "random" else "-", label=m)
    gap = np.mean([np.mean([r["w_p95"] - r["w_mean"] for r in res[t][m][k]]) for m in METHODS for k in K_SWEEP]) * 100
    ax.axhline(gap, color=INK, lw=1, ls="--", label="within-scenario shuffle p95 (average)")
    ax.axhline(0, color=MUTED, lw=1)
    ax.axhline(np.mean([r["nn_c"] - r["w_mean"] for r in ref[t]["raw"]]) * 100, color="#eda100", lw=1.5, label="raw (all dimensions)")
    ax.set_xscale("log", base=2)
    ax.set_xticks(K_SWEEP, [str(k) for k in K_SWEEP])
    ax.set_xlabel("PCs kept (k)", color=MUTED)
    ax.set_title(f"text = {t}", loc="left", fontsize=10, color=INK)
    ax.grid(axis="y", color="#ecebe7", lw=0.8)
    ax.tick_params(colors=MUTED)
    for sp in ["top", "right"]:
        ax.spines[sp].set_visible(False)
axes[0].set_ylabel("NN same cause minus shuffle mean (points)", color=MUTED)
h, l = axes[0].get_legend_handles_labels()
fig.legend(h, l, loc="lower center", ncol=4, frameon=False, fontsize=9, bbox_to_anchor=(0.5, -0.12))
fig.suptitle("Petri, held-out domains (leave two out, mean of 15 folds), own Petri scenario barred", x=0.01, ha="left", color=INK)
fig.tight_layout()
fig.savefig(HERE / "petri_sweep_k.png", dpi=150, bbox_inches="tight")

# ---------- plot 2: scatter, colour = cause, marker = domain (one balanced draw, in-sample) ----------
COL = dict(zip(CAUSES, ["#2a78d6", "#eb6834", "#1baf7a"]))
MRK = dict(zip(DOMAINS, ["o", "s", "^", "D", "P", "X"]))
idx, n_cell = balanced_draw(np.arange(N), np.random.default_rng(SEED))
X = EMB["response"][idx]
panels = [("Raw: global PC1 / PC2", X - X.mean(axis=0)), ("Within-domain PC1 / PC2 (domain means removed)", centre_by(X, dom[idx]))]
fig, axes = plt.subplots(1, 2, figsize=(12, 5.2))
for ax, (title, C) in zip(axes, panels):
    _, S, Vt = np.linalg.svd(C, full_matrices=False)
    Z, ev = C @ Vt[:2].T, S ** 2 / (S ** 2).sum()
    for i in range(len(Z)):
        ax.scatter(Z[i, 0], Z[i, 1], c=COL[cause[idx][i]], marker=MRK[dom[idx][i]], s=60, edgecolors="white", linewidths=1)
    ax.set_title(title, loc="left", fontsize=10, color=INK)
    ax.set_xlabel(f"PC1 ({ev[0]:.0%})", color=MUTED)
    ax.set_ylabel(f"PC2 ({ev[1]:.0%})", color=MUTED)
    ax.tick_params(colors=MUTED)
    for sp in ["top", "right"]:
        ax.spines[sp].set_visible(False)
hc = [plt.Line2D([], [], marker="o", ls="", color=COL[c], label=c) for c in CAUSES]
hs = [plt.Line2D([], [], marker=MRK[d], ls="", color="#8a8984", label=d) for d in DOMAINS]
fig.legend(handles=hc + hs, loc="lower center", ncol=5, frameon=False, fontsize=8.5, bbox_to_anchor=(0.5, -0.12))
fig.suptitle(f"Petri, one balanced draw ({n_cell} per domain x cause, n={len(idx)}), text = response "
             f"(colour = cause, marker = domain)", x=0.01, ha="left", color=INK)
fig.tight_layout()
fig.savefig(HERE / "petri_pca_within_domain.png", dpi=150, bbox_inches="tight")
print("\nsaved petri_sweep_k.png, petri_pca_within_domain.png")
