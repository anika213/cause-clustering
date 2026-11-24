"""Find cause directions by PCA inside scenarios, with no cause labels.

Idea (mirror of 05's method A):
  Records that share a scenario differ mostly by cause. So subtract each scenario's mean,
  pool what is left, and take the top-k PCs. Those are candidate *cause* directions.
  Keep only them (project onto the k PCs) and cluster.

Balance: the fitting set is subsampled so every (scenario, cause) cell has the same number
of records. Then each scenario mean weights every cause equally, and the pooled PCA weights
every scenario and every cause equally. Cause labels are used for this subsampling only
(on the toy set it is a no-op: every cell already has 2 records).

Two evaluations:
  1. Held-out: leave two scenarios out (as 05). Fit on 3 scenarios, test on the other 2.
  2. In-sample: fit and score on all 60 records.

References and nulls, all at the same k:
  raw, oracle (test scenario mean removed, = 01), B_keep_cause (LDA on training causes, = 05),
  global_pca (PCA without scenario centring), shuffled_scenario (centre on shuffled scenario
  labels, then PCA), random (random k-dim subspace).
"""
import itertools
import json
import os
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
import random
from collections import Counter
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
N_NULL = 10
K_SWEEP = [1, 2, 3, 5, 8, 12, 16, 24]
K_MAIN = 5  # fixed in advance: n_causes - 1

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
rng = np.random.default_rng(SEED)


# ---------- balance ----------
def balanced_idx(ys, yc, rng):
    """Indices subsampled so every (scenario, cause) cell has the same count."""
    cells = Counter(zip(ys, yc))
    assert len(cells) == len(set(ys)) * len(set(yc)), "some (scenario, cause) cell is empty"
    n = min(cells.values())
    keep = []
    for s, c in sorted(cells):
        idx = np.flatnonzero((ys == s) & (yc == c))
        keep.extend(idx if len(idx) == n else rng.choice(idx, n, replace=False))
    keep = np.sort(np.array(keep))
    after = Counter(zip(ys[keep], yc[keep]))
    assert set(after.values()) == {n}
    return keep, n, len(ys) - len(keep)


# ---------- fitting ----------
def centre_by(Xa, groups):
    C = Xa.copy()
    for g in np.unique(groups):
        m = groups == g
        C[m] -= Xa[m].mean(axis=0)
    return C


def pcs(C):
    _, S, Vt = np.linalg.svd(C, full_matrices=False)
    return Vt, S ** 2 / (S ** 2).sum()


def random_basis(k, d, rng):
    Q, _ = np.linalg.qr(rng.standard_normal((d, k)))
    return Q.T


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


def cause_share(V, Xa, yc, ys):
    """Share of the between-cause signal (cause means of scenario residuals) lying in span(V)."""
    R = centre_by(Xa, ys)
    D = np.stack([R[yc == c].mean(axis=0) for c in np.unique(yc)])
    return float(((D @ V.T) ** 2).sum() / (D ** 2).sum())


METRICS = ["ari_cause", "ari_scen", "nn_cause", "nn_scen"]


def mean_dict(ds):
    return {k: float(np.mean([d[k] for d in ds])) for k in ds[0]}


