"""LEACE with the prompt embedding as the erased concept (Petri, all 684 records). No labels of any kind in the fit.

33 / 24 erased a categorical label: Z = one-hot domain (7 classes -> 6 directions) or one-hot Petri scenario
(131 classes -> 130 directions). Here Z is continuous: each record's own prompt embedding (bge-m3 of the
transcript up to the response), and X is the embedding of prompt + response (and, for comparison, of the response).
    r(x) = x - W^+ P W (x - mu),  W = Sigma_XX^(-1/2),  P = projector onto colspace(W Sigma_XZ)
After the edit cov(r(X), Z) = 0: nothing about Z can be read linearly from r(X).

Z cannot be the full 1,024-dim prompt embedding: with 684 records Sigma_XZ then has rank 683, which is every
direction the data has, and the edit returns zero. So Z = the top-k principal components of the prompt
embeddings, and LEACE erases k directions. k is swept; k = 10 and k = 100 are drawn.
Covariance shrinkage for W: Ledoit-Wolf, as 24 / 33.

Baselines and nulls:
  - difference: embedding(prompt + response) - embedding(prompt), the simplest way to "subtract the prompt";
  - null: the same LEACE with the prompt embeddings permuted across records (which prompt goes with which
    record is destroyed; the prompt PCs still span high-variance context directions), mean of 5 permutations;
  - null: LEACE against k random Gaussian targets (erases k arbitrary directions), mean of 5.
Scoring as 33 (same shuffles): k-means ARI vs cause / domain / Petri scenario class (5 seeds), NN macro same
cause with own conversation / own script family barred vs cause shuffled within Petri scenario (200 shuffles).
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
from sklearn.cluster import KMeans
from sklearn.covariance import LedoitWolf
from sklearn.metrics import adjusted_rand_score

SEED = 0
random.seed(SEED)
np.random.seed(SEED)
KM_SEEDS, N_PERM, N_NULL = range(5), 200, 5
KS = [5, 10, 20, 50, 100, 300]
K_DRAW = [10, 100]            # fixed in advance for the maps

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
R = [json.loads(l) for l in open(ROOT / "petri_cause_context.jsonl")]
N = len(R)
cause = np.array([r["cause"] for r in R])
dom = np.array([r["scenario"] for r in R])
raw = np.array([r["scenario_raw"] for r in R])
conv = np.array([r["conversation_id"] for r in R])
fam = np.array(["_".join(x.split("_")[:2]) for x in raw])
CAUSES, DOMS = sorted(set(cause)), sorted(set(dom))
_cnt = {s: (raw == s).sum() for s in set(raw)}
scen_cls = np.array([s if _cnt[s] > 1 else "single_" + d for s, d in zip(raw, dom)])   # as 24 / 33, for the ARI only

TEXTS = {"response": lambda r: r["response"], "prompt+response": lambda r: r["prompt"] + "\n\n" + r["response"],
         "prompt": lambda r: r["prompt"]}
CACHE = HERE / "cache" / "emb_bge_m3.npz"
CACHE23 = ROOT / "experiments" / "23_prompt_cpca_petri" / "cache" / "emb_bge_m3.npz"   # same texts, same model
if CACHE.exists() or CACHE23.exists():
    EMB = dict(np.load(CACHE if CACHE.exists() else CACHE23))
else:
    import torch
    from sentence_transformers import SentenceTransformer
    torch.manual_seed(SEED)
    device = "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"
    model = SentenceTransformer("BAAI/bge-m3", device=device)
    EMB = {t: model.encode([f(r) for r in R], batch_size=8 if t == "response" else 1, show_progress_bar=False,
                           convert_to_numpy=True, normalize_embeddings=True) for t, f in TEXTS.items()}
    CACHE.parent.mkdir(exist_ok=True)
    np.savez(CACHE, **EMB)
EMB = {t: EMB[t].astype(np.float64) for t in TEXTS}
XP = EMB["prompt"]
rng = np.random.default_rng(SEED)


def l2(a):
    n = np.linalg.norm(a, axis=1, keepdims=True)
    return a / np.where(n == 0, 1, n)


def pcs(Z, k):
    """Scores of the top-k principal components, and the share of variance they hold."""
    Zc = Z - Z.mean(axis=0)
    U, S, _ = np.linalg.svd(Zc, full_matrices=False)
    return U[:, :k] * S[:k], float((S[:k] ** 2).sum() / (S ** 2).sum())


def leace(X, Z, gamma):
    """LEACE of X against a real-valued target matrix Z (n x k). Returns erased X (centred) and the rank erased."""
    n, d = X.shape
    mu = X.mean(axis=0)
    Xc = X - mu
    Zc = Z - Z.mean(axis=0)
    _, S, Vt = np.linalg.svd(Xc, full_matrices=False)
    keep = S > S.max() * 1e-8
    S, Vt = S[keep], Vt[keep]
    lam = S ** 2 / n
    iso = lam.sum() / d
    e_in, e_out = (1 - gamma) * lam + gamma * iso, gamma * iso

    def apply(M, a_in, a_out):                         # (V diag(a_in) V^T + a_out (I - V V^T)) M
        c = Vt @ M
        return Vt.T @ (c * a_in[:, None]) + a_out * (M - Vt.T @ c)

    U, s, _ = np.linalg.svd(apply(Xc.T @ Zc / n, e_in ** -0.5, e_out ** -0.5), full_matrices=False)
    U = U[:, s > s.max() * 1e-8]
    A = apply(U, e_in ** 0.5, e_out ** 0.5) @ apply(U, e_in ** -0.5, e_out ** -0.5).T   # W^+ P W
    return Xc - Xc @ A.T, U.shape[1]


# ---------- scoring (as 33) ----------
EYE = np.eye(N, dtype=bool)
BAR = {"conv": EYE | (conv[:, None] == conv[None, :]),
       "fam": EYE | (conv[:, None] == conv[None, :]) | (fam[:, None] == fam[None, :])}


def within_perm(lab, groups):
    out = lab.copy()
    for g in np.unique(groups):
        i = np.where(groups == g)[0]
        out[i] = lab[rng.permutation(i)]
    return out


WITHIN = [within_perm(cause, raw) for _ in range(N_PERM)]   # fixed for every space; same stream as 24 / 33


def km_ari(E, y):
    return float(np.mean([adjusted_rand_score(y, KMeans(len(set(y)), n_init=10, random_state=s).fit_predict(E)) for s in KM_SEEDS]))


def score(E, km=True):
    E = l2(E)
    S = E @ E.T
    out = {}
    for tag, bar in BAR.items():
        nn = np.where(bar, -np.inf, S).argmax(axis=1)
        mac = lambda y: np.mean([(y[nn] == y)[y == c].mean() for c in CAUSES])
        w = [mac(y) for y in WITHIN]
        out[f"nn_{tag}"], out[f"wmean_{tag}"], out[f"p95_{tag}"] = mac(cause), np.mean(w), np.percentile(w, 95)
        out[f"dom_{tag}"], out[f"scen_{tag}"] = (dom[nn] == dom).mean(), (raw[nn] == raw).mean()
        for c in CAUSES:
            out[f"pc_{c}_{tag}"] = (cause[nn] == cause)[cause == c].mean()
    if km:
        out["ari_cause"], out["ari_dom"], out["ari_scen"] = km_ari(E, cause), km_ari(E, dom), km_ari(E, scen_cls)
    return out


def mean_dict(ds):
    return {k: float(np.mean([d[k] for d in ds])) for k in ds[0]}


def line(name, r):
    ari = f"{r['ari_cause']:>+8.3f}{r['ari_dom']:>+8.3f}{r['ari_scen']:>+8.3f}" if "ari_cause" in r else f"{'':>24}"
    return (f"{name:<44}{ari}{r['nn_conv']:>9.1%} ({r['wmean_conv']:.1%} / {r['p95_conv']:.1%}){r['nn_fam']:>9.1%} "
            f"({r['wmean_fam']:.1%} / {r['p95_fam']:.1%}){r['dom_conv']:>8.1%}{r['scen_conv']:>8.1%}")


def top2(E):
    Ec = E - E.mean(axis=0)
    _, S, Vt = np.linalg.svd(Ec, full_matrices=False)
    return Ec @ Vt[:2].T, (S[:2] ** 2).sum() / (S ** 2).sum()


INK, MUTED = "#0b0b0b", "#52514e"
DCOL = dict(zip(DOMS, ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#6250d6", "#8a8984"]))
CCOL = dict(zip(CAUSES, ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]))
HDR = (f"{'space':<44}{'ARI c':>8}{'ARI d':>8}{'ARI s':>8}{'NN cause conv-barred (shuf mean / p95)':>40}"
       f"{'fam-barred (shuf mean / p95)':>30}{'NN dom':>8}{'NN scen':>8}")
RES = {}
for text in ["prompt+response", "response"]:
    X = EMB[text]
    g_lw = float(LedoitWolf().fit(X).shrinkage_)
    Xc = X - X.mean(axis=0)
    cos_p = float((l2(X) * l2(XP)).sum(axis=1).mean())
    print(f"\n===== X = {text}, Z = top-k PCs of the prompt embedding (Ledoit-Wolf γ = {g_lw:.3f}; "
          f"mean cosine between X and its prompt embedding {cos_p:.3f}) =====")
    spaces, notes = {"raw": X, "difference: X - prompt embedding": X - XP}, {}
    for k in KS:
        Zk, ev = pcs(XP, k)
        E, rank = leace(X, Zk, g_lw)
        spaces[f"LEACE prompt, k={k}"] = E
        notes[k] = (f"prompt PCs hold {ev:.1%} of prompt variance; rank erased {rank}; max |cov(r(X), Z)| "
                    f"{np.abs((E - E.mean(0)).T @ (Zk - Zk.mean(0)) / N).max():.1e}; "
                    f"edit removes {1 - (E ** 2).sum() / (Xc ** 2).sum():.1%} of X's variance")
    print(HDR)
    for name, E in spaces.items():
        RES[(text, name)] = score(E)
        print(line(name, RES[(text, name)]), flush=True)
    for k in K_DRAW:
        Zk, _ = pcs(XP, k)
        nulls = {f"null: LEACE, prompts permuted, k={k}": lambda: leace(X, Zk[rng.permutation(N)], g_lw)[0],
                 f"null: LEACE, {k} random targets": lambda: leace(X, rng.standard_normal((N, k)), g_lw)[0]}
        for name, f in nulls.items():
            RES[(text, name)] = mean_dict([score(f()) for _ in range(N_NULL)])
            print(line(name, RES[(text, name)]), flush=True)
    print("notes:")
    for k, note in notes.items():
        print(f"  k={k:<4} {note}")
    print("per cause, NN same cause, own conversation barred / own family barred")
    for name in ["raw"] + [f"LEACE prompt, k={k}" for k in K_DRAW]:
        print(f"  {name:<24}" + "".join(f"{c[:14]:>16} {RES[(text, name)][f'pc_{c}_conv']:.0%}/{RES[(text, name)][f'pc_{c}_fam']:.0%}" for c in CAUSES))

    cols = {"raw": "Raw embeddings"} | {f"LEACE prompt, k={k}": f"After LEACE erases the prompt embedding (top {k} PCs)" for k in K_DRAW}
    fig, axes = plt.subplots(2, 3, figsize=(19, 10.8))
    for c_, (name, title) in enumerate(cols.items()):
        Z2, ev = top2(spaces[name])
        r = RES[(text, name)]
        stats = [(dom, DCOL, "domain", f"k-means ARI domain {r['ari_dom']:.2f} · Petri scenario {r['ari_scen']:.2f}\n"
                                         f"NN same domain {r['dom_conv']:.0%} · same scenario {r['scen_conv']:.0%}"),
                 (cause, CCOL, "cause", f"k-means ARI cause {r['ari_cause']:.3f} · NN same cause {r['nn_conv']:.1%} "
                                        f"(shuffle p95 {r['p95_conv']:.1%})\nfamily barred {r['nn_fam']:.1%} (p95 {r['p95_fam']:.1%})")]
        for r_, (lab, cmap, what, stat) in enumerate(stats):
            ax = axes[r_, c_]
            order = rng.permutation(N)                 # draw in random order so no class sits on top
            ax.scatter(Z2[order, 0], Z2[order, 1], c=[cmap[v] for v in lab[order]], s=16, alpha=0.8, edgecolors="white", linewidths=0.3)
            ax.set_title(f"{title}, coloured by {what}\n{stat}", loc="left", fontsize=9.3, color=INK)
            ax.set_xlabel("PC1", color=MUTED); ax.set_ylabel("PC2", color=MUTED)
            ax.tick_params(colors=MUTED)
            for sp in ["top", "right"]:
                ax.spines[sp].set_visible(False)
            if c_ == 2:
                h = [plt.Line2D([], [], marker="o", ls="", color=cmap[v], label=f"{v} ({(lab == v).sum()})") for v in cmap]
                ax.legend(handles=h, loc="center left", bbox_to_anchor=(1.01, 0.5), frameon=False, fontsize=8.5, title=what, alignment="left")
        print(f"  {name}: the 2-D map shows {ev:.1%} of that space's variance")
    fig.suptitle(f"Petri records (684), bge-m3, X = {text}: raw vs LEACE erasing each record's prompt embedding; top two principal "
                 "components of each space.\nEach column is one map shown twice; statistics are computed in the full space. "
                 "NN same cause is the macro mean over 4 causes (chance 25%), own conversation barred.", x=0.01, ha="left", color=INK, fontsize=11)
    fig.tight_layout()
    out = f"raw_vs_leace_prompt_{text.replace('+', '_')}.png"
    fig.savefig(HERE / out, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"saved {out}")
