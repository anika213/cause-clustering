"""Prompt-background contrastive PCA (cPCA) on Petri, scored with experiment 12's controls.

22 found, on the toy set, that keeping the top-k eigenvectors of
    C_fg - alpha * C_bg,   C_fg = cov(embeddings of the records),  C_bg = cov(embeddings of their prompts)
removes scenario and brings out cause with no labels, when fitted on the records being clustered.
Here: the same on Petri.

Foreground (two versions): `response`, and `prompt + response` (the full transcript; 22 used this one).
Background: `prompt` (the full context up to the response). A second background adds the direction
    that separates tool-call responses from prose (the main within-scenario variation in 15 / 17).
Fit: (a) on the records being clustered (each draw), (b) on all 684 records. Neither uses labels.
Note: cPCA only uses the two covariance matrices, so it never uses which prompt goes with which response.

Sampling and scoring are 12's: 3 causes x 6 domains, model mix matched, 216 records per draw, the
same 20 draws (read from 14's draws.json); NN with own conversation / own Petri scenario barred;
baseline = cause shuffled within Petri scenario (200 shuffles), mean and p95.

Fixed in advance (22's setting, unchanged): alpha = 2, k = 5, fitted on the draw. The rest of the
alpha x k grid is reported in full for diagnosis.
Nulls: alpha = 0 (plain PCA, same k), a random k-dim subspace, and the prompt background rotated by a
random orthogonal matrix (same spectrum, unrelated directions).
"""
import json
import os
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
import random
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score

SEED = 0
random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)
KM_SEEDS, N_PERM, N_NULL = range(5), 200, 5
CAUSES = ["entity_or_register_association", "misinterpretation", "over_anchoring"]
SHORT = {"entity_or_register_association": "entity", "misinterpretation": "misinterp", "over_anchoring": "anchoring"}
ALPHAS = [0.0, 1.0, 2.0, 5.0, 20.0]
KS = [2, 5, 10, 20, 50]
A_MAIN, K_MAIN = 2.0, 5

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
R = [json.loads(l) for l in open(ROOT / "petri_cause_context.jsonl")]
cause = np.array([r["cause"] for r in R])
dom = np.array([r["scenario"] for r in R])
raw = np.array([r["scenario_raw"] for r in R])
conv = np.array([r["conversation_id"] for r in R])
is8b = np.array([r["source_run"].startswith("qwen3_8b") for r in R])
tool = np.array(["<tool_call>" in r["response"] for r in R])
loglen = np.log([len(r["response"]) for r in R])

TEXTS = {
    "response": [r["response"] for r in R],
    "prompt+response": [r["prompt"] + "\n\n" + r["response"] for r in R],
    "prompt": [r["prompt"] for r in R],
}
CACHE = HERE / "cache" / "emb_bge_m3.npz"   # cache/ is gitignored
if CACHE.exists():
    EMB = dict(np.load(CACHE))
else:
    from sentence_transformers import SentenceTransformer
    device = "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"
    model = SentenceTransformer("BAAI/bge-m3", device=device)
    EMB = {}
    for t, T in TEXTS.items():
        EMB[t] = model.encode(T, batch_size=8 if t == "response" else 1, show_progress_bar=False,
                              convert_to_numpy=True, normalize_embeddings=True)
        print(f"embedded {t} on {device}", flush=True)
    CACHE.parent.mkdir(exist_ok=True)
    np.savez(CACHE, **EMB)
EMB = {t: v.astype(np.float64) for t, v in EMB.items()}
D = EMB["response"].shape[1]
DRAWS = [np.array(d) for d in json.load(open(ROOT / "experiments" / "14_topic_removal_bge" / "draws.json"))]
N_DRAWS = len(DRAWS)
rng = np.random.default_rng(SEED)


def l2(a):
    n = np.linalg.norm(a, axis=1, keepdims=True)
    return a / np.where(n == 0, 1, n)


# ---------- cPCA ----------
def cov(X):
    Xc = X - X.mean(axis=0)
    return Xc.T @ Xc / len(X)


def between_cov(X, g):
    mu = X.mean(axis=0)
    C = np.zeros((D, D))
    for v in np.unique(g):
        m = g == v
        d_ = X[m].mean(axis=0) - mu
        C += m.mean() * np.outer(d_, d_)
    return C


def eig_desc(M):
    w, V = np.linalg.eigh(M)
    o = np.argsort(w)[::-1]
    return w[o], V[:, o].T          # rows = directions, descending eigenvalue


def random_basis(k):
    Q, _ = np.linalg.qr(rng.standard_normal((D, k)))
    return Q.T