# ---------- 1. held-out scenarios ----------
rows, sweep, evr_rows = [], [], []
demo = None  # first fold, kept for the scatter plot
for test_pair in itertools.combinations(SCENS, 2):
    te = np.isin(scen, test_pair)
    tr_all = np.flatnonzero(~te)
    keep, n_cell, dropped = balanced_idx(scen[tr_all], cause[tr_all], rng)
    tr = tr_all[keep]
    Xtr, str_, ctr = X[tr], scen[tr], cause[tr]
    Xte, yc, ys = X[te], cause[te], scen[te]
    mu = Xtr.mean(axis=0)
    Zte = Xte - mu  # centred on the training mean; no test labels
    fold = "+".join(test_pair)

    def add(method, E, extra=None):
        rows.append(dict(fold=fold, method=method, **score(E, yc, ys), **(extra or {})))

    add("raw", Xte)
    Ote = centre_by(Xte, ys)
    add("oracle_scenario_mean", Ote)
    lda = LinearDiscriminantAnalysis(solver="eigen", shrinkage="auto", n_components=N_CAUSE - 1).fit(Xtr, ctr)
    add("B_keep_cause_LDA", lda.transform(Xte))

    Vw, evr = pcs(centre_by(Xtr, str_))        # within-scenario PCs (the method)
    Vg, _ = pcs(Xtr - mu)                      # global PCs (no scenario centring)
    evr_rows.append(evr[:max(K_SWEEP)])
    if demo is None:
        demo = dict(Z=Zte @ Vw[:2].T, yc=yc, ys=ys, fold=fold, evr=evr[:2])

    for k in K_SWEEP:
        res = {
            "within_scenario_pca": (score(Zte @ Vw[:k].T, yc, ys), cause_share(Vw[:k], Xte, yc, ys)),
            "global_pca": (score(Zte @ Vg[:k].T, yc, ys), cause_share(Vg[:k], Xte, yc, ys)),
            "oracle+within_pca": (score(Ote @ Vw[:k].T, yc, ys), None),
        }
        sh, rd, sh_cs, rd_cs = [], [], [], []
        for _ in range(N_NULL):
            Vs = pcs(centre_by(Xtr, rng.permutation(str_)))[0][:k]
            sh.append(score(Zte @ Vs.T, yc, ys)); sh_cs.append(cause_share(Vs, Xte, yc, ys))
            Vr = random_basis(k, X.shape[1], rng)
            rd.append(score(Zte @ Vr.T, yc, ys)); rd_cs.append(cause_share(Vr, Xte, yc, ys))
        res["null_shuffled_scenario"] = (mean_dict(sh), float(np.mean(sh_cs)))
        res["null_random_subspace"] = (mean_dict(rd), float(np.mean(rd_cs)))
        for meth, (sc, cs) in res.items():
            d = dict(fold=fold, k=k, method=meth, **sc, cause_share=cs if cs is not None else np.nan)
            sweep.append(d)
            if k == K_MAIN:
                rows.append({kk: v for kk, v in d.items() if kk != "k"})
    print(f"fold {fold} done (train cells: {n_cell} per scenario x cause, dropped {dropped})", flush=True)


def summarise(rs, key_fn, metrics):
    groups = {}
    for r in rs:
        groups.setdefault(key_fn(r), []).append(r)
    return {g: {m: (np.nanmean([r.get(m, np.nan) for r in v]), np.nanstd([r.get(m, np.nan) for r in v]))
                for m in metrics} for g, v in groups.items()}


ALLM = METRICS + ["cause_share"]
for r in rows:
    r.setdefault("cause_share", np.nan)
summ = summarise(rows, lambda r: r["method"], ALLM)
ORDER = ["raw", "oracle_scenario_mean", "B_keep_cause_LDA", "within_scenario_pca", "global_pca",
         "null_shuffled_scenario", "null_random_subspace", "oracle+within_pca"]
print(f"\n1. HELD-OUT: leave two scenarios out, 10 folds, test n=24, k={K_MAIN}. mean ± sd over folds")
print(f"{'method':<26}" + "".join(f"{m:>16}" for m in METRICS) + f"{'cause share':>13}")
for meth in ORDER:
    cs = summ[meth]["cause_share"][0]
    print(f"{meth:<26}" + "".join(f"{summ[meth][m][0]:>9.3f} ± {summ[meth][m][1]:.2f}" for m in METRICS)
          + (f"{cs:>13.1%}" if not np.isnan(cs) else f"{'':>13}"))
print(f"{'chance':<26}{0:>9.3f}{'':7}{0:>9.3f}{'':7}{3/23:>9.3f}{'':7}{11/23:>9.3f}")

