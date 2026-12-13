"""cPCA with a context background on all 684 Petri records, swept over alpha; scored exactly as 33 scores LEACE.

cPCA: project the centred embeddings onto the top-k eigenvectors of
    C_total - alpha * C_between,      C_between = sum_c (n_c / n) (mu_c - mu)(mu_c - mu)^T
where the classes c are the 7 domains or the 146 Petri scenarios (no pooling of single-record scenarios, as 33).
alpha = 0 is plain PCA, alpha = 1 is within-class PCA, alpha > 1 penalises between-class directions.
Fitted on all 684 with context labels only (no cause labels).

Main tables: k = 5 (22's and 24's k), alpha in ALPHAS. Sensitivity: k in KS, NN statistics only.
Raw and LEACE (33's settings: Ledoit-Wolf shrinkage, full dimension) are recomputed here for the comparison.
Null: the same cPCA with the background labels shuffled (5 draws, mean).

Statistics (as 33, in the projected space):
  - k-means ARI vs cause (k = 4), domain (k = 7), Petri scenario (k = 146): mean ± sd over 5 seeds.
  - NN macro same cause (chance 25%), own conversation barred and own script family barred, against cause
    shuffled within Petri scenario (200 shuffles, mean / p95; same shuffles as 33 and 24).
  - NN same domain / same Petri scenario (own conversation barred).
"""
import json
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
ALPHAS = [0.0, 0.5, 1.0, 2.0, 5.0, 20.0]
K_MAIN, KS = 5, [3, 5, 20, 50]
A_MAP = 2.0   # alpha drawn in the maps: the strongest background removal that still beats the cause null (see tldr)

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
print(f"{N} records, {len(set(dom))} domains, {len(set(raw))} Petri scenarios, {len(set(fam))} script families")

TEXTS = {"response": lambda r: r["response"], "prompt+response": lambda r: r["prompt"] + "\n\n" + r["response"]}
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
rng = np.random.default_rng(SEED)
rng_plot = np.random.default_rng(SEED)   # separate stream, so drawing does not change the statistics


def l2(a):
    n = np.linalg.norm(a, axis=1, keepdims=True)
    return a / np.where(n == 0, 1, n)


def leace(X, labels, gamma):
    """LEACE as 33."""
    n, d = X.shape
    Xc = X - X.mean(axis=0)
    u = np.unique(labels)
    Z = (labels[:, None] == u[None, :]).astype(float)
    Zc = Z - Z.mean(axis=0)
    _, S, Vt = np.linalg.svd(Xc, full_matrices=False)
    keep = S > S.max() * 1e-8
    S, Vt = S[keep], Vt[keep]
    lam = S ** 2 / n
    iso = lam.sum() / d
    e_in, e_out = (1 - gamma) * lam + gamma * iso, gamma * iso

    def apply(M, a_in, a_out):
        c = Vt @ M
        return Vt.T @ (c * a_in[:, None]) + a_out * (M - Vt.T @ c)

    U, s, _ = np.linalg.svd(apply(Xc.T @ Zc / n, e_in ** -0.5, e_out ** -0.5), full_matrices=False)
    U = U[:, s > s.max() * 1e-8]
    A = apply(U, e_in ** 0.5, e_out ** 0.5) @ apply(U, e_in ** -0.5, e_out ** -0.5).T
    return Xc - Xc @ A.T


def between_cov(X, g):
    mu = X.mean(axis=0)
    C = np.zeros((X.shape[1],) * 2)
    for v in np.unique(g):
        m = g == v
        d_ = X[m].mean(axis=0) - mu
        C += m.mean() * np.outer(d_, d_)
    return C


def cpca_dirs(Ct, Cb, alpha, k):
    w, V = np.linalg.eigh(Ct - alpha * Cb)
    return V[:, np.argsort(w)[::-1][:k]].T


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


WITHIN = [within_perm(cause, raw) for _ in range(N_PERM)]   # same stream as 33 / 24