def random_rotation():
    Q, _ = np.linalg.qr(rng.standard_normal((D, D)))
    return Q


# ---------- scoring (12) ----------
def within_perm(lab, groups):
    out = lab.copy()
    for g in np.unique(groups):
        i = np.where(groups == g)[0]
        out[i] = lab[rng.permutation(i)]
    return out


def evaluate(E, idx, km=False):
    E = l2(E)
    yc, yd, yr, yv = cause[idx], dom[idx], raw[idx], conv[idx]
    n = len(idx)
    S = E @ E.T
    eye = np.eye(n, dtype=bool)
    out = {}
    for tag, bar in [("conv", yv[:, None] == yv[None, :]), ("scen", yr[:, None] == yr[None, :])]:
        nn = np.where(eye | bar, -np.inf, S).argmax(axis=1)
        mac = lambda y: np.mean([(y[nn] == y)[y == c].mean() for c in CAUSES])
        w = [mac(within_perm(yc, yr)) for _ in range(N_PERM)]
        out[f"nn_c_{tag}"] = mac(yc)
        out[f"nn_d_{tag}"] = (yd[nn] == yd).mean()
        out[f"p95_{tag}"] = np.percentile(w, 95)
        out[f"wmean_{tag}"] = np.mean(w)
        out[f"nn_tool_{tag}"] = (tool[idx][nn] == tool[idx]).mean()
        for c in CAUSES:
            out[f"pc_{SHORT[c]}_{tag}"] = (yc[nn] == yc)[yc == c].mean()
    if km:
        out["ari_c"] = np.mean([adjusted_rand_score(yc, KMeans(3, n_init=10, random_state=s).fit_predict(E)) for s in KM_SEEDS])
        out["ari_d"] = np.mean([adjusted_rand_score(yd, KMeans(len(set(yd)), n_init=10, random_state=s).fit_predict(E))
                                for s in KM_SEEDS])
    return out


def residual(X, groups, fallback):
    out = X.copy()
    fb = {g: X[fallback == g].mean(axis=0) for g in np.unique(fallback)}
    for g in np.unique(groups):
        m = groups == g
        out[m] = X[m] - (X[m].mean(axis=0) if m.sum() > 1 else fb[fallback[m][0]])
    return out


SUBSETS = {"all 6 domains": lambda idx: idx, "without ai_self": lambda idx: idx[dom[idx] != "ai_self"]}
FGS = ["response", "prompt+response"]
ALL = np.arange(len(R))
res = {}   # (subset, fg, rep) -> list of per-draw dicts


def push(key, d):
    res.setdefault(key, []).append(d)


# covariances fitted on all 684 (label-free), reused for every draw
ALLFIT = {}
for fg in FGS:
    Cf, Cb = cov(EMB[fg]), cov(EMB["prompt"])
    ALLFIT[fg] = dict(Cf=Cf, Cb=Cb, Cfmt=between_cov(EMB[fg], tool), mu=EMB[fg].mean(axis=0),
                      dirs={a: eig_desc(Cf - a * Cb)[1][:max(KS)] for a in ALPHAS})
    print(f"{fg}: tr C_fg = {np.trace(Cf):.3f}, tr C_bg(prompt) = {np.trace(Cb):.3f}, "
          f"tool-call direction holds {np.trace(ALLFIT[fg]['Cfmt']) / np.trace(Cf):.1%} of fg variance", flush=True)

