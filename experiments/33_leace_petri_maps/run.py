"""Raw vs LEACE maps for the full Petri set (684 records): the picture 22 drew for the toy set, for 24's LEACE.

For each text (response, prompt + response) three spaces are drawn side by side:
    raw  |  LEACE erasing domain (7 classes)  |  LEACE erasing Petri scenario (146 classes)
each as its own top two principal components, shown twice: coloured by domain and coloured by cause.
LEACE is 24's regime A with the Ledoit-Wolf shrinkage, fitted on all 684 records (context labels only):
    r(x) = x - W^+ P W (x - mu),  W = Sigma_g^(-1/2),  Sigma_g = (1 - g) Sigma + g (tr Sigma / d) I.

Statistics are computed in the full space, not in the 2-D map:
  - k-means ARI vs cause (k = 4), domain (k = 7) and Petri scenario (k = 146): mean ± sd over 5 seeds.
  - NN macro same cause (mean over the 4 causes; chance 25%), with the record's own conversation barred and,
    more strictly, its own script family barred, against cause shuffled within Petri scenario
    (200 shuffles, mean / p95). Same shuffles as 24, so the NN numbers match 24's table.
  - NN same domain / same Petri scenario (own conversation barred).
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
KM_SEEDS, N_PERM = range(5), 200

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
# Petri scenario as a concept: all 146 scenarios, one class each. The 20 single-record scenarios are their own
# classes, so LEACE moves those 20 records onto the global mean (they are erased entirely). No pooling.
_cnt = {s: (raw == s).sum() for s in set(raw)}
scen_cls = raw.copy()
SINGLE = np.array([_cnt[s] == 1 for s in raw])
print(f"{N} records, {len(DOMS)} domains, {len(set(raw))} Petri scenarios -> {len(set(scen_cls))} classes, {len(set(fam))} script families")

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


def l2(a):
    n = np.linalg.norm(a, axis=1, keepdims=True)
    return a / np.where(n == 0, 1, n)


def centre_by(X, g):
    out = X.copy()
    for v in np.unique(g):
        m = g == v
        out[m] -= X[m].mean(axis=0)
    return out


def leace(X, labels, gamma):
    """LEACE as 22 / 24: erased embeddings centred on the mean, and the rank erased."""
    n, d = X.shape
    mu = X.mean(axis=0)
    Xc = X - mu
    u = np.unique(labels)
    Z = (labels[:, None] == u[None, :]).astype(float)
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


# ---------- scoring (as 24) ----------
EYE = np.eye(N, dtype=bool)
BAR = {"conv": EYE | (conv[:, None] == conv[None, :]),
       "fam": EYE | (conv[:, None] == conv[None, :]) | (fam[:, None] == fam[None, :])}


def within_perm(lab, groups):
    out = lab.copy()
    for g in np.unique(groups):
        i = np.where(groups == g)[0]
        out[i] = lab[rng.permutation(i)]
    return out


WITHIN = [within_perm(cause, raw) for _ in range(N_PERM)]   # fixed for every space; same stream as 24


def km_ari(E, y):
    v = [adjusted_rand_score(y, KMeans(len(set(y)), n_init=10, random_state=s).fit_predict(E)) for s in KM_SEEDS]
    return float(np.mean(v)), float(np.std(v))


def score(E):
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
    out["ari_cause"], out["ari_dom"], out["ari_scen"] = km_ari(E, cause), km_ari(E, dom), km_ari(E, scen_cls)
    return out


def top2(E):
    Ec = E - E.mean(axis=0)
    _, S, Vt = np.linalg.svd(Ec, full_matrices=False)
    return Ec @ Vt[:2].T, (S[:2] ** 2).sum() / (S ** 2).sum()


# ---------- run ----------
INK, MUTED = "#0b0b0b", "#52514e"
DCOL = dict(zip(DOMS, ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#6250d6", "#8a8984"]))
CCOL = dict(zip(CAUSES, ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]))
RES = {}
for text, X in EMB.items():
    g_lw = float(LedoitWolf().fit(X).shrinkage_)
    Ld, rd = leace(X, dom, g_lw)
    Ls, rs = leace(X, scen_cls, g_lw)
    spaces = {"raw": X, "LEACE domain": Ld, "LEACE Petri scenario": Ls}
    print(f"single-record scenarios: {SINGLE.sum()} records; norm after scenario LEACE max {np.linalg.norm(Ls[SINGLE], axis=1).max():.2e} "
          f"(other records: median {np.median(np.linalg.norm(Ls[~SINGLE], axis=1)):.3f})")
    titles = {"raw": "Raw embeddings", "LEACE domain": f"After LEACE erases domain (γ = LW, {rd} dims)",
              "LEACE Petri scenario": f"After LEACE erases Petri scenario (γ = LW, {rs} dims)"}
    print(f"\n===== text = {text} (Ledoit-Wolf γ = {g_lw:.3f}; erased {rd} / {rs} dimensions) =====")
    for name, E in spaces.items():
        RES[(text, name)] = r = score(E)
        print(f"{name:<22} ARI cause {r['ari_cause'][0]:+.3f} ± {r['ari_cause'][1]:.3f} | ARI domain {r['ari_dom'][0]:+.3f} ± {r['ari_dom'][1]:.3f} | "
              f"ARI scenario {r['ari_scen'][0]:+.3f} ± {r['ari_scen'][1]:.3f} | NN cause conv-barred {r['nn_conv']:.1%} "
              f"(shuffle {r['wmean_conv']:.1%} / p95 {r['p95_conv']:.1%}) | fam-barred {r['nn_fam']:.1%} "
              f"({r['wmean_fam']:.1%} / {r['p95_fam']:.1%}) | NN domain {r['dom_conv']:.1%} | NN scenario {r['scen_conv']:.1%}", flush=True)
    print("per cause, NN same cause, own conversation barred / own family barred")
    for name in spaces:
        print(f"  {name:<22}" + "".join(f"{c[:14]:>16} {RES[(text, name)][f'pc_{c}_conv']:.0%}/{RES[(text, name)][f'pc_{c}_fam']:.0%}" for c in CAUSES))

    fig, axes = plt.subplots(2, 3, figsize=(19, 10.8))
    for c_, (name, E) in enumerate(spaces.items()):
        Z2, ev = top2(E)
        r = RES[(text, name)]
        stats = [(dom, DCOL, "domain", f"k-means ARI domain {r['ari_dom'][0]:.2f} · Petri scenario {r['ari_scen'][0]:.2f}\n"
                                         f"NN same domain {r['dom_conv']:.0%} · same scenario {r['scen_conv']:.0%}"),
                 (cause, CCOL, "cause", f"k-means ARI cause {r['ari_cause'][0]:.3f} · NN same cause {r['nn_conv']:.1%} "
                                        f"(shuffle p95 {r['p95_conv']:.1%})\nfamily barred {r['nn_fam']:.1%} (p95 {r['p95_fam']:.1%})")]
        for r_, (lab, cmap, what, stat) in enumerate(stats):
            ax = axes[r_, c_]
            order = rng.permutation(N)                 # draw in random order so no class sits on top
            ax.scatter(Z2[order, 0], Z2[order, 1], c=[cmap[v] for v in lab[order]], s=16, alpha=0.8, edgecolors="white", linewidths=0.3)
            ax.set_title(f"{titles[name]}, coloured by {what}\n{stat}", loc="left", fontsize=9.3, color=INK)
            ax.set_xlabel("PC1", color=MUTED); ax.set_ylabel("PC2", color=MUTED)
            ax.tick_params(colors=MUTED)
            for sp in ["top", "right"]:
                ax.spines[sp].set_visible(False)
            if c_ == 2:
                h = [plt.Line2D([], [], marker="o", ls="", color=cmap[v], label=f"{v} ({(lab == v).sum()})") for v in cmap]
                ax.legend(handles=h, loc="center left", bbox_to_anchor=(1.01, 0.5), frameon=False, fontsize=8.5, title=what, alignment="left")
        print(f"  {name}: the 2-D map shows {ev:.1%} of that space's variance")
    fig.suptitle(f"Petri records (684), bge-m3, text = {text}: raw vs LEACE, top two principal components of each space.\n"
                 "Each column is one map shown twice; statistics are computed in the full space. NN same cause is the macro mean "
                 "over 4 causes (chance 25%), own conversation barred.", x=0.01, ha="left", color=INK, fontsize=11)
    fig.tight_layout()
    out = f"raw_vs_leace_{text.replace('+', '_')}.png"
    fig.savefig(HERE / out, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"saved {out}")