def km_ari(E, y):
    v = [adjusted_rand_score(y, KMeans(len(set(y)), n_init=10, random_state=s).fit_predict(E)) for s in KM_SEEDS]
    return float(np.mean(v)), float(np.std(v))


def score(E, ari=True):
    E = l2(E)
    S = E @ E.T
    out = {}
    for tag, bar in BAR.items():
        nn = np.where(bar, -np.inf, S).argmax(axis=1)
        mac = lambda y: np.mean([(y[nn] == y)[y == c].mean() for c in CAUSES])
        w = [mac(y) for y in WITHIN]
        out[f"nn_{tag}"], out[f"wmean_{tag}"], out[f"p95_{tag}"] = mac(cause), np.mean(w), np.percentile(w, 95)
        out[f"dom_{tag}"], out[f"scen_{tag}"] = (dom[nn] == dom).mean(), (raw[nn] == raw).mean()
    if ari:
        out["ari_cause"], out["ari_dom"], out["ari_scen"] = km_ari(E, cause), km_ari(E, dom), km_ari(E, raw)
    return out


def row(name, r):
    a = lambda k: f"{r[k][0]:.3f} ± {r[k][1]:.3f}" if isinstance(r[k], tuple) else f"{r[k]:.3f}"
    return (f"| {name} | {a('ari_cause')} | {a('ari_dom')} | {a('ari_scen')} | {r['nn_conv']:.1%} ({r['wmean_conv']*100:.1f} / {r['p95_conv']*100:.1f}) | "
            f"{r['nn_fam']:.1%} ({r['wmean_fam']*100:.1f} / {r['p95_fam']*100:.1f}) | {r['dom_conv']:.1%} | {r['scen_conv']:.1%} |")


def top2(E):
    Ec = E - E.mean(axis=0)
    _, S, Vt = np.linalg.svd(Ec, full_matrices=False)
    return Ec @ Vt[:2].T, (S[:2] ** 2).sum() / (S ** 2).sum()


