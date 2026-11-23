"""Experiment 01 repeated on real CHIVE data (chive_cause_context.jsonl, 40 records).

Raw space      : L2-normalised all-mpnet-base-v2 embeddings of some text built from each record.
Residual space : each embedding minus the mean embedding of its scenario, re-L2-normalised.

Text variants (all run): last_user + response (main), prompt + response (memo default; the
transcripts overflow mpnet's 384-token window), response only.
Residual variants: coarse `scenario` (5) and fine `context_detail` (12).
Chance levels: labels shuffled 1000x, every metric recomputed on the fixed embedding space.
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
KM_SEEDS = range(10)
N_PERM = 1000

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / "chive_cause_context.jsonl"
records = [json.loads(l) for l in open(DATA)]
N = len(records)
cause = np.array([r["cause"] for r in records])
scen = np.array([r["scenario"] for r in records])
fine = np.array([r["context_detail"] for r in records])
# a fine context with one record would subtract itself to zero: merge it into the largest
# fine context of the same coarse scenario (coding->politics_facts, public_safety and
# terminal_agent->workplace_ops, personal_finance->personal_family)
_cnt = {f: (fine == f).sum() for f in set(fine)}
_scen = [r["scenario"] for r in records]
_largest = {s: max({f for f, s2 in zip(fine, _scen) if s2 == s}, key=lambda f: _cnt[f]) for s in set(_scen)}
fine = np.array([f if _cnt[f] > 1 else _largest[s] for f, s in zip(fine, _scen)])
misinterp = np.array(["misinterpretation" in r["chive_categories"] for r in records])
CAUSES, SCENS = sorted(set(cause)), sorted(set(scen))
K = len(CAUSES)

TEXTS = {
    "last_user+response": [r["last_user"] + "\n\n" + r["response"] for r in records],
    "prompt+response": [r["prompt"] + "\n\n" + r["response"] for r in records],
    "response": [r["response"] for r in records],
}

model = SentenceTransformer("sentence-transformers/all-mpnet-base-v2", device="cpu")
tok = model.tokenizer
print(f"N={N}  causes={K}  scenarios={len(SCENS)}  fine contexts={len(set(fine))}  "
      f"mpnet max_seq_length={model.max_seq_length}")
for name, T in TEXTS.items():
    n = np.array([len(tok(t)["input_ids"]) for t in T])
    print(f"  {name:<20} tokens median {int(np.median(n)):>5}   fit in window: {(n <= model.max_seq_length).sum()}/{N}")


def l2(a):
    return a / np.linalg.norm(a, axis=1, keepdims=True)


def residual(X, groups):
    R = X.copy()
    for g in np.unique(groups):
        m = groups == g
        R[m] = X[m] - X[m].mean(axis=0)
    return l2(R)


rng = np.random.default_rng(SEED)
PERMS = [rng.permutation(N) for _ in range(N_PERM)]


def space_stats(E):
    """Everything label-independent about a space: k-means labels per seed, NN index, sims."""
    S = E @ E.T
    np.fill_diagonal(S, -np.inf)
    km = [KMeans(n_clusters=K, n_init=10, random_state=s).fit_predict(E) for s in KM_SEEDS]
    return dict(km=km, nn=S.argmax(axis=1), S=np.where(np.isinf(S), np.nan, S))


def score(st, yc, ys):
    km_c = [adjusted_rand_score(yc, l) for l in st["km"]]
    km_s = [adjusted_rand_score(ys, l) for l in st["km"]]
    nn = st["nn"]
    same_c, same_s = yc[nn] == yc, ys[nn] == ys
    mc = (yc[:, None] == yc[None, :]) & (ys[:, None] != ys[None, :])
    ms = (ys[:, None] == ys[None, :]) & (yc[:, None] != yc[None, :])
    S = st["S"]
    simc = np.array([np.nanmean(S[i, mc[i]]) if mc[i].any() else np.nan for i in range(N)])
    sims = np.array([np.nanmean(S[i, ms[i]]) if ms[i].any() else np.nan for i in range(N)])
    ok = ~np.isnan(simc) & ~np.isnan(sims)
    return dict(ari_c=np.mean(km_c), ari_c_sd=np.std(km_c), ari_s=np.mean(km_s), ari_s_sd=np.std(km_s),
                nn_c=same_c.mean(), nn_s=same_s.mean(), nn_neither=(~same_c & ~same_s).mean(),
                sim_c=np.nanmean(simc), sim_s=np.nanmean(sims), frac_c_gt_s=(simc[ok] > sims[ok]).mean())


def null(st, yc, ys, keys=("ari_c", "ari_s", "nn_c", "nn_s")):
    """Shuffle cause and scenario labels jointly (keeps their pairing) over the fixed space."""
    vals = {k: [] for k in keys}
    for p in PERMS:
        sc = score_light(st, yc[p], ys[p])
        for k in keys:
            vals[k].append(sc[k])
    return {k: (np.mean(v), np.percentile(v, 95)) for k, v in vals.items()}


def score_light(st, yc, ys):
    nn = st["nn"]
    return dict(ari_c=np.mean([adjusted_rand_score(yc, l) for l in st["km"][:3]]),
                ari_s=np.mean([adjusted_rand_score(ys, l) for l in st["km"][:3]]),
                nn_c=(yc[nn] == yc).mean(), nn_s=(ys[nn] == ys).mean())


results, stats_keep, emb_keep = {}, {}, {}
for tname, T in TEXTS.items():
    X = l2(model.encode(T, batch_size=8, show_progress_bar=False, convert_to_numpy=True))
    spaces = {"raw": X, "resid_scenario": residual(X, scen), "resid_fine": residual(X, fine)}
    for sname, E in spaces.items():
        st = space_stats(E)
        results[(tname, sname)] = score(st, cause, scen)
        results[(tname, sname)]["null"] = null(st, cause, scen)
        nn = st["nn"]
        mi = misinterp
        results[(tname, sname)]["misinterp_nn"] = (mi[nn][mi]).mean()
        stats_keep[(tname, sname)] = st
        emb_keep[(tname, sname)] = E
    print(f"done {tname}", flush=True)

# chance for the CHIVE-tag check: P(NN of a misinterp record is misinterp) if NN were random
p_mi = (misinterp.sum() - 1) / (N - 1)

# ---------- report ----------
print("\nMain table (scored against hand-labelled cause and coarse scenario).")
print("null = shuffled labels: mean / 95th percentile")
hdr = f"{'text':<20}{'space':<16}{'ARI cause':>16}{'ARI scen':>16}{'NN cause':>10}{'NN scen':>9}{'NN neither':>11}"
print(hdr)
for (t, s), r in results.items():
    print(f"{t:<20}{s:<16}{r['ari_c']:>9.3f} ±{r['ari_c_sd']:.2f}{r['ari_s']:>9.3f} ±{r['ari_s_sd']:.2f}"
          f"{r['nn_c']:>10.1%}{r['nn_s']:>9.1%}{r['nn_neither']:>11.1%}")
n0 = results[("last_user+response", "raw")]["null"]
print(f"{'null (any space)':<36}{n0['ari_c'][0]:>9.3f} (p95 {n0['ari_c'][1]:.3f})"
      f"{n0['ari_s'][0]:>6.3f} (p95 {n0['ari_s'][1]:.3f})")
print("\nNull NN rates per space (mean / p95):")
for (t, s), r in results.items():
    nl = r["null"]
    print(f"  {t:<20}{s:<16} NN cause {nl['nn_c'][0]:.1%} / {nl['nn_c'][1]:.1%}   "
          f"NN scen {nl['nn_s'][0]:.1%} / {nl['nn_s'][1]:.1%}   ARI cause p95 {nl['ari_c'][1]:.3f}")

print("\nSimilarity: sim_cause (same cause, other scenario) vs sim_scen (same scenario, other cause)")
for (t, s), r in results.items():
    print(f"  {t:<20}{s:<16} sim_cause {r['sim_c']:>7.3f}  sim_scen {r['sim_s']:>7.3f}  "
          f"frac sim_cause>sim_scen {r['frac_c_gt_s']:.0%}")

print(f"\nCHIVE tag check: NN of a 'misinterpretation' record is also tagged misinterpretation "
      f"(n={misinterp.sum()}, chance {p_mi:.1%})")
for (t, s), r in results.items():
    print(f"  {t:<20}{s:<16} {r['misinterp_nn']:.1%}")

MAIN = ("last_user+response", "resid_scenario")
for key in [("last_user+response", "raw"), MAIN, ("response", "resid_scenario")]:
    nn = stats_keep[key]["nn"]
    print(f"\n{key[0]} / {key[1]}: nearest neighbour by cause (n=8 each)")
    print(f"  {'cause':<22}{'same cause':>11}{'same scen':>11}{'neither':>9}")
    for c in CAUSES:
        m = cause == c
        nc, ns = cause[nn[m]] == c, scen[nn[m]] == scen[m]
        print(f"  {c:<22}{nc.mean():>11.0%}{ns.mean():>11.0%}{(~nc & ~ns).mean():>9.0%}")
    print("  cause of nearest neighbour (rows = record's cause):")
    print(" " * 24 + "".join(f"{c[:9]:>11}" for c in CAUSES))
    for c in CAUSES:
        tgt = cause[nn[cause == c]]
        print(f"  {c:<22}" + "".join(f"{(tgt == d).sum():>11d}" for d in CAUSES))

# ---------- PCA plot: main text, raw vs residual ----------
COL = dict(zip(CAUSES, ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4"]))
MRK = dict(zip(SCENS, ["o", "s", "^", "D", "P"]))
INK, MUTED = "#0b0b0b", "#52514e"
fig, axes = plt.subplots(1, 2, figsize=(12, 5.2))
for ax, s, title in zip(axes, ["raw", "resid_scenario"], ["Raw", "Residual (scenario mean removed)"]):
    E = emb_keep[("last_user+response", s)]
    P = PCA(n_components=2, random_state=SEED).fit(E)
    Z = P.transform(E)
    for i in range(N):
        ax.scatter(Z[i, 0], Z[i, 1], c=COL[cause[i]], marker=MRK[scen[i]], s=70,
                   edgecolors="white", linewidths=1.2)
    r = results[("last_user+response", s)]
    ax.set_title(f"{title}\nARI cause {r['ari_c']:.2f} · scenario {r['ari_s']:.2f}",
                 loc="left", fontsize=10, color=INK)
    ev = P.explained_variance_ratio_
    ax.set_xlabel(f"PC1 ({ev[0]:.0%})", color=MUTED)
    ax.set_ylabel(f"PC2 ({ev[1]:.0%})", color=MUTED)
    ax.tick_params(colors=MUTED)
    for sp in ["top", "right"]:
        ax.spines[sp].set_visible(False)
hc = [plt.Line2D([], [], marker="o", ls="", color=COL[c], label=c) for c in CAUSES]
hs = [plt.Line2D([], [], marker=MRK[s], ls="", color="#8a8984", label=s) for s in SCENS]
fig.legend(handles=hc + hs, loc="lower center", ncol=5, frameon=False, fontsize=8.5,
           bbox_to_anchor=(0.5, -0.12))
fig.suptitle("CHIVE records, text = last_user + response (colour = cause, marker = scenario)",
             x=0.01, ha="left", color=INK)
fig.tight_layout()
fig.savefig(HERE / "pca_last_user_response.png", dpi=150, bbox_inches="tight")
print("\nsaved pca_last_user_response.png")
