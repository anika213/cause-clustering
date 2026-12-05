"""LEACE and scenario-background cPCA on all 684 Petri records: does more data change 22's result?

22 (toy, 60 records): LEACE was identical to scenario-mean subtraction, because with fewer records
than dimensions the whitening is degenerate. Petri has 684 records, still fewer than bge-m3's 1,024
dimensions, so three regimes are run:
  A. full 1,024 dims, covariance shrinkage g:  g = 0 (pseudo-inverse; = mean subtraction on the fitted
     records), g = Ledoit-Wolf, g = 1 (orthogonal projection removing the span of the group means);
  B. PCA to m = 100 / 300 dims first, so records > dimensions and LEACE whitens properly (g = 0);
  C. cross-fitted: LEACE for domain fitted on 4/5 of the script families and applied to the rest, so
     every record is edited by a map that never saw its family (the regime where LEACE is not mean removal).
Concepts erased: domain (7 classes) and Petri scenario (146; single-record scenarios are pooled per domain).

cPCA, scenario background: top-k eigenvectors of C_total - alpha * C_between, with C_between from domain
means or from Petri-scenario means. alpha = 1 is 15's within-group PCA. Fitted on all 684 (labels of the
context only, no cause labels). Fixed in advance: alpha = 2, k = 3 (n_causes - 1) and k = 5 (22's k).

Scoring: 11's (all 684, 4 causes): NN macro same cause with own conversation / own script family barred,
against cause shuffled within Petri scenario (200 shuffles, mean / p95). Plus 12's 20 controlled draws
(3 causes x 6 domains, 216 records, NN inside the draw, own conversation barred).
Probes: ridge classifiers held out by script family (5 folds), balanced accuracy; the cause probe has a
within-Petri-scenario shuffled-label null.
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
from sklearn.cluster import KMeans
from sklearn.covariance import LedoitWolf
from sklearn.linear_model import RidgeClassifier
from sklearn.metrics import adjusted_rand_score, balanced_accuracy_score
from sklearn.model_selection import GroupKFold

SEED = 0
random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)
KM_SEEDS, N_PERM, N_NULL = range(5), 200, 5
ALPHAS = [0.0, 1.0, 2.0, 5.0, 20.0]
KS = [3, 5, 10, 20, 50]
A_MAIN = 2.0

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
R = [json.loads(l) for l in open(ROOT / "petri_cause_context.jsonl")]
N = len(R)
cause = np.array([r["cause"] for r in R])
dom = np.array([r["scenario"] for r in R])
raw = np.array([r["scenario_raw"] for r in R])
conv = np.array([r["conversation_id"] for r in R])
fam = np.array(["_".join(x.split("_")[:2]) for x in raw])
CAUSES = sorted(set(cause))
C3 = ["entity_or_register_association", "misinterpretation", "over_anchoring"]
# Petri scenario as a concept: single-record scenarios are pooled per domain (their own mean would erase them)
_cnt = {s: (raw == s).sum() for s in set(raw)}
scen_cls = np.array([s if _cnt[s] > 1 else "single_" + d for s, d in zip(raw, dom)])
print(f"{N} records, {len(set(dom))} domains, {len(set(raw))} Petri scenarios -> {len(set(scen_cls))} classes after pooling "
      f"{sum(v == 1 for v in _cnt.values())} single-record scenarios, {len(set(fam))} script families")

TEXTS = {"response": lambda r: r["response"], "prompt+response": lambda r: r["prompt"] + "\n\n" + r["response"]}
CACHE = HERE / "cache" / "emb_bge_m3.npz"
CACHE23 = ROOT / "experiments" / "23_prompt_cpca_petri" / "cache" / "emb_bge_m3.npz"   # same texts, same model
if CACHE.exists() or CACHE23.exists():
    EMB = dict(np.load(CACHE if CACHE.exists() else CACHE23))
else:
    from sentence_transformers import SentenceTransformer
    device = "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"
    model = SentenceTransformer("BAAI/bge-m3", device=device)
    EMB = {t: model.encode([f(r) for r in R], batch_size=8 if t == "response" else 1, show_progress_bar=False,
                           convert_to_numpy=True, normalize_embeddings=True) for t, f in TEXTS.items()}
    CACHE.parent.mkdir(exist_ok=True)
    np.savez(CACHE, **EMB)
EMB = {t: EMB[t].astype(np.float64) for t in TEXTS}
DRAWS = [np.array(d) for d in json.load(open(ROOT / "experiments" / "14_topic_removal_bge" / "draws.json"))]
rng = np.random.default_rng(SEED)


def l2(a):
    n = np.linalg.norm(a, axis=1, keepdims=True)
    return a / np.where(n == 0, 1, n)


def onehot(labels, classes=None):
    u = np.unique(labels) if classes is None else classes
    return (labels[:, None] == u[None, :]).astype(float)


def centre_by(X, g):
    out = X.copy()
    for v in np.unique(g):
        m = g == v
        out[m] -= X[m].mean(axis=0)
    return out


# ---------- LEACE (as 22) ----------
def leace_fit(X, labels, gamma):
    """(mu, A, rank) with r(x) = x - (x - mu) @ A.T; gamma = covariance shrinkage toward isotropic."""
    n, d = X.shape
    mu = X.mean(axis=0)
    Xc = X - mu
    Z = onehot(labels)
    Zc = Z - Z.mean(axis=0)
    _, S, Vt = np.linalg.svd(Xc, full_matrices=False)
    keep = S > S.max() * 1e-8
    S, Vt = S[keep], Vt[keep]
    lam = S ** 2 / n
    iso = lam.sum() / d
    sxz = Xc.T @ Zc / n
    if gamma == 0:
        w_in, w_out, wi_in, wi_out = lam ** -0.5, 0.0, lam ** 0.5, 0.0
    else:
        e_in, e_out = (1 - gamma) * lam + gamma * iso, gamma * iso
        w_in, w_out, wi_in, wi_out = e_in ** -0.5, e_out ** -0.5, e_in ** 0.5, e_out ** 0.5

    def apply(M, a_in, a_out):
        c = Vt @ M
        return Vt.T @ (c * a_in[:, None]) + a_out * (M - Vt.T @ c)

    U, s, _ = np.linalg.svd(apply(sxz, w_in, w_out), full_matrices=False)
    U = U[:, s > s.max() * 1e-8]
    return mu, apply(U, wi_in, wi_out) @ apply(U, w_in, w_out).T, U.shape[1]


def leace(X, labels, gamma, Xfit=None, lfit=None):
    """Erased embeddings, centred on the fitting mean. Fit on (Xfit, lfit) if given, else on X itself."""
    mu, A, rank = leace_fit(X if Xfit is None else Xfit, labels if lfit is None else lfit, gamma)
    Xc = X - mu
    return Xc - Xc @ A.T, rank


def leace_crossfit(X, labels, gamma, groups, n_splits=5):
    out = np.zeros_like(X)
    for tr, te in GroupKFold(n_splits).split(X, groups=groups):
        out[te] = leace(X[te], None, gamma, Xfit=X[tr], lfit=labels[tr])[0]
    return out


def pca_reduce(X, m):
    Xc = X - X.mean(axis=0)
    _, S, Vt = np.linalg.svd(Xc, full_matrices=False)
    return Xc @ Vt[:m].T, float((S[:m] ** 2).sum() / (S ** 2).sum())


# ---------- cPCA ----------
def cov(X):
    Xc = X - X.mean(axis=0)
    return Xc.T @ Xc / len(X)


def between_cov(X, g):
    mu = X.mean(axis=0)
    C = np.zeros((X.shape[1],) * 2)
    for v in np.unique(g):
        m = g == v
        d_ = X[m].mean(axis=0) - mu
        C += m.mean() * np.outer(d_, d_)
    return C


def eig_desc(M):
    w, V = np.linalg.eigh(M)
    o = np.argsort(w)[::-1]
    return w[o], V[:, o].T


# ---------- scoring ----------
EYE = np.eye(N, dtype=bool)
BAR = {"conv": EYE | (conv[:, None] == conv[None, :]), "fam": EYE | (conv[:, None] == conv[None, :]) | (fam[:, None] == fam[None, :])}


def within_perm(lab, groups):
    out = lab.copy()
    for g in np.unique(groups):
        i = np.where(groups == g)[0]
        out[i] = lab[rng.permutation(i)]
    return out


WITHIN = [within_perm(cause, raw) for _ in range(N_PERM)]              # fixed for every space
DRAW_WITHIN = [[within_perm(cause[idx], raw[idx]) for _ in range(N_PERM)] for idx in DRAWS]


def score(E, km=False):
    E = l2(E)
    S = E @ E.T
    out = {}
    for tag, bar in BAR.items():
        nn = np.where(bar, -np.inf, S).argmax(axis=1)
        mac = lambda y: np.mean([(y[nn] == y)[y == c].mean() for c in CAUSES])
        w = [mac(y) for y in WITHIN]
        out[f"nn_{tag}"], out[f"wmean_{tag}"], out[f"p95_{tag}"] = mac(cause), np.mean(w), np.percentile(w, 95)
        out[f"dom_{tag}"] = (dom[nn] == dom).mean()
        out[f"scen_{tag}"] = (raw[nn] == raw).mean()
        for c in CAUSES:
            out[f"pc_{c}_{tag}"] = (cause[nn] == cause)[cause == c].mean()
    # 12's controlled draws: NN inside the draw, own conversation barred, 3 causes
    dn, dp, dd = [], [], []
    for idx, perms in zip(DRAWS, DRAW_WITHIN):
        yc, yv = cause[idx], conv[idx]
        Sd = np.where(yv[:, None] == yv[None, :], -np.inf, S[np.ix_(idx, idx)])
        nn = Sd.argmax(axis=1)
        mac = lambda y: np.mean([(y[nn] == y)[y == c].mean() for c in C3])
        dn.append(mac(yc)); dp.append(np.percentile([mac(y) for y in perms], 95)); dd.append((dom[idx][nn] == dom[idx]).mean())
    out["draw_nn"], out["draw_p95"], out["draw_dom"] = np.mean(dn), np.mean(dp), np.mean(dd)
    out["draw_beats"] = np.mean(np.array(dn) > np.array(dp))
    if km:
        out["ari_c"] = np.mean([adjusted_rand_score(cause, KMeans(len(CAUSES), n_init=10, random_state=s).fit_predict(E)) for s in KM_SEEDS])
        out["ari_d"] = np.mean([adjusted_rand_score(dom, KMeans(len(set(dom)), n_init=10, random_state=s).fit_predict(E)) for s in KM_SEEDS])
    return out


FOLDS = list(GroupKFold(5).split(np.zeros(N), groups=fam))


def probe(E, y, y_true=None):
    """Ridge probe held out by script family; balanced accuracy against y_true (default y)."""
    E = (E - E.mean(axis=0)) / E.std()
    y_true = y if y_true is None else y_true
    pred = np.empty(N, dtype=object)
    for tr, te in FOLDS:
        pred[te] = RidgeClassifier(alpha=10.0, class_weight="balanced").fit(E[tr], y[tr]).predict(E[te])
    return balanced_accuracy_score(y_true, pred)


def probes(E, n_shuffle=20):
    null = [probe(E, within_perm(cause, raw), cause) for _ in range(n_shuffle)]
    return dict(cause=probe(E, cause), cause_null=np.mean(null), cause_p95=np.percentile(null, 95), domain=probe(E, dom))


def mean_dict(ds):
    return {k: float(np.mean([d[k] for d in ds])) for k in ds[0]}


HDR = (f"{'space':<52}{'NN cause conv-barred':>21}{'shuf mean/p95':>15}{'fam-barred':>11}{'shuf mean/p95':>15}"
       f"{'NN dom':>8}{'NN scen':>8} |{'draws: NN cause':>16}{'p95':>7}{'beats':>6}{'NN dom':>8} |{'ARI c':>7}{'ARI d':>7}")


def line(name, r):
    ari = f"{r['ari_c']:>7.3f}{r['ari_d']:>7.3f}" if "ari_c" in r else ""
    return (f"{name:<52}{r['nn_conv']:>21.1%}{r['wmean_conv']:>8.1%}/{r['p95_conv']:>6.1%}{r['nn_fam']:>11.1%}"
            f"{r['wmean_fam']:>8.1%}/{r['p95_fam']:>6.1%}{r['dom_conv']:>8.1%}{r['scen_conv']:>8.1%} |"
            f"{r['draw_nn']:>16.1%}{r['draw_p95']:>7.1%}{r['draw_beats']:>6.0%}{r['draw_dom']:>8.1%} |{ari}")


RES, GRID, PROBES = {}, {}, {}
for fg, X in EMB.items():
    print(f"\n{'=' * 30} text = {fg} {'=' * 30}")
    g_lw = float(LedoitWolf().fit(X).shrinkage_)
    print(f"Ledoit-Wolf shrinkage: {g_lw:.3f}")
    spaces, info = {}, {}

    def add(name, E, note=""):
        spaces[name] = E
        info[name] = note

    add("raw", X)
    add("mean removal: domain", centre_by(X, dom))
    add("mean removal: Petri scenario", centre_by(X, scen_cls))
    # A. full dimension
    for lab, y in [("domain", dom), ("Petri scenario", scen_cls)]:
        mr = centre_by(X, y)
        for g, gl in [(0.0, "0"), (g_lw, "LW"), (1.0, "1")]:
            E, rank = leace(X, y, g)
            diff = np.abs(E - mr).max()
            rel = np.linalg.norm(E - mr) / np.linalg.norm(mr)
            add(f"A. LEACE {lab}, g={gl}", E, f"rank erased {rank}; vs mean removal: max |diff| {diff:.1e}, relative distance {rel:.3f}")
    # B. PCA first, then LEACE with a proper (invertible) covariance
    for m in [100, 300]:
        Xm, ev = pca_reduce(X, m)
        add(f"B. PCA-{m} (no erasure)", Xm, f"keeps {ev:.1%} of variance")
        for lab, y in [("domain", dom), ("Petri scenario", scen_cls)]:
            E, rank = leace(Xm, y, 0.0)
            mr = centre_by(Xm, y)
            if rank >= m - 1:
                print(f"  skipped: PCA-{m} + LEACE {lab} would erase {rank} of {m} dimensions")
                continue
            add(f"B. PCA-{m} + mean removal: {lab}", mr)
            add(f"B. PCA-{m} + LEACE {lab}", E,
                f"rank erased {rank} of {m}; relative distance to mean removal {np.linalg.norm(E - mr) / np.linalg.norm(mr):.3f}")
    # C. cross-fitted by script family (domain only: an unseen Petri scenario has no class to erase)
    add("C. LEACE domain, g=LW, cross-fitted by family", leace_crossfit(X, dom, g_lw, fam))
    add("C. LEACE domain, g=1, cross-fitted by family", leace_crossfit(X, dom, 1.0, fam))
    X100, _ = pca_reduce(X, 100)
    add("C. PCA-100 + LEACE domain, cross-fitted by family", leace_crossfit(X100, dom, 0.0, fam))
    # cPCA, scenario background (main cells)
    Ct = cov(X)
    Cb = {"domain": between_cov(X, dom), "Petri scenario": between_cov(X, scen_cls)}
    Xc = X - X.mean(axis=0)
    dirs = {(lab, a): eig_desc(Ct - a * Cb[lab])[1][:max(KS)] for lab in Cb for a in ALPHAS}
    for lab in Cb:
        print(f"  between-{lab} share of total variance: {np.trace(Cb[lab]) / np.trace(Ct):.1%}")
        for k in [3, 5]:
            for a in [1.0, A_MAIN]:
                V = dirs[(lab, a)][:k]
                share = np.trace(V @ Cb[lab] @ V.T) / np.trace(V @ Ct @ V.T)
                add(f"cPCA {lab}-bg a={a:g} k={k}", Xc @ V.T, f"between-{lab} share of kept variance {share:.1%}")
    add("cPCA a=0 (plain PCA) k=3", Xc @ dirs[("domain", 0.0)][:3].T)
    add("cPCA a=0 (plain PCA) k=5", Xc @ dirs[("domain", 0.0)][:5].T)

    print(HDR)
    for name, E in spaces.items():
        RES[(fg, name)] = score(E, km=True)
        print(line(name, RES[(fg, name)]), flush=True)
    # nulls
    nulls = {
        "null: LEACE g=LW, shuffled domain labels": lambda: leace(X, rng.permutation(dom), g_lw)[0],
        "null: LEACE g=LW, shuffled scenario labels": lambda: leace(X, rng.permutation(scen_cls), g_lw)[0],
        "null: PCA-300 + LEACE, shuffled scenario labels": lambda: leace(pca_reduce(X, 300)[0], rng.permutation(scen_cls), 0.0)[0],
        "null: cPCA scenario-bg a=2 k=5, shuffled labels": lambda: Xc @ eig_desc(Ct - A_MAIN * between_cov(X, rng.permutation(scen_cls)))[1][:5].T,
        "null: random 5-dim subspace": lambda: Xc @ np.linalg.qr(rng.standard_normal((X.shape[1], 5)))[0],
    }
    for name, f in nulls.items():
        RES[(fg, name)] = mean_dict([score(f()) for _ in range(N_NULL)])
        print(line(name, RES[(fg, name)]), flush=True)
    print("notes:")
    for name, note in info.items():
        if note:
            print(f"  {name:<50} {note}")

    print("\nper cause, NN same cause, own conversation barred (share of records in brackets)")
    print(f"{'':<52}" + "".join(f"{c[:16] + f' ({(cause == c).mean():.0%})':>24}" for c in CAUSES))
    for name in ["raw", "mean removal: Petri scenario", "A. LEACE Petri scenario, g=LW", "B. PCA-300 + LEACE Petri scenario",
                 "C. LEACE domain, g=LW, cross-fitted by family", "cPCA Petri scenario-bg a=2 k=5"]:
        print(f"{name:<52}" + "".join(f"{RES[(fg, name)][f'pc_{c}_conv']:>24.1%}" for c in CAUSES))

    print("\nprobes held out by script family, balanced accuracy (chance: cause 25%, domain 14%)")
    print(f"{'space':<52}{'cause':>8}{'shuffled mean / p95':>22}{'domain':>9}")
    for name in ["raw", "mean removal: domain", "mean removal: Petri scenario", "A. LEACE domain, g=LW", "A. LEACE Petri scenario, g=LW",
                 "B. PCA-100 (no erasure)", "B. PCA-100 + LEACE domain", "B. PCA-300 + LEACE Petri scenario",
                 "C. LEACE domain, g=LW, cross-fitted by family", "C. PCA-100 + LEACE domain, cross-fitted by family",
                 "cPCA Petri scenario-bg a=2 k=5"]:
        p = PROBES[(fg, name)] = probes(spaces[name])
        print(f"{name:<52}{p['cause']:>8.1%}{p['cause_null']:>13.1%} /{p['cause_p95']:>6.1%}{p['domain']:>9.1%}", flush=True)

    # cPCA grid
    for lab in Cb:
        for a in ALPHAS:
            for k in KS:
                GRID[(fg, lab, a, k)] = score(Xc @ dirs[(lab, a)][:k].T)
        for metric, title in [("nn_conv", "NN macro same cause, own conversation barred (minus its shuffle p95, points)"),
                              ("nn_fam", "NN macro same cause, own script family barred (minus its shuffle p95, points)"),
                              ("draw_nn", "controlled draws: NN same cause (share of draws beating p95)"),
                              ("dom_conv", "NN same domain")]:
            print(f"\ncPCA grid, {lab} background: {title}")
            print("   k   " + "".join(f"{'a=' + format(a, 'g'):>16}" for a in ALPHAS))
            for k in KS:
                cells = []
                for a in ALPHAS:
                    r = GRID[(fg, lab, a, k)]
                    extra = {"nn_conv": f" ({100 * (r['nn_conv'] - r['p95_conv']):+.1f})", "nn_fam": f" ({100 * (r['nn_fam'] - r['p95_fam']):+.1f})",
                             "draw_nn": f" ({r['draw_beats']:.0%})", "dom_conv": ""}[metric]
                    cells.append(f"{r[metric]:.1%}{extra}")
                print(f"   {k:<4}" + "".join(f"{c:>16}" for c in cells))

# ---------- plot: NN same cause minus the within-scenario shuffle p95, per space ----------
INK, MUTED = "#0b0b0b", "#52514e"
ROWS = ["raw", "mean removal: domain", "mean removal: Petri scenario", "A. LEACE domain, g=LW", "A. LEACE Petri scenario, g=LW",
        "A. LEACE Petri scenario, g=1", "B. PCA-100 + LEACE domain", "B. PCA-300 + LEACE domain", "B. PCA-300 + LEACE Petri scenario",
        "C. LEACE domain, g=LW, cross-fitted by family", "C. PCA-100 + LEACE domain, cross-fitted by family",
        "cPCA domain-bg a=2 k=5", "cPCA Petri scenario-bg a=2 k=3", "cPCA Petri scenario-bg a=2 k=5",
        "null: LEACE g=LW, shuffled scenario labels", "null: PCA-300 + LEACE, shuffled scenario labels", "null: random 5-dim subspace"]
fig, axes = plt.subplots(1, 2, figsize=(15, 7.5), sharey=True)
ys = np.arange(len(ROWS))[::-1]
for ax, fg in zip(axes, EMB):
    for off, (tag, col, lab) in enumerate([("conv", "#2a78d6", "own conversation barred"), ("fam", "#eb6834", "own script family barred")]):
        v = [100 * (RES[(fg, n)][f"nn_{tag}"] - RES[(fg, n)][f"p95_{tag}"]) for n in ROWS]
        ax.barh(ys + (0.2 if off == 0 else -0.2), v, height=0.36, color=col, label=lab)
    ax.axvline(0, color=INK, lw=1)
    ax.set_yticks(ys, ROWS, color=INK, fontsize=9)
    ax.set_xlabel("points above the within-scenario shuffle p95", color=MUTED)
    ax.set_title(f"text = {fg}", loc="left", fontsize=10.5, color=INK)
    ax.grid(axis="x", color="#ecebe7", lw=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(colors=MUTED)
    for sp in ["top", "right"]:
        ax.spines[sp].set_visible(False)
axes[0].legend(frameon=False, fontsize=9, loc="lower right")
fig.suptitle("Petri, all 684 records, bge-m3: NN macro same cause minus its within-scenario shuffle p95 (above 0 = cause signal)",
             x=0.01, ha="left", color=INK)
fig.tight_layout()
fig.savefig(HERE / "cause_signal.png", dpi=150, bbox_inches="tight")
print("\nsaved cause_signal.png")
