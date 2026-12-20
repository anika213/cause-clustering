"""LEACE and contrastive PCA (cPCA) on the toy set: do they make records cluster by cause?

LEACE (Belrose et al. 2023) erases a labelled concept Z (here: scenario, one-hot) from X:
    r(x) = x - W^+ P W (x - mu),   W = Sigma_XX^(-1/2),   P = projector onto colspace(W Sigma_XZ)
After the edit cov(r(X), Z) = 0, so no linear probe can read Z, and r is the smallest such edit.
We shrink the covariance, Sigma_g = (1 - g) Sigma + g (tr Sigma / d) I, because n < d:
    g = 0 (pseudo-inverse) is, on the fitted records, exactly scenario-mean subtraction (01);
    g = 1 is an orthogonal projection that removes the span of the scenario means.

cPCA (Abid et al. 2018) keeps the top-k eigenvectors of  C_fg - alpha * C_bg.
  scenario background:  C_fg = total covariance, C_bg = between-scenario covariance, so
      C_fg - alpha C_bg = C_within + (1 - alpha) C_between.
      alpha = 0 is plain PCA, alpha = 1 is 15's within-scenario PCA, alpha > 1 penalises scenario directions.
  prompt background (no labels at all):  C_fg = covariance of prompt + response embeddings,
      C_bg = covariance of prompt-only embeddings.

Two evaluations:
  1. Transductive: fit on all 60 records with their scenario labels (the setting of 01). No cause labels.
  2. Held-out: leave two scenarios out (as 05 / 15). Fit on 3 scenarios, apply to the 2 unseen ones.
Cause labels are used only for scoring, plus a cause probe that is held out by scenario with a shuffled null.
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
from sklearn.covariance import LedoitWolf
from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import adjusted_rand_score
from sklearn.model_selection import StratifiedKFold

SEED = 0
random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)
KM_SEEDS = range(10)
N_NULL = 10
K_MAIN = 5                       # fixed in advance: n_causes - 1 (as 15)
K_SWEEP = [2, 3, 5, 8, 12, 16, 24]   # k = 1 is degenerate after L2 normalisation (every point is +1 or -1)
GAMMAS = [0.0, 0.001, 0.01, 0.1, 0.5, 1.0]   # LEACE covariance shrinkage
ALPHAS_SCEN = [0.0, 0.5, 1.0, 2.0, 5.0, 20.0]
ALPHAS_PROMPT = [0.0, 0.5, 1.0, 2.0, 5.0]

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / "cause_context_toy.jsonl"
records = [json.loads(l) for l in open(DATA)]
scen = np.array([r["scenario"] for r in records])
cause = np.array([r["cause"] for r in records])
SCENS, CAUSES = sorted(set(scen)), sorted(set(cause))
N_CAUSE = len(CAUSES)

device = "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"
model = SentenceTransformer("BAAI/bge-m3", device=device)
enc = lambda t: model.encode(t, batch_size=8, show_progress_bar=False, convert_to_numpy=True,
                             normalize_embeddings=True).astype(np.float64)
X = enc([r["prompt"] + "\n\n" + r["response"] for r in records])   # the records
XP = enc([r["prompt"] for r in records])                           # prompt only: cPCA background
print(f"embedded {len(X)} records with bge-m3 on {device}, dim {X.shape[1]}", flush=True)
rng = np.random.default_rng(SEED)
D = X.shape[1]


def l2(a):
    n = np.linalg.norm(a, axis=1, keepdims=True)
    return a / np.where(n == 0, 1, n)


def onehot(labels):
    u = np.unique(labels)
    return (labels[:, None] == u[None, :]).astype(float)


def centre_by(Xa, groups):
    C = Xa.copy()
    for g in np.unique(groups):
        m = groups == g
        C[m] -= Xa[m].mean(axis=0)
    return C


def random_basis(k):
    Q, _ = np.linalg.qr(rng.standard_normal((D, k)))
    return Q.T


# ---------- LEACE ----------
def leace_fit(Xa, labels, gamma):
    """Return (mu, A) with r(x) = x - (x - mu) @ A.T.  gamma = covariance shrinkage toward isotropic."""
    n = len(Xa)
    mu = Xa.mean(axis=0)
    Xc = Xa - mu
    Z = onehot(labels)
    Zc = Z - Z.mean(axis=0)
    # eigen-decomposition of the covariance through the SVD of the data (rank <= n - 1)
    _, S, Vt = np.linalg.svd(Xc, full_matrices=False)
    keep = S > S.max() * 1e-8
    S, Vt = S[keep], Vt[keep]
    lam = S ** 2 / n                                   # nonzero eigenvalues of Sigma
    iso = lam.sum() / D                                # tr(Sigma) / d
    sxz = Xc.T @ Zc / n                                # Sigma_XZ, d x k
    if gamma == 0:                                     # pseudo-inverse whitening, inside the data span only
        w_in, w_out = lam ** -0.5, 0.0
        wi_in, wi_out = lam ** 0.5, 0.0
    else:
        e_in, e_out = (1 - gamma) * lam + gamma * iso, gamma * iso
        w_in, w_out = e_in ** -0.5, e_out ** -0.5
        wi_in, wi_out = e_in ** 0.5, e_out ** 0.5

    def apply(M, a_in, a_out):                         # (V diag(a_in) V^T + a_out (I - V V^T)) M
        c = Vt @ M
        return Vt.T @ (c * a_in[:, None]) + a_out * (M - Vt.T @ c)

    WS = apply(sxz, w_in, w_out)                       # W Sigma_XZ
    U, s, _ = np.linalg.svd(WS, full_matrices=False)
    U = U[:, s > s.max() * 1e-8]                       # orthonormal basis of colspace(W Sigma_XZ): P = U U^T
    A = apply(U, wi_in, wi_out) @ apply(U, w_in, w_out).T   # W^+ P W
    return mu, A


def leace_apply(Xa, mu, A):
    """Erased embeddings, centred on the fitting mean (so cosine is not dominated by mu)."""
    Xc = Xa - mu
    return Xc - Xc @ A.T


def lw_gamma(Xa):
    return float(LedoitWolf().fit(Xa).shrinkage_)


# ---------- cPCA ----------
def cov(Xa):
    Xc = Xa - Xa.mean(axis=0)
    return Xc.T @ Xc / len(Xa)


def between_cov(Xa, groups):
    mu = Xa.mean(axis=0)
    C = np.zeros((D, D))
    for g in np.unique(groups):
        m = groups == g
        dlt = Xa[m].mean(axis=0) - mu
        C += m.mean() * np.outer(dlt, dlt)
    return C


def cpca_dirs(C_fg, C_bg, alpha, k):
    """Top-k eigenvectors of C_fg - alpha C_bg (rows), and all eigenvalues in descending order."""
    w, V = np.linalg.eigh(C_fg - alpha * C_bg)
    order = np.argsort(w)[::-1]
    return V[:, order[:k]].T, w[order]


# ---------- metrics ----------
def km_ari(E, labels, k):
    return float(np.mean([adjusted_rand_score(labels, KMeans(n_clusters=k, n_init=10, random_state=s).fit_predict(E))
                          for s in KM_SEEDS]))


def score(E, yc, ys):
    E = l2(E)
    S = E @ E.T
    np.fill_diagonal(S, -np.inf)
    nn = S.argmax(axis=1)
    return dict(ari_cause=km_ari(E, yc, len(set(yc))), ari_scen=km_ari(E, ys, len(set(ys))),
                nn_cause=float((yc[nn] == yc).mean()), nn_scen=float((ys[nn] == ys).mean()))


def probe():
    return LogisticRegression(C=10.0, max_iter=3000)


def scen_probe_cv(E, ys):
    """Linear scenario probe, 5-fold over records. The edit was fitted on all records (erasure check)."""
    E = E / E.std()
    acc = []
    for tr, te in StratifiedKFold(5, shuffle=True, random_state=SEED).split(E, ys):
        acc.append(probe().fit(E[tr], ys[tr]).score(E[te], ys[te]))
    return float(np.mean(acc))


def cause_probe_loso(E, yc, ys, n_shuffle=20):
    """Linear cause probe, trained on 4 scenarios and tested on the 5th. Null: cause shuffled within scenario."""
    E = E / E.std()

    def run(y_train):
        hit = 0
        for s in np.unique(ys):
            te = ys == s
            hit += (probe().fit(E[~te], y_train[~te]).predict(E[te]) == yc[te]).sum()
        return hit / len(yc)

    null = []
    for _ in range(n_shuffle):
        ysh = yc.copy()
        for s in np.unique(ys):
            m = np.flatnonzero(ys == s)
            ysh[m] = yc[rng.permutation(m)]
        null.append(run(ysh))
    return float(run(yc)), float(np.mean(null)), float(np.percentile(null, 95))


METRICS = ["ari_cause", "ari_scen", "nn_cause", "nn_scen"]


def mean_dict(ds):
    return {k: float(np.mean([d[k] for d in ds])) for k in ds[0]}


# ====================== 1. transductive: all 60, scenario labels known ======================
print("\n1. TRANSDUCTIVE: fit on all 60 records with scenario labels (no cause labels). k-means ARI = mean of 10 seeds")
mu_all = X.mean(axis=0)
Xc_all = X - mu_all
R01 = centre_by(X, scen)
g_lw = lw_gamma(X)
print(f"Ledoit-Wolf shrinkage on all 60: gamma = {g_lw:.3f}")

mu0, A0 = leace_fit(X, scen, 0.0)
L0 = leace_apply(X, mu0, A0)
print(f"check: LEACE gamma=0 vs scenario-mean subtraction, max |difference| = {np.abs(L0 - R01).max():.2e}")
for g in GAMMAS + [g_lw]:
    mu_g, A_g = leace_fit(X, scen, g)
    E = leace_apply(X, mu_g, A_g)
    xz = np.abs((E - E.mean(0)).T @ (onehot(scen) - onehot(scen).mean(0)) / len(E)).max()
    print(f"  gamma={g:<6.3g} rank erased {np.linalg.matrix_rank(A_g)}, max |cov(r(X), Z)| = {xz:.1e}, "
          f"mean edit size |x - r(x)| = {np.linalg.norm(Xc_all - E, axis=1).mean():.3f}")

C_tot, C_btw = cov(X), between_cov(X, scen)
C_fg_p, C_bg_p = cov(X), cov(XP)
trans = {}  # name -> embedding matrix


def add_trans(name, E):
    trans[name] = E


add_trans("raw", X)
add_trans("minus_scenario_mean (01)", R01)
for g in GAMMAS:
    add_trans(f"LEACE g={g:g}", leace_apply(X, *leace_fit(X, scen, g)))
add_trans(f"LEACE g=LW ({g_lw:.2f})", leace_apply(X, *leace_fit(X, scen, g_lw)))
for a in ALPHAS_SCEN:
    add_trans(f"cPCA scenario-bg a={a:g}", Xc_all @ cpca_dirs(C_tot, C_btw, a, K_MAIN)[0].T)
for a in ALPHAS_PROMPT:
    add_trans(f"cPCA prompt-bg a={a:g}", Xc_all @ cpca_dirs(C_fg_p, C_bg_p, a, K_MAIN)[0].T)

trans_res = {}
print(f"\n{'method':<28}{'ARI cause':>10}{'ARI scen':>10}{'NN cause':>10}{'NN scen':>9}{'scen probe':>12}"
      f"{'cause probe (null mean / p95)':>32}")
for name, E in trans.items():
    r = score(E, cause, scen)
    r["scen_probe"] = scen_probe_cv(E, scen)
    r["cause_probe"], r["cp_null"], r["cp_p95"] = cause_probe_loso(E, cause, scen)
    trans_res[name] = r
    print(f"{name:<28}{r['ari_cause']:>10.3f}{r['ari_scen']:>10.3f}{r['nn_cause']:>10.1%}{r['nn_scen']:>9.1%}"
          f"{r['scen_probe']:>12.1%}{r['cause_probe']:>12.1%} ({r['cp_null']:.1%} / {r['cp_p95']:.1%})", flush=True)

# nulls: shuffled scenario labels (LEACE, cPCA scenario-bg), random subspace (cPCA)
nulls = {"null: LEACE g=LW, shuffled scenario": [], "null: cPCA scenario-bg a=2, shuffled scenario": [],
         f"null: random {K_MAIN}-dim subspace": []}
for _ in range(N_NULL):
    sh = rng.permutation(scen)
    nulls["null: LEACE g=LW, shuffled scenario"].append(score(leace_apply(X, *leace_fit(X, sh, g_lw)), cause, scen))
    nulls["null: cPCA scenario-bg a=2, shuffled scenario"].append(
        score(Xc_all @ cpca_dirs(C_tot, between_cov(X, sh), 2.0, K_MAIN)[0].T, cause, scen))
    nulls[f"null: random {K_MAIN}-dim subspace"].append(score(Xc_all @ random_basis(K_MAIN).T, cause, scen))
for name, v in nulls.items():
    m = mean_dict(v)
    trans_res[name] = m
    print(f"{name:<46}" + "".join(f"{m[k]:>9.3f}" for k in METRICS)
          + f"   (ARI cause max over {N_NULL}: {max(d['ari_cause'] for d in v):.3f}, "
            f"NN cause max: {max(d['nn_cause'] for d in v):.1%})")
print(f"chance: NN cause {9/59:.1%}, NN scenario {11/59:.1%}, scenario probe 20%, cause probe 16.7%")

# cPCA k sweep (transductive)
print("\ncPCA transductive, sweep over k: ARI cause / NN cause")
print(f"{'k':>3} | " + " | ".join(f"{n:^17}" for n in ["scen-bg a=1 (=15)", "scen-bg a=2", "scen-bg a=20", "prompt-bg a=5", "random"]))
trans_k = {}
for k in K_SWEEP:
    row = {}
    for lab, (Cf, Cb, a) in {"s1": (C_tot, C_btw, 1.0), "s2": (C_tot, C_btw, 2.0), "s20": (C_tot, C_btw, 20.0),
                             "p5": (C_fg_p, C_bg_p, 5.0)}.items():
        row[lab] = score(Xc_all @ cpca_dirs(Cf, Cb, a, k)[0].T, cause, scen)
    row["rand"] = mean_dict([score(Xc_all @ random_basis(k).T, cause, scen) for _ in range(5)])
    trans_k[k] = row
    print(f"{k:>3} | " + " | ".join(f"{row[l]['ari_cause']:>7.3f} / {row[l]['nn_cause']:>5.1%} " for l in row), flush=True)

# how much of each cPCA subspace is scenario: share of projected variance that is between-scenario
print("\ncPCA scenario-bg: eigenvalue signs and between-scenario share of the kept variance (k=5)")
for a in ALPHAS_SCEN:
    V, w = cpca_dirs(C_tot, C_btw, a, K_MAIN)
    btw = np.trace(V @ C_btw @ V.T) / np.trace(V @ C_tot @ V.T)
    print(f"  alpha={a:<5g} top-5 eigenvalues {np.round(w[:5] * 1e3, 2)} e-3, negative eigenvalues {int((w < -1e-10).sum())}, "
          f"between-scenario share of kept variance {btw:.1%}")
print(f"  whole space: between-scenario share of total variance {np.trace(C_btw) / np.trace(C_tot):.1%}")

# ====================== 2. held-out: leave two scenarios out ======================
rows = []
for test_pair in itertools.combinations(SCENS, 2):
    te = np.isin(scen, test_pair)
    Xtr, str_, ctr, XPtr = X[~te], scen[~te], cause[~te], XP[~te]
    Xte, yc, ys = X[te], cause[te], scen[te]
    mu = Xtr.mean(axis=0)
    Zte = Xte - mu
    fold = "+".join(test_pair)

    def add(method, E):
        rows.append(dict(fold=fold, method=method, **score(E, yc, ys)))

    def add_mean(method, Es):
        rows.append(dict(fold=fold, method=method, **mean_dict([score(E, yc, ys) for E in Es])))

    add("raw", Xte)
    add("raw, centred on training mean", Zte)
    add("oracle_scenario_mean (test labels)", centre_by(Xte, ys))
    lda = LinearDiscriminantAnalysis(solver="eigen", shrinkage="auto", n_components=N_CAUSE - 1).fit(Xtr, ctr)
    add("LDA on training causes (05 B)", lda.transform(Xte))

    g_tr = lw_gamma(Xtr)
    for g, lab in [(g, f"LEACE g={g:g}") for g in GAMMAS] + [(g_tr, "LEACE g=LW")]:
        add(lab, leace_apply(Xte, *leace_fit(Xtr, str_, g)))
    add_mean("null: LEACE g=LW, shuffled scenario",
             [leace_apply(Xte, *leace_fit(Xtr, rng.permutation(str_), g_tr)) for _ in range(N_NULL)])

    Ct, Cb = cov(Xtr), between_cov(Xtr, str_)
    for a in ALPHAS_SCEN:
        add(f"cPCA scenario-bg a={a:g}", Zte @ cpca_dirs(Ct, Cb, a, K_MAIN)[0].T)
    add_mean("null: cPCA scenario-bg a=2, shuffled scenario",
             [Zte @ cpca_dirs(Ct, between_cov(Xtr, rng.permutation(str_)), 2.0, K_MAIN)[0].T for _ in range(N_NULL)])
    Cfp, Cbp = cov(Xtr), cov(XPtr)
    for a in ALPHAS_PROMPT:
        add(f"cPCA prompt-bg a={a:g}", Zte @ cpca_dirs(Cfp, Cbp, a, K_MAIN)[0].T)
    # label-free and transductive: fit the prompt-background cPCA on the 24 test records themselves
    Zown = Xte - Xte.mean(axis=0)
    for a in ALPHAS_PROMPT:
        add(f"cPCA prompt-bg a={a:g}, fit on test records", Zown @ cpca_dirs(cov(Xte), cov(XP[te]), a, K_MAIN)[0].T)
    add_mean(f"null: random {K_MAIN}-dim subspace", [Zte @ random_basis(K_MAIN).T for _ in range(N_NULL)])
    print(f"fold {fold} done (LW gamma on train {g_tr:.3f})", flush=True)

methods = list(dict.fromkeys(r["method"] for r in rows))
held = {m: {k: (np.mean([r[k] for r in rows if r["method"] == m]), np.std([r[k] for r in rows if r["method"] == m]))
            for k in METRICS} for m in methods}
print(f"\n2. HELD-OUT: leave two scenarios out, 10 folds, test n=24, cPCA k={K_MAIN}. mean ± sd over folds")
print(f"{'method':<46}" + "".join(f"{m:>16}" for m in METRICS))
for m in methods:
    print(f"{m:<46}" + "".join(f"{held[m][k][0]:>9.3f} ± {held[m][k][1]:.2f}" for k in METRICS))
print(f"{'chance':<46}{0:>9.3f}{'':7}{0:>9.3f}{'':7}{3/23:>9.3f}{'':7}{11/23:>9.3f}")

# paired comparison against raw / 15's within-scenario PCA, per fold
def paired(a, b, k="ari_cause"):
    da = np.array([r[k] for r in rows if r["method"] == a]) - np.array([r[k] for r in rows if r["method"] == b])
    return da.mean(), int((da > 0).sum())


print("\npaired over the 10 folds (ARI cause difference, folds won):")
for a, b in [("LEACE g=LW", "raw"), ("LEACE g=1", "raw"), ("cPCA scenario-bg a=1", "cPCA scenario-bg a=0"),
             ("cPCA scenario-bg a=2", "cPCA scenario-bg a=1"), ("cPCA scenario-bg a=20", "cPCA scenario-bg a=1"),
             ("cPCA prompt-bg a=1", "cPCA prompt-bg a=0"),
             ("cPCA prompt-bg a=2, fit on test records", "raw"), ("cPCA prompt-bg a=5, fit on test records", "raw"),
             ("cPCA prompt-bg a=2, fit on test records", "cPCA scenario-bg a=0"),
             ("raw, centred on training mean", "raw"), ("cPCA scenario-bg a=1", "raw")]:
    d, w = paired(a, b)
    print(f"  {a:<42} vs {b:<24} {d:+.3f}, {w}/10 folds")

# ====================== plots ======================
BLUE, ORANGE, AQUA, GREY, INK, MUTED = "#2a78d6", "#eb6834", "#1baf7a", "#8a8984", "#0b0b0b", "#52514e"


def style(ax):
    ax.grid(axis="y", color="#ecebe7", lw=0.8)
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=MUTED)


# sweep plot: 2 rows (ARI cause, NN same cause) x 3 columns (LEACE gamma, cPCA scenario alpha, cPCA prompt alpha)
fig, axes = plt.subplots(2, 3, figsize=(15, 7.2))
cols = [("LEACE: covariance shrinkage γ", GAMMAS, lambda g: f"LEACE g={g:g}"),
        ("cPCA, scenario background: α", ALPHAS_SCEN, lambda a: f"cPCA scenario-bg a={a:g}"),
        ("cPCA, prompt background: α", ALPHAS_PROMPT, lambda a: f"cPCA prompt-bg a={a:g}")]
for j, (xlabel, grid, name) in enumerate(cols):
    for i, (m, ylabel) in enumerate([("ari_cause", "k-means ARI vs cause"), ("nn_cause", "nearest neighbour shares cause")]):
        ax = axes[i, j]
        xs = range(len(grid))
        ax.plot(xs, [trans_res[name(v)][m] for v in grid], color=BLUE, lw=2, marker="o", ms=5,
                label="transductive (all 60, scenario labels known)")
        ax.plot(xs, [held[name(v)][m][0] for v in grid], color=ORANGE, lw=2, marker="o", ms=5,
                label="held-out (fit on 3 scenarios, test on 2 unseen)")
        if j == 2:
            ax.plot(xs, [held[name(v) + ", fit on test records"][m][0] for v in grid], color=AQUA, lw=2, marker="o", ms=5,
                    label="prompt background only: fit on the 24 unseen records themselves (no labels)")
        ax.axhline(trans_res["minus_scenario_mean (01)"][m], color=BLUE, lw=1.2, ls="--",
                   label="scenario-mean removal, transductive (01)")
        ax.axhline(held["oracle_scenario_mean (test labels)"][m][0], color=ORANGE, lw=1.2, ls="--",
                   label="scenario-mean removal on the test scenarios (oracle)")
        ax.axhline(held["raw"][m][0], color=GREY, lw=1.2, ls=":", label="raw, held-out folds")
        ax.set_xticks(list(xs), [f"{v:g}" for v in grid])
        ax.set_xlabel(xlabel, color=MUTED)
        ax.set_title(ylabel, color=INK, fontsize=10.5, loc="left")
        style(ax)
h, l = axes[0, 2].get_legend_handles_labels()
fig.legend(h, l, loc="lower center", ncol=3, frameon=False, fontsize=9, bbox_to_anchor=(0.5, -0.06))
fig.suptitle(f"Toy set, bge-m3: LEACE and cPCA (k = {K_MAIN}) against scenario-mean removal", x=0.01, ha="left", color=INK)
fig.tight_layout()
fig.savefig(HERE / "sweep.png", dpi=150, bbox_inches="tight")
print("\nsaved sweep.png")

# scatter: colour = cause, marker = scenario
COL = dict(zip(CAUSES, ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#6250d6"]))
MRK = dict(zip(SCENS, ["o", "s", "^", "D", "P"]))


def top2(E):
    Ec = E - E.mean(axis=0)
    _, S, Vt = np.linalg.svd(Ec, full_matrices=False)
    return Ec @ Vt[:2].T


lw_name = f"LEACE g=LW ({g_lw:.2f})"
panels = [("Raw: PC1 / PC2", top2(X), "raw"),
          ("LEACE (γ = Ledoit-Wolf): PC1 / PC2 of the erased embeddings", top2(trans[lw_name]), lw_name),
          ("cPCA, scenario background, α = 2: directions 1 / 2", trans["cPCA scenario-bg a=2"][:, :2], "cPCA scenario-bg a=2"),
          ("cPCA, prompt background, α = 1: directions 1 / 2", trans["cPCA prompt-bg a=1"][:, :2], "cPCA prompt-bg a=1")]
fig, axes = plt.subplots(1, 4, figsize=(22, 5.4))
for ax, (title, Z2, key) in zip(axes, panels):
    for i in range(len(Z2)):
        ax.scatter(Z2[i, 0], Z2[i, 1], c=COL[cause[i]], marker=MRK[scen[i]], s=70, edgecolors="white", linewidths=1.2)
    r = trans_res[key]
    ax.set_title(f"{title}\nfull space: ARI cause {r['ari_cause']:.2f} · scenario {r['ari_scen']:.2f} · "
                 f"NN same cause {r['nn_cause']:.0%}", loc="left", fontsize=9.5, color=INK)
    ax.tick_params(colors=MUTED)
    for sp in ["top", "right"]:
        ax.spines[sp].set_visible(False)
hc = [plt.Line2D([], [], marker="o", ls="", color=COL[c], label=c) for c in CAUSES]
hs = [plt.Line2D([], [], marker=MRK[s], ls="", color="#8a8984", label=s) for s in SCENS]
fig.legend(handles=hc + hs, loc="lower center", ncol=6, frameon=False, fontsize=8.5, bbox_to_anchor=(0.5, -0.1))
fig.suptitle("Toy records, all 60, transductive fits (colour = cause, marker = scenario)", x=0.01, ha="left", color=INK)
fig.tight_layout()
fig.savefig(HERE / "scatter.png", dpi=150, bbox_inches="tight")
print("saved scatter.png")

# raw vs LEACE only: the same two maps, coloured by scenario (top) and by cause (bottom)
SCOL = dict(zip(SCENS, ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4"]))
fig, axes = plt.subplots(2, 2, figsize=(12.5, 10.5))
for c_, (title, Z2, key) in enumerate([("Raw embeddings", top2(X), "raw"), ("After LEACE erases scenario (γ = Ledoit-Wolf)", top2(trans[lw_name]), lw_name)]):
    r = trans_res[key]
    for r_, (lab, cmap, what, stat) in enumerate([(scen, SCOL, "scenario", f"k-means ARI scenario {r['ari_scen']:.2f}"),
                                                   (cause, COL, "cause", f"k-means ARI cause {r['ari_cause']:.2f} · NN same cause {r['nn_cause']:.0%}")]):
        ax = axes[r_, c_]
        for v in cmap:
            m = lab == v
            ax.scatter(Z2[m, 0], Z2[m, 1], c=cmap[v], s=70, edgecolors="white", linewidths=1.2, label=v)
        ax.set_title(f"{title}, coloured by {what}\n{stat}", loc="left", fontsize=10, color=INK)
        ax.set_xlabel("PC1", color=MUTED); ax.set_ylabel("PC2", color=MUTED)
        ax.tick_params(colors=MUTED)
        for sp in ["top", "right"]:
            ax.spines[sp].set_visible(False)
        if c_ == 1:
            ax.legend(loc="center left", bbox_to_anchor=(1.01, 0.5), frameon=False, fontsize=8.5, title=what, alignment="left")
fig.suptitle("Toy records (60): raw vs LEACE, top two principal components of each space.\n"
             "Each column is one map shown twice; statistics are computed in the full space.", x=0.01, ha="left", color=INK)
fig.tight_layout()
fig.savefig(HERE / "raw_vs_leace.png", dpi=150, bbox_inches="tight")
print("saved raw_vs_leace.png")