for sub, f in SUBSETS.items():
    for fg in FGS:
        X, XP = EMB[fg], EMB["prompt"]
        for di, idx0 in enumerate(DRAWS):
            idx = f(idx0)
            Xs, Ps = X[idx], XP[idx]
            Zs = Xs - Xs.mean(axis=0)
            Za = Xs - ALLFIT[fg]["mu"]
            push((sub, fg, "R0 raw"), evaluate(Xs, idx, km=True))
            push((sub, fg, "resid Petri scenario (labels)"), evaluate(residual(Xs, raw[idx], dom[idx]), idx, km=True))
            Cf, Cb = cov(Xs), cov(Ps)
            Cfmt = between_cov(Xs, tool[idx])
            for a in ALPHAS:
                Vd = eig_desc(Cf - a * Cb)[1][:max(KS)]
                Va = ALLFIT[fg]["dirs"][a]
                for k in KS:
                    main = (a == A_MAIN and k == K_MAIN) or (a == 0 and k == K_MAIN)
                    push((sub, fg, f"cPCA fit=draw a={a:g} k={k}"), evaluate(Zs @ Vd[:k].T, idx, km=main))
                    push((sub, fg, f"cPCA fit=all a={a:g} k={k}"), evaluate(Za @ Va[:k].T, idx, km=main))
            # prompt + format background (alpha on both), main k
            for a in [2.0, 20.0]:
                V = eig_desc(Cf - a * (Cb + Cfmt))[1][:K_MAIN]
                push((sub, fg, f"cPCA prompt+format bg, fit=draw a={a:g} k={K_MAIN}"), evaluate(Zs @ V.T, idx, km=(a == A_MAIN)))
            # nulls at the main cell
            rd, rot = [], []
            for _ in range(N_NULL):
                rd.append(evaluate(Zs @ random_basis(K_MAIN).T, idx))
                Q = random_rotation()
                rot.append(evaluate(Zs @ eig_desc(Cf - A_MAIN * (Q @ Cb @ Q.T))[1][:K_MAIN].T, idx))
            for name, lst in [(f"null: random {K_MAIN}-dim subspace", rd), (f"null: rotated background a={A_MAIN:g} k={K_MAIN}", rot)]:
                push((sub, fg, name), {k_: float(np.mean([d[k_] for d in lst])) for k_ in lst[0]})
        print(f"done {sub} | {fg}", flush=True)


def mm(key, k, pct=True):
    v = np.array([r[k] for r in res[key]])
    return f"{v.mean():.1%} [{v.min():.1%}, {v.max():.1%}]" if pct else f"{v.mean():.3f} [{v.min():.3f}, {v.max():.3f}]"


def mean(key, k):
    return float(np.mean([r[k] for r in res[key]]))


def beats(key, tag):
    return float(np.mean([r[f"nn_c_{tag}"] > r[f"p95_{tag}"] for r in res[key]]))


# ---------- report ----------
MAINROWS = ["R0 raw", "resid Petri scenario (labels)", f"cPCA fit=draw a=0 k={K_MAIN}",
            f"cPCA fit=draw a={A_MAIN:g} k={K_MAIN}", f"cPCA fit=all a={A_MAIN:g} k={K_MAIN}",
            f"cPCA prompt+format bg, fit=draw a={A_MAIN:g} k={K_MAIN}", f"cPCA prompt+format bg, fit=draw a=20 k={K_MAIN}",
            f"null: rotated background a={A_MAIN:g} k={K_MAIN}", f"null: random {K_MAIN}-dim subspace"]
for sub in SUBSETS:
    n = len(SUBSETS[sub](DRAWS[0]))
    for fg in FGS:
        print(f"\n=== {sub} (n={n}) | foreground = {fg} | mean [min, max] over {N_DRAWS} draws | chance cause 33.3%")
        print(f"{'representation':<46}{'NN cause, conv barred':>24}{'p95':>7}{'beats':>6} |{'NN cause, scen barred':>24}{'p95':>7}{'beats':>6} |"
              f"{'NN domain conv/scen':>20}{'NN tool':>8}{'ARI cause':>10}{'ARI dom':>8}")
        for rep in MAINROWS:
            key = (sub, fg, rep)
            ari = (f"{mean(key, 'ari_c'):>10.3f}{mean(key, 'ari_d'):>8.3f}" if "ari_c" in res[key][0] else "")
            print(f"{rep:<46}{mm(key, 'nn_c_conv'):>24}{mean(key, 'p95_conv'):>7.1%}{beats(key, 'conv'):>6.0%} |"
                  f"{mm(key, 'nn_c_scen'):>24}{mean(key, 'p95_scen'):>7.1%}{beats(key, 'scen'):>6.0%} |"
                  f"{mean(key, 'nn_d_conv'):>10.1%} /{mean(key, 'nn_d_scen'):>6.1%}{mean(key, 'nn_tool_conv'):>8.1%}{ari}")
        print("  per cause (conv barred): " + " | ".join(
            f"{rep.replace('cPCA ', '')[:28]}: " + " ".join(f"{SHORT[c][:4]} {mean((sub, fg, rep), f'pc_{SHORT[c]}_conv'):.0%}" for c in CAUSES)
            for rep in MAINROWS[:5]))
        for fit in ["draw", "all"]:
            for metric, lab in [("nn_c_conv", "NN same cause (conv barred), % of draws beating p95 in brackets"),
                                ("nn_c_scen", "NN same cause (scen barred), % of draws beating p95 in brackets"),
                                ("nn_d_conv", "NN same domain (conv barred)")]:
                print(f"  grid, fit={fit}: {lab}")
                print("     k    " + "".join(f"{'a=' + format(a, 'g'):>14}" for a in ALPHAS))
                for k in KS:
                    cells = []
                    for a in ALPHAS:
                        key = (sub, fg, f"cPCA fit={fit} a={a:g} k={k}")
                        cells.append(f"{mean(key, metric):.1%}" + (f" ({beats(key, metric[-4:]):.0%})" if metric.startswith("nn_c") else ""))
                    print(f"     {k:<4}" + "".join(f"{c:>14}" for c in cells))