INK, MUTED = "#0b0b0b", "#52514e"
DCOL = dict(zip(DOMS, ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#6250d6", "#8a8984"]))
CCOL = dict(zip(CAUSES, ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]))


def draw(text, spaces, titles, res):
    """33's figure: each column is one space (its top two PCs), drawn twice, coloured by domain and by cause."""
    fig, axes = plt.subplots(2, 3, figsize=(19, 10.8))
    for c_, (name, E) in enumerate(spaces.items()):
        Z2, ev = top2(E)
        r = res[name]
        stats = [(dom, DCOL, "domain", f"k-means ARI domain {r['ari_dom'][0]:.2f} · Petri scenario {r['ari_scen'][0]:.2f}\n"
                                         f"NN same domain {r['dom_conv']:.0%} · same scenario {r['scen_conv']:.0%}"),
                 (cause, CCOL, "cause", f"k-means ARI cause {r['ari_cause'][0]:.3f} · NN same cause {r['nn_conv']:.1%} "
                                        f"(shuffle p95 {r['p95_conv']:.1%})\nfamily barred {r['nn_fam']:.1%} (p95 {r['p95_fam']:.1%})")]
        for r_, (lab, cmap, what, stat) in enumerate(stats):
            ax = axes[r_, c_]
            order = rng_plot.permutation(N)
            ax.scatter(Z2[order, 0], Z2[order, 1], c=[cmap[v] for v in lab[order]], s=16, alpha=0.8, edgecolors="white", linewidths=0.3)
            ax.set_title(f"{titles[name]}, coloured by {what}\n{stat}", loc="left", fontsize=9.3, color=INK)
            ax.set_xlabel("PC1", color=MUTED); ax.set_ylabel("PC2", color=MUTED)
            ax.tick_params(colors=MUTED)
            for sp in ["top", "right"]:
                ax.spines[sp].set_visible(False)
            if c_ == 2:
                h = [plt.Line2D([], [], marker="o", ls="", color=cmap[v], label=f"{v} ({(lab == v).sum()})") for v in cmap]
                ax.legend(handles=h, loc="center left", bbox_to_anchor=(1.01, 0.5), frameon=False, fontsize=8.5, title=what, alignment="left")
        print(f"  map, {name}: the 2-D map shows {ev:.1%} of that space's variance")
    fig.suptitle(f"Petri records (684), bge-m3, text = {text}: raw vs cPCA (α = {A_MAP:g}, k = {K_MAIN}), top two principal components of each space.\n"
                 "Each column is one map shown twice; statistics are computed in the full space of that column. NN same cause is the macro mean "
                 "over 4 causes (chance 25%), own conversation barred.", x=0.01, ha="left", color=INK, fontsize=11)
    fig.tight_layout()
    out = f"raw_vs_cpca_{text.replace('+', '_')}.png"
    fig.savefig(HERE / out, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"saved {out}")


HEAD = ("| space | ARI cause | ARI domain | ARI Petri scenario | NN same cause, conv barred (shuffle mean / p95) | "
        "NN same cause, family barred (shuffle mean / p95) | NN same domain | NN same Petri scenario |\n|---|---|---|---|---|---|---|---|")

for text, X in EMB.items():
    g_lw = float(LedoitWolf().fit(X).shrinkage_)
    Xc = X - X.mean(axis=0)
    Ct = Xc.T @ Xc / N
    BG = {"domain": dom, "Petri scenario": raw}
    Cb = {b: between_cov(X, g) for b, g in BG.items()}
    print(f"\n===== text = {text} =====")
    for b in BG:
        print(f"between-{b} share of total variance: {np.trace(Cb[b]) / np.trace(Ct):.1%}")
    print("\n" + HEAD)
    r_raw = score(X)
    spaces, titles, res = {"raw": X}, {"raw": "Raw embeddings"}, {"raw": r_raw}
    print(row("raw", r_raw), flush=True)
    for b, g in BG.items():
        print(row(f"LEACE {b} (γ = LW)", score(leace(X, g, g_lw))), flush=True)
    for b in BG:
        for a in ALPHAS:
            V = cpca_dirs(Ct, Cb[b], a, K_MAIN)
            share = np.trace(V @ Cb[b] @ V.T) / np.trace(V @ Ct @ V.T)
            r = score(Xc @ V.T)
            print(row(f"cPCA {b}-bg, α = {a:g}, k = {K_MAIN} (bg share of kept var {share:.0%})", r), flush=True)
            if a == A_MAP:
                spaces[b], res[b] = Xc @ V.T, r
                titles[b] = f"After cPCA, {b} background (α = {a:g}, k = {K_MAIN})"
    draw(text, spaces, titles, res)
    # null: background labels shuffled
    for b, g in BG.items():
        for a in [1.0, 2.0, 5.0]:
            rs = [score(Xc @ cpca_dirs(Ct, between_cov(X, rng.permutation(g)), a, K_MAIN).T) for _ in range(N_NULL)]
            m = {k: (float(np.mean([r[k][0] for r in rs])), float(np.mean([r[k][1] for r in rs]))) if isinstance(rs[0][k], tuple)
                 else float(np.mean([r[k] for r in rs])) for k in rs[0]}
            print(row(f"null: cPCA shuffled {b} labels, α = {a:g}, k = {K_MAIN}", m), flush=True)

    # sensitivity to k: NN only
    for b in BG:
        for stat, title in [("cause", "NN same cause, family barred (points above shuffle p95)"), ("ctx", "NN same domain / same Petri scenario")]:
            print(f"\nk sensitivity, {b} background, {text}: {title}")
            print("| k | " + " | ".join(f"α = {a:g}" for a in ALPHAS) + " |\n|---|" + "---|" * len(ALPHAS))
            for k in KS:
                cells = []
                for a in ALPHAS:
                    r = score(Xc @ cpca_dirs(Ct, Cb[b], a, k).T, ari=False)
                    cells.append(f"{r['nn_fam']:.1%} ({(r['nn_fam'] - r['p95_fam']) * 100:+.1f})" if stat == "cause"
                                 else f"{r['dom_conv']:.0%} / {r['scen_conv']:.0%}")
                print(f"| {k} | " + " | ".join(cells) + " |", flush=True)
