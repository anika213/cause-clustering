"""Remove the scenario from response embeddings using each record's opening, not scenario labels.

Scenario text  = system prompt + first user message (toy: the whole prompt).
Behaviour text = the response (what gets clustered).
Methods (no labels used to build any of them):
  subspace_k    : PCA on all scenario-text embeddings; project the top-k directions out of
                  every behaviour embedding.
  neighbours_k  : subtract the mean behaviour embedding of the k records with the most
                  similar scenario text (self excluded).
  own_proj      : remove each behaviour embedding's component along its own scenario-text embedding.
References: raw behaviour embedding; oracle = subtract scenario-label mean (= 01 / 06).
Main settings fixed in advance: subspace k=4, neighbours k=5, scenario text = system + first user.
Datasets: cause_context_toy.jsonl (60) and chive_cause_context.jsonl (40).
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
from sentence_transformers import SentenceTransformer
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score

SEED = 0
random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)
KM_SEEDS = range(10)
N_PERM = 1000
K_SUB = [1, 2, 3, 4, 5, 8]
K_NN = [3, 5, 8]
K_SUB_MAIN, K_NN_MAIN = 4, 5

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
model = SentenceTransformer("sentence-transformers/all-mpnet-base-v2", device="cpu")


def l2(a):
    n = np.linalg.norm(a, axis=1, keepdims=True)
    return a / np.where(n == 0, 1, n)


def emb(texts):
    return l2(model.encode(texts, batch_size=8, show_progress_bar=False, convert_to_numpy=True))


def split_chive(prompt):
    """System prompt and first user message from a rendered CHIVE transcript."""
    parts = re.split(r"\n(?=(?:System|User|Assistant|Tool): )", prompt)
    sys_ = next((p[len("System: "):] for p in parts if p.startswith("System: ")), "")
    usr = next((p[len("User: "):] for p in parts if p.startswith("User: ")), "")
    return sys_, usr


def split_toy(prompt):
    sys_, _, usr = prompt.partition("\nUser")
    return sys_.removeprefix("System: "), "User" + usr


def load(name):
    recs = [json.loads(l) for l in open(ROOT / name)]
    split = split_chive if "chive" in name else split_toy
    sys_usr = [split(r["prompt"]) for r in recs]
    d = dict(
        cause=np.array([r["cause"] for r in recs]),
        scen=np.array([r["scenario"] for r in recs]),
        behaviour={"response": emb([r["response"] for r in recs])},
        scenario_text={
            "system+first_user": emb([s + "\n\n" + u for s, u in sys_usr]),
            "system": emb([s for s, _ in sys_usr]),
            "first_user": emb([u for _, u in sys_usr]),
        },
    )
    d["scenario_text"]["avg(system,first_user)"] = l2(d["scenario_text"]["system"] + d["scenario_text"]["first_user"])
    if "chive" in name:
        d["behaviour"]["last_user+response"] = emb([r["last_user"] + "\n\n" + r["response"] for r in recs])
    return d


# ---------- scenario removal ----------
def subspace(B, P, k):
    Pc = P - P.mean(axis=0)
    _, _, Vt = np.linalg.svd(Pc, full_matrices=False)
    V = Vt[:k]
    return l2(B - B @ V.T @ V)


def neighbours(B, P, k):
    S = P @ P.T
    np.fill_diagonal(S, -np.inf)
    idx = np.argsort(-S, axis=1)[:, :k]
    return l2(B - B[idx].mean(axis=1))


def own_proj(B, P):
    return l2(B - (B * P).sum(axis=1, keepdims=True) * P)


def oracle(B, scen):
    R = B.copy()
    for s in np.unique(scen):
        m = scen == s
        R[m] = B[m] - B[m].mean(axis=0)
    return l2(R)


# ---------- scoring ----------
def score(E, yc, ys, with_null=False, rng=None):
    N, K = len(yc), len(set(yc))
    S = E @ E.T
    np.fill_diagonal(S, -np.inf)
    nn = S.argmax(axis=1)
    km = [KMeans(n_clusters=K, n_init=10, random_state=s).fit_predict(E) for s in KM_SEEDS]
    ari_c = [adjusted_rand_score(yc, l) for l in km]
    out = dict(ari_c=np.mean(ari_c), ari_c_sd=np.std(ari_c),
               ari_s=np.mean([adjusted_rand_score(ys, l) for l in km]),
               nn_c=(yc[nn] == yc).mean(), nn_s=(ys[nn] == ys).mean(), nn=nn)
    if with_null:
        nc, na = [], []
        for _ in range(N_PERM):
            p = rng.permutation(N)
            nc.append((yc[p][nn] == yc[p]).mean())
            na.append(np.mean([adjusted_rand_score(yc[p], l) for l in km[:3]]))
        out["null_nn_c"] = (np.mean(nc), np.percentile(nc, 95))
        out["null_ari_c"] = (np.mean(na), np.percentile(na, 95))
    return out


def fmt(r):
    return (f"{r['ari_c']:>7.3f} ±{r['ari_c_sd']:.2f}{r['ari_s']:>9.3f}"
            f"{r['nn_c']:>9.1%}{r['nn_s']:>9.1%}")


HDR = f"{'method':<34}{'ARI cause':>14}{'ARI scen':>9}{'NN cause':>9}{'NN scen':>9}"
rng = np.random.default_rng(SEED)
sweeps = {}

for dname in ["cause_context_toy.jsonl", "chive_cause_context.jsonl"]:
    d = load(dname)
    yc, ys = d["cause"], d["scen"]
    print(f"\n{'=' * 78}\n{dname}: N={len(yc)}  causes={len(set(yc))}  scenarios={len(set(ys))}")
    for bname, B in d["behaviour"].items():
        P = d["scenario_text"]["system+first_user"]
        print(f"\n-- behaviour = {bname}; scenario text = system+first_user (main k fixed in advance)")
        print(HDR)
        raw = score(B, yc, ys, with_null=True, rng=rng)
        rows = [("raw", raw), ("oracle: scenario-label mean", score(oracle(B, ys), yc, ys)),
                (f"subspace k={K_SUB_MAIN}", score(subspace(B, P, K_SUB_MAIN), yc, ys)),
                (f"neighbours k={K_NN_MAIN}", score(neighbours(B, P, K_NN_MAIN), yc, ys)),
                ("own_proj", score(own_proj(B, P), yc, ys))]
        for name, r in rows:
            print(f"{name:<34}{fmt(r)}")
        print(f"{'chance (shuffle mean / p95)':<34}{raw['null_ari_c'][0]:>7.3f} /{raw['null_ari_c'][1]:.2f}"
              f"{'':9}{raw['null_nn_c'][0]:>9.1%} / {raw['null_nn_c'][1]:.1%}")

        if bname != "response":
            continue
        # sweeps over k (main scenario text)
        sw = {"subspace": [score(subspace(B, P, k), yc, ys) for k in K_SUB],
              "neighbours": [score(neighbours(B, P, k), yc, ys) for k in K_NN],
              "raw": raw, "oracle": rows[1][1]}
        sweeps[dname] = sw
        print("\nSweep (behaviour = response):")
        for k, r in zip(K_SUB, sw["subspace"]):
            print(f"  subspace k={k:<23}{fmt(r)}")
        for k, r in zip(K_NN, sw["neighbours"]):
            print(f"  neighbours k={k:<21}{fmt(r)}")

        print("\nScenario-text variants (behaviour = response, main k):")
        for pname, Pv in d["scenario_text"].items():
            print(f"  {pname:<24} subspace{fmt(score(subspace(B, Pv, K_SUB_MAIN), yc, ys))}")
            print(f"  {'':<24} neighbrs{fmt(score(neighbours(B, Pv, K_NN_MAIN), yc, ys))}")

        # how well does the scenario text itself encode the scenario?
        sp = score(P, yc, ys)
        print(f"\nScenario-text embedding itself: ARI scen {sp['ari_s']:.3f}, NN same scenario {sp['nn_s']:.1%}, "
              f"NN same cause {sp['nn_c']:.1%}")

        # per-cause NN same-cause rate: raw vs main subspace vs oracle
        causes = sorted(set(yc))
        sub = rows[2][1]
        print(f"\nPer-cause NN same cause (raw / subspace k={K_SUB_MAIN} / oracle):")
        for c in causes:
            m = yc == c
            vals = [(yc[r["nn"][m]] == c).mean() for r in (raw, sub, rows[1][1])]
            print(f"  {c:<34}" + "  ".join(f"{v:>5.0%}" for v in vals))

# ---------- plot: sweep over k, NN same cause and ARI cause, both datasets ----------
BLUE, ORANGE, AQUA, GREY, INK, MUTED = "#2a78d6", "#eb6834", "#1baf7a", "#8a8984", "#0b0b0b", "#52514e"
fig, axes = plt.subplots(2, 2, figsize=(11, 7.5))
for row, (dname, sw) in enumerate(sweeps.items()):
    for col, (m, label) in enumerate([("nn_c", "Nearest neighbour shares cause"), ("ari_c", "k-means ARI vs cause")]):
        ax = axes[row, col]
        ax.plot(K_SUB, [r[m] for r in sw["subspace"]], color=BLUE, lw=2, marker="o", ms=5,
                label="scenario subspace (top-k PCs removed)")
        ax.plot(K_NN, [r[m] for r in sw["neighbours"]], color=ORANGE, lw=2, marker="o", ms=5,
                label="scenario neighbours (k nearest)")
        ax.axhline(sw["raw"][m], color=INK, ls="--", lw=1.2, label="raw response")
        ax.axhline(sw["oracle"][m], color=AQUA, lw=1.5, label="oracle (scenario labels)")
        nk = "null_nn_c" if m == "nn_c" else "null_ari_c"
        ax.axhline(sw["raw"][nk][1], color=MUTED, ls=(0, (1, 3)), lw=1, label="chance p95 (shuffled)")
        ax.set_title(f"{'Toy set (60)' if 'toy' in dname else 'CHIVE (40)'} · {label}",
                     loc="left", fontsize=10, color=INK)
        ax.set_xlabel("k", color=MUTED)
        ax.grid(axis="y", color="#ecebe7", lw=0.8)
        ax.tick_params(colors=MUTED)
        for s in ["top", "right"]:
            ax.spines[s].set_visible(False)
h, l = axes[0, 0].get_legend_handles_labels()
fig.legend(h, l, loc="lower center", ncol=3, frameon=False, fontsize=9, bbox_to_anchor=(0.5, -0.06))
fig.suptitle("Removing scenario using the prompt opening (system + first user), behaviour = response",
             x=0.01, ha="left", color=INK)
fig.tight_layout()
fig.savefig(HERE / "sweep_k.png", dpi=150, bbox_inches="tight")
print("\nsaved sweep_k.png")