ssum = summarise(sweep, lambda r: (r["method"], r["k"]), ALLM)
print("\nSweep over k (mean of 10 folds). W = within-scenario PCA, G = global PCA, S = shuffled-scenario null, R = random")
print(f"{'k':>3} | {'ARI cause W/G/S/R':^29} | {'NN cause W/G/S/R':^25} | {'ARI scen W/G/S/R':^27} | {'cause share W/G/S/R':^27} | var expl")
evr_mean = np.mean(evr_rows, axis=0)
ML = ["within_scenario_pca", "global_pca", "null_shuffled_scenario", "null_random_subspace"]
for k in K_SWEEP:
    g = lambda m: [ssum[(meth, k)][m][0] for meth in ML]
    print(f"{k:>3} | " + " ".join(f"{v:>6.3f}" for v in g("ari_cause")) + "  | "
          + " ".join(f"{v:>5.0%}" for v in g("nn_cause")) + "  | "
          + " ".join(f"{v:>6.3f}" for v in g("ari_scen")) + " | "
          + " ".join(f"{v:>6.1%}" for v in g("cause_share")) + f" | {evr_mean[:k].sum():>6.1%}")

# ---------- 2. in-sample (all 60) ----------
keep, n_cell, dropped = balanced_idx(scen, cause, rng)
print(f"\n2. IN-SAMPLE: all records, {n_cell} per scenario x cause cell, dropped {dropped}")
Xa, sa, ca = X[keep], scen[keep], cause[keep]
Ra = centre_by(Xa, sa)
Va, evr_a = pcs(Ra)
Vga, _ = pcs(Xa - Xa.mean(axis=0))
ins = {"raw": score(Xa, ca, sa), "minus_scenario (01)": score(Ra, ca, sa)}
print(f"{'method':<34}" + "".join(f"{m:>11}" for m in METRICS) + f"{'cause share':>13}")
for name, r in ins.items():
    print(f"{name:<34}" + "".join(f"{r[m]:>11.3f}" for m in METRICS))
ins_sweep = {}
for k in K_SWEEP:
    w = score(Ra @ Va[:k].T, ca, sa)
    g = score((Xa - Xa.mean(axis=0)) @ Vga[:k].T, ca, sa)
    rd = mean_dict([score(Ra @ random_basis(k, X.shape[1], rng).T, ca, sa) for _ in range(N_NULL)])
    ins_sweep[k] = (w, g, rd)
    print(f"{'within_scenario_pca k=' + str(k):<34}" + "".join(f"{w[m]:>11.3f}" for m in METRICS)
          + f"{cause_share(Va[:k], Xa, ca, sa):>13.1%}")
    print(f"{'  global_pca k=' + str(k):<34}" + "".join(f"{g[m]:>11.3f}" for m in METRICS)
          + f"{cause_share(Vga[:k], Xa, ca, sa):>13.1%}")
    print(f"{'  residual, random subspace k=' + str(k):<34}" + "".join(f"{rd[m]:>11.3f}" for m in METRICS))
print(f"chance NN: cause {9/59:.3f}, scenario {11/59:.3f}")

# ---------- plot ----------
BLUE, ORANGE, AQUA, GREY, INK, MUTED = "#2a78d6", "#eb6834", "#1baf7a", "#8a8984", "#0b0b0b", "#52514e"
fig, axes = plt.subplots(1, 3, figsize=(15, 4.2))
panels = [("ari_cause", "k-means ARI vs cause"), ("nn_cause", "Nearest neighbour shares cause"),
          ("cause_share", "Share of held-out cause signal captured")]