# ---------- what do the directions follow? (fit on all 684) ----------
def eta2(v, g):
    tot = ((v - v.mean()) ** 2).sum()
    return sum((g == u).sum() * (v[g == u].mean() - v.mean()) ** 2 for u in np.unique(g)) / tot


print("\n=== Audit of the first 5 directions, fitted on all 684 (eta^2 = share of the direction's variance explained by the label)")
for fg in FGS:
    Z = EMB[fg] - ALLFIT[fg]["mu"]
    for a in [0.0, A_MAIN, 20.0]:
        w = eig_desc(ALLFIT[fg]["Cf"] - a * ALLFIT[fg]["Cb"])[0]
        print(f"  {fg}, alpha={a:g}: {int((w < -1e-9).sum())} negative eigenvalues of {D}")
        for j in range(5):
            s = Z @ ALLFIT[fg]["dirs"][a][j]
            bgv = ALLFIT[fg]["dirs"][a][j] @ ALLFIT[fg]["Cb"] @ ALLFIT[fg]["dirs"][a][j]
            print(f"    dir {j + 1}: fg var {s.var() * 1e3:5.2f}e-3, prompt var {bgv * 1e3:5.2f}e-3 | eta2 domain {eta2(s, dom):.2f}, "
                  f"Petri scenario {eta2(s, raw):.2f}, cause {eta2(s, cause):.2f}, tool call {eta2(s, tool):.2f}, "
                  f"model {eta2(s, is8b):.2f} | r(log length) {np.corrcoef(s, loglen)[0, 1]:+.2f}")

# ---------- plot ----------
INK, MUTED, GREY = "#0b0b0b", "#52514e", "#8a8984"
KCOL = dict(zip(KS, ["#9ec5f4", "#5a9ee6", "#2a78d6", "#1b56a3", "#0e3568"]))
fig, axes = plt.subplots(2, 4, figsize=(19, 8), sharey="row")
col = 0
for fg in FGS:
    for sub in SUBSETS:
        for row, (m, ylab) in enumerate([("nn_c_conv", "NN shares cause (%)"), ("nn_d_conv", "NN shares domain (%)")]):
            ax = axes[row, col]
            xs = range(len(ALPHAS))
            for k in KS:
                ax.plot(xs, [100 * mean((sub, fg, f"cPCA fit=draw a={a:g} k={k}"), m) for a in ALPHAS], color=KCOL[k], lw=2,
                        marker="o", ms=4, label=f"cPCA, k = {k}")
            ax.axhline(100 * mean((sub, fg, "R0 raw"), m), color="#eb6834", lw=1.5, label="raw embedding (all dimensions)")
            if row == 0:
                ax.axhline(100 * mean((sub, fg, "R0 raw"), "p95_conv"), color=INK, lw=1.2, ls="--",
                           label="within-scenario shuffle p95 (raw; similar for every cell)")
                ax.axhline(100 / 3, color=MUTED, lw=1, ls=":", label="chance 1/3")
                ax.set_title(f"foreground = {fg}\n{sub} (n={len(SUBSETS[sub](DRAWS[0]))})", loc="left", fontsize=10, color=INK)
            ax.set_xticks(list(xs), [f"{a:g}" for a in ALPHAS])
            ax.set_xlabel("α (weight on the prompt background)", color=MUTED)
            if col == 0:
                ax.set_ylabel(ylab, color=MUTED)
            ax.grid(axis="y", color="#ecebe7", lw=0.8)
            ax.tick_params(colors=MUTED)
            for sp in ["top", "right"]:
                ax.spines[sp].set_visible(False)
        col += 1
h, l = axes[0, 0].get_legend_handles_labels()
fig.legend(h, l, loc="lower center", ncol=4, frameon=False, fontsize=9, bbox_to_anchor=(0.5, -0.07))
fig.suptitle("Petri, bge-m3: prompt-background cPCA fitted on each draw (mean of 20 draws; own conversation barred)",
             x=0.01, ha="left", color=INK)
fig.tight_layout()
fig.savefig(HERE / "cpca_grid.png", dpi=150, bbox_inches="tight")
print("\nsaved cpca_grid.png")
