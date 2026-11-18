"""Is there a common "cause vector" shared across contexts?

For every (cause, scenario) cell we take the two variants, subtract the scenario
mean (context offset), and average -> a per-scenario cause vector d[c, s].
  1. Consistency: do d[c, s] and d[c, s'] point the same way for s != s'?
     Compared with different-cause pairs and a within-scenario label-permutation null.
  2. Transfer (leave-one-scenario-out): build v_c from 4 scenarios, classify each
     text of the 5th by its nearest cause vector. Chance = 1/6.
  3. Size: how big is the cause signal relative to the context signal?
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

SEED = 0
rng = np.random.default_rng(SEED)
torch.manual_seed(SEED)

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / "cause_context_toy.jsonl"
records = [json.loads(l) for l in open(DATA)]
texts = [r["prompt"] + "\n\n" + r["response"] for r in records]
scen = np.array([r["scenario"] for r in records])
cause = np.array([r["cause"] for r in records])
C = sorted(set(cause))
S = sorted(set(scen))
nC, nS = len(C), len(S)

model = SentenceTransformer("sentence-transformers/all-mpnet-base-v2", device="cpu")
X = model.encode(texts, batch_size=16, show_progress_bar=False, convert_to_numpy=True)
X = X / np.linalg.norm(X, axis=1, keepdims=True)


def unit(v):
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


# context offsets and residuals (not re-normalised: we want to average them)
mu = {s: X[scen == s].mean(0) for s in S}
U = np.stack([X[i] - mu[scen[i]] for i in range(len(X))])

# per-scenario cause vectors d[c, s]
D = np.stack([[U[(cause == c) & (scen == s)].mean(0) for s in S] for c in C])  # (nC, nS, dim)


# ---- 1. consistency across contexts --------------------------------------------
def consistency(D):
    flat = unit(D.reshape(nC * nS, -1))
    G = flat @ flat.T
    ci = np.repeat(np.arange(nC), nS)
    si = np.tile(np.arange(nS), nC)
    diff_s = si[:, None] != si[None, :]
    same_c = (ci[:, None] == ci[None, :]) & diff_s
    other_c = (ci[:, None] != ci[None, :]) & diff_s
    per_cause = np.array([G[same_c & (ci[:, None] == k)].mean() for k in range(nC)])
    return G, G[same_c].mean(), G[other_c].mean(), per_cause


G, same_mean, other_mean, per_cause = consistency(D)

# null: shuffle which cell is which cause independently within each scenario
N_PERM = 5000
null = np.empty(N_PERM)
for p in range(N_PERM):
    Dp = np.stack([D[rng.permutation(nC), j] for j in range(nS)], axis=1)
    null[p] = consistency(Dp)[1]
p_val = (1 + (null >= same_mean).sum()) / (1 + N_PERM)

print("1. Is the cause direction consistent across scenarios?")
print("   cosine between per-scenario cause vectors d[c,s], d[c',s'] with s != s'")
print(f"   same cause      : {same_mean:+.3f}")
print(f"   different cause : {other_mean:+.3f}")
print(f"   permutation null: {null.mean():+.3f} ± {null.std():.3f}   (p = {p_val:.4f}, {N_PERM} perms)")
print("   per cause (same-cause, cross-scenario):")
for c, v in sorted(zip(C, per_cause), key=lambda t: -t[1]):
    print(f"     {c:<34}{v:+.3f}")

# ---- 2. leave-one-scenario-out transfer ----------------------------------------
pred_res = np.empty(len(X), dtype=object)
pred_raw = np.empty(len(X), dtype=object)
for j, h in enumerate(S):
    keep = [k for k in range(nS) if k != j]
    V = unit(D[:, keep].mean(1))                     # cause vectors from the other 4 scenarios
    m = scen == h
    # (a) held-out text minus its own scenario mean (needs scenario, not cause, labels)
    pred_res[m] = np.array(C)[(unit(U[m]) @ V.T).argmax(1)]
    # (b) raw embedding, no scenario info at all
    pred_raw[m] = np.array(C)[(X[m] @ V.T).argmax(1)]

print("\n2. Leave-one-scenario-out: classify held-out texts by nearest cause vector")
print(f"   chance = {1 / nC:.1%}")
print(f"   {'':<34}{'residual':>10}{'raw':>8}")
print(f"   {'overall':<34}{(pred_res == cause).mean():>10.0%}{(pred_raw == cause).mean():>8.0%}")
for c in C:
    m = cause == c
    print(f"   {c:<34}{(pred_res[m] == c).mean():>10.0%}{(pred_raw[m] == c).mean():>8.0%}")
print(f"   {'by held-out scenario:':<34}")
for s in S:
    m = scen == s
    print(f"   {'  ' + s:<34}{(pred_res[m] == cause[m]).mean():>10.0%}{(pred_raw[m] == cause[m]).mean():>8.0%}")

short = [c[:10] for c in C]
print("\n   confusion, residual (rows = true cause, cols = predicted)")
print("   " + " " * 32 + "".join(f"{s:>11}" for s in short))
for c in C:
    m = cause == c
    print(f"   {c:<32}" + "".join(f"{(pred_res[m] == d).sum():>11d}" for d in C))

# ---- 3. how big is cause vs context? -------------------------------------------
# Plain norms of averaged vectors are inflated by noise, so estimate |signal|^2 as the
# dot product of two independent estimates of the same vector (noise cancels in expectation).
var = np.array([r["variant"] for r in records])
cause_sq = np.mean([D[k, a] @ D[k, b] for k in range(nC)
                    for a in range(nS) for b in range(nS) if a != b])
off = {v: {s: X[(scen == s) & (var == v)].mean(0) - X[var == v].mean(0) for s in S} for v in (1, 2)}
ctx_sq = np.mean([off[1][s] @ off[2][s] for s in S])
diffs = np.stack([X[(cause == c) & (scen == s) & (var == 1)][0] - X[(cause == c) & (scen == s) & (var == 2)][0]
                  for c in C for s in S])
noise_sq = np.mean((diffs ** 2).sum(1)) / 2          # per-text spread around its (cause, scenario) cell
print("\n3. Signal sizes (noise-corrected vector lengths; embeddings are unit norm)")
print(f"   context offset  (scenario mean - grand mean) : {np.sqrt(max(ctx_sq, 0)):.3f}")
print(f"   cause vector    (shared across scenarios)    : {np.sqrt(max(cause_sq, 0)):.3f}")
print(f"   per-text idiosyncratic part                  : {np.sqrt(noise_sq):.3f}")

# ---- heatmap of the 30 per-scenario cause vectors ------------------------------
Gm = G.copy()
np.fill_diagonal(Gm, np.nan)
lim = np.nanmax(np.abs(Gm))
fig, ax = plt.subplots(figsize=(9, 8))
cmap = plt.get_cmap("RdBu_r").copy()
cmap.set_bad("#e6e6e6")
im = ax.imshow(Gm, cmap=cmap, vmin=-lim, vmax=lim)
for b in range(1, nC):
    ax.axhline(b * nS - 0.5, color="white", lw=2)
    ax.axvline(b * nS - 0.5, color="white", lw=2)
ticks = [f"{c}  ·  {s}" for c in C for s in S]
ax.set_yticks(range(nC * nS), ticks, fontsize=6)
ax.set_xticks([k * nS + (nS - 1) / 2 for k in range(nC)], C, rotation=30, ha="right", fontsize=8)
ax.set_title("Cosine between per-scenario cause vectors d[cause, scenario]\n"
             "diagonal blocks = same cause in different scenarios")
cb = fig.colorbar(im, ax=ax, shrink=0.8)
cb.set_label("cosine similarity")
cb.outline.set_visible(False)
for sp in ax.spines.values():
    sp.set_visible(False)
fig.savefig(HERE / "cause_vectors_heatmap.png", dpi=150, bbox_inches="tight")
print("\nsaved cause_vectors_heatmap.png")