for ax, (m, title) in zip(axes, panels):
    for meth, col, ls, lab in [("within_scenario_pca", BLUE, "-", "within-scenario PCA (keep k PCs)"),
                               ("global_pca", ORANGE, "-", "global PCA (no scenario centring)"),
                               ("null_shuffled_scenario", GREY, "--", "shuffled-scenario null"),
                               ("null_random_subspace", MUTED, ":", "random k-dim subspace")]:
        ax.plot(K_SWEEP, [ssum[(meth, k)][m][0] for k in K_SWEEP], color=col, ls=ls, lw=2, marker="o", ms=4, label=lab)
    if m != "cause_share":
        ax.axhline(summ["oracle_scenario_mean"][m][0], color=AQUA, lw=1.5, label="oracle (01, test scenario labels)")
        ax.axhline(summ["B_keep_cause_LDA"][m][0], color=INK, lw=1.2, ls="-.", label="LDA on cause labels (05 B)")
    ax.axvline(K_MAIN, color="#d9d8d3", lw=1, zorder=0)
    ax.set_xscale("log", base=2)
    ax.set_xticks(K_SWEEP, [str(k) for k in K_SWEEP])
    ax.set_xlabel("PCs kept (k)", color=MUTED)
    ax.set_title(title, color=INK, fontsize=11, loc="left")
    ax.grid(axis="y", color="#ecebe7", lw=0.8)
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=MUTED)
h, l = axes[0].get_legend_handles_labels()
fig.legend(h, l, loc="lower center", ncol=3, frameon=False, fontsize=9, bbox_to_anchor=(0.5, -0.12))
fig.suptitle("Held-out scenarios (leave-two-out, mean of 10 folds)", x=0.01, ha="left", color=INK)
fig.tight_layout()
fig.savefig(HERE / "sweep_k.png", dpi=150, bbox_inches="tight")
print("\nsaved sweep_k.png")

# ---------- scatter plot: colour = cause, marker = scenario (as in 06) ----------
CAUSES = sorted(set(cause))
COL = dict(zip(CAUSES, ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#6250d6"]))
MRK = dict(zip(SCENS, ["o", "s", "^", "D", "P"]))
demo_score = next(r for r in sweep if r["fold"] == demo["fold"] and r["k"] == 2 and r["method"] == "within_scenario_pca")
_, evr_g = pcs(Xa - Xa.mean(axis=0))
w2 = ins_sweep[2][0]
panels = [
    ("Raw: global PC1 / PC2 (all 60)", (Xa - Xa.mean(axis=0)) @ Vga[:2].T, ca, sa, evr_g[:2],
     f"all dimensions: ARI cause {ins['raw']['ari_cause']:.2f} · scenario {ins['raw']['ari_scen']:.2f}"),
    ("Within-scenario PC1 / PC2, in-sample (all 60)", Ra @ Va[:2].T, ca, sa, evr_a[:2],
     f"these 2 PCs: ARI cause {w2['ari_cause']:.2f} · scenario {w2['ari_scen']:.2f}"),
    (f"Within-scenario PC1 / PC2, held-out\n(fit on 3 scenarios, shown: {demo['fold'].replace('+', ' + ')})",
     demo["Z"], demo["yc"], demo["ys"], demo["evr"],
     f"these 2 PCs, this fold: ARI cause {demo_score['ari_cause']:.2f} · scenario {demo_score['ari_scen']:.2f}"),
]
fig, axes = plt.subplots(1, 3, figsize=(17, 5.4))
for ax, (title, Z, yc_, ys_, ev, sub) in zip(axes, panels):
    for i in range(len(Z)):
        ax.scatter(Z[i, 0], Z[i, 1], c=COL[yc_[i]], marker=MRK[ys_[i]], s=70, edgecolors="white", linewidths=1.2)
    ax.set_title(f"{title}\n{sub}", loc="left", fontsize=10, color=INK)
    ax.set_xlabel(f"PC1 ({ev[0]:.0%} of fitted variance)", color=MUTED)
    ax.set_ylabel(f"PC2 ({ev[1]:.0%})", color=MUTED)
    ax.tick_params(colors=MUTED)
    for sp in ["top", "right"]:
        ax.spines[sp].set_visible(False)
hc = [plt.Line2D([], [], marker="o", ls="", color=COL[c], label=c) for c in CAUSES]
hs = [plt.Line2D([], [], marker=MRK[s], ls="", color="#8a8984", label=s) for s in SCENS]
fig.legend(handles=hc + hs, loc="lower center", ncol=6, frameon=False, fontsize=8.5, bbox_to_anchor=(0.5, -0.1))
fig.suptitle("Toy records, text = prompt + response (colour = cause, marker = scenario)", x=0.01, ha="left", color=INK)
fig.tight_layout()
fig.savefig(HERE / "pca_within_scenario.png", dpi=150, bbox_inches="tight")
print("saved pca_within_scenario.png")
