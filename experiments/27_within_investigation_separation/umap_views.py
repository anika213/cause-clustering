"""UMAP views of within-investigation structure (addition to experiment 27).

Same data as run.py: the 100 held-out TEST investigations of experiment 26 (every completion embedded).
UMAP with cosine distance, n_neighbors in {5, 15, 30}, seeds {0, 1, 2}, min_dist 0.1.
Each layout is shown twice: coloured by behaviour (P / N) and coloured by prompt version
(original prompt + the 6 most populated edits in colour, the remaining edits grey).

Quantitative check over all 100 investigations x 3 seeds: in the 2-D layout, how well do the points
group by BEHAVIOUR vs by PROMPT VERSION?
  silhouette (2-D, euclidean) with behaviour labels, and with prompt-version labels (versions with >= 2 points);
  5-NN purity: share of each point's 5 nearest 2-D neighbours with the same behaviour / same version,
  against the chance rate from the label frequencies.
The same numbers in the original embedding space (cosine) are the reference.
Writes umap_summary.png, umap_examples_<prompt_id>.png (4 investigations), umap_seeds.png.
"""
import json
import os
import random
from pathlib import Path

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
from joblib import Parallel, delayed
from sentence_transformers import SentenceTransformer
from sklearn.metrics import silhouette_score

SEED = 0
random.seed(SEED)
np.random.seed(SEED)
HERE = Path(__file__).resolve().parent
D26 = HERE.parents[1] / "data" / "derived" / "26"
RECS = [json.loads(l) for l in open(D26 / "investigations.jsonl") if json.loads(l)["split"] == "test"]
MODELS = {"bge-m3": ("BAAI/bge-m3", 8192)}  # one embedder for quicker iteration (bge-m3 is the project default)
NNS, SEEDS, K = [5, 15, 30], [0, 1, 2], 5
EXAMPLES = ["prompt_003844", "prompt_001657", "prompt_003561", "prompt_000691"]  # the four shown with PCA in run.py
SEED_EXAMPLE = "prompt_003561"


def flatten(r):
    t, b, u = [], [], []
    for k, x in enumerate(r["units"]):
        t += x["completions"]; b += x["behaviour"]; u += [k] * len(x["completions"])
    return t, np.array(b), np.array(u)


# ---------- embed ----------
EMB = {}
for name, (path, maxlen) in MODELS.items():
    m = SentenceTransformer(str(path), device="cuda")
    m.max_seq_length = maxlen
    for r in RECS:
        t, P, U = flatten(r)
        EMB[(name, r["prompt_id"])] = (m.encode(t, batch_size=64, normalize_embeddings=True, convert_to_numpy=True,
                                                show_progress_bar=False), P, U)
    del m
    torch.cuda.empty_cache()
    print(f"embedded {name}", flush=True)


def scores(Z, P, U, metric):
    out = {}
    v_ok = np.isin(U, [u for u in np.unique(U) if (U == u).sum() >= 2])
    out["sil_beh"] = silhouette_score(Z, P, metric=metric) if 2 <= P.sum() <= len(P) - 2 else np.nan
    out["sil_ver"] = silhouette_score(Z[v_ok], U[v_ok], metric=metric) if len(np.unique(U[v_ok])) >= 2 else np.nan
    D = (1 - Z @ Z.T) if metric == "cosine" else ((Z[:, None] - Z[None]) ** 2).sum(-1)
    np.fill_diagonal(D, np.inf)
    nb = np.argsort(D, axis=1)[:, :K]
    out["knn_beh"] = np.mean(P[nb] == P[:, None])
    out["knn_ver"] = np.mean(U[nb] == U[:, None])
    pb = P.mean()
    out["chance_beh"] = pb ** 2 + (1 - pb) ** 2
    fr = np.bincount(U) / len(U)
    out["chance_ver"] = float((fr ** 2).sum())
    return out


def umap_fit(E, nn, seed):
    import umap
    return umap.UMAP(n_neighbors=nn, min_dist=0.1, metric="cosine", random_state=seed, n_jobs=1).fit_transform(E)


def task(name, pid, nn, seed):
    E, P, U = EMB[(name, pid)]
    return (name, nn, seed, pid, scores(umap_fit(E, nn, seed), P, U, "euclidean"))


jobs = [(n, r["prompt_id"], nn, s) for n in MODELS for r in RECS for nn in NNS for s in SEEDS]
res = Parallel(n_jobs=48, verbose=0)(delayed(task)(*j) for j in jobs)
ref = {(n, r["prompt_id"]): scores(EMB[(n, r["prompt_id"])][0], EMB[(n, r["prompt_id"])][1],
                                    EMB[(n, r["prompt_id"])][2], "cosine") for n in MODELS for r in RECS}
print(f"{len(res)} UMAP layouts fitted", flush=True)

KEYS = ["sil_beh", "sil_ver", "knn_beh", "chance_beh", "knn_ver", "chance_ver"]
print("\nMean over 100 test investigations (and 3 seeds for UMAP); sd over seeds of the per-setting mean in brackets")
print("| embedder | space | silhouette: behaviour | silhouette: prompt version | 5-NN same behaviour (chance) | 5-NN same version (chance) |")
summary = {}
for n in MODELS:
    rv = [ref[(n, r["prompt_id"])] for r in RECS]
    g = lambda rows, k: np.nanmean([x[k] for x in rows])
    print(f"| {n} | original (cosine) | {g(rv, 'sil_beh'):+.3f} | {g(rv, 'sil_ver'):+.3f} | "
          f"{g(rv, 'knn_beh'):.1%} ({g(rv, 'chance_beh'):.1%}) | {g(rv, 'knn_ver'):.1%} ({g(rv, 'chance_ver'):.1%}) |")
    summary[(n, "orig")] = {k: g(rv, k) for k in KEYS}
    for nn in NNS:
        per_seed = [[x[4] for x in res if x[0] == n and x[1] == nn and x[2] == s] for s in SEEDS]
        m = {k: np.mean([g(ps, k) for ps in per_seed]) for k in KEYS}
        sd = {k: np.std([g(ps, k) for ps in per_seed]) for k in KEYS}
        summary[(n, nn)] = m
        print(f"| {n} | UMAP n_neighbors={nn} | {m['sil_beh']:+.3f} ({sd['sil_beh']:.3f}) | {m['sil_ver']:+.3f} ({sd['sil_ver']:.3f}) | "
              f"{m['knn_beh']:.1%} ({m['chance_beh']:.1%}) | {m['knn_ver']:.1%} ({m['chance_ver']:.1%}) |")

# ---------- plotting helpers ----------
INK, MUTED, GREY = "#0b0b0b", "#52514e", "#b9b8b3"
PCOL, NCOL = "#eb6834", "#8a8984"
VPAL = ["#2a78d6", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]  # original + 6 edits
QUESTION = {r["prompt_id"]: r["classifier_question"] for r in RECS}


def draw(ax, Z, P, U, by):
    base = U == 0
    if by == "behaviour":
        for mask, col in ((~P, NCOL), (P, PCOL)):
            ax.scatter(Z[mask & ~base, 0], Z[mask & ~base, 1], s=16, color=col, alpha=.8, edgecolors="white", linewidths=.3)
            ax.scatter(Z[mask & base, 0], Z[mask & base, 1], s=40, marker="D", color=col, edgecolors=INK, linewidths=.6)
    else:
        top = [0] + [u for u, _ in sorted(((u, (U == u).sum()) for u in np.unique(U) if u != 0), key=lambda x: -x[1])[:6]]
        rest = ~np.isin(U, top)
        ax.scatter(Z[rest, 0], Z[rest, 1], s=14, color=GREY, alpha=.8, edgecolors="white", linewidths=.3)
        for u, col in zip(top, VPAL):
            m = U == u
            ax.scatter(Z[m, 0], Z[m, 1], s=40 if u == 0 else 18, marker="D" if u == 0 else "o", color=col,
                       edgecolors=INK if u == 0 else "white", linewidths=.6 if u == 0 else .3)
    ax.set_xticks([]); ax.set_yticks([])
    for s in ax.spines.values():
        s.set_color("#d6d5d0")


def legend(fig):
    h = [plt.Line2D([], [], marker="o", ls="", color=PCOL, label="behaviour present (P)"),
         plt.Line2D([], [], marker="o", ls="", color=NCOL, label="behaviour absent (N)"),
         plt.Line2D([], [], marker="D", ls="", color="white", markeredgecolor=INK, label="original prompt (diamond)")]
    h += [plt.Line2D([], [], marker="o", ls="", color=c, label=("original prompt" if i == 0 else f"edit #{i} (by size)"))
          for i, c in enumerate(VPAL)]
    h += [plt.Line2D([], [], marker="o", ls="", color=GREY, label="other edits")]
    fig.legend(handles=h, loc="lower center", ncol=6, frameon=False, fontsize=8, bbox_to_anchor=(0.5, -0.01))


# ---------- figure: one per example investigation (seed 0) ----------
for pid in EXAMPLES:
    fig, axes = plt.subplots(len(MODELS), 2 * len(NNS), figsize=(16, 3.2 * len(MODELS)), squeeze=False)
    for i, name in enumerate(MODELS):
        E, P, U = EMB[(name, pid)]
        for j, nn in enumerate(NNS):
            Z = umap_fit(E, nn, 0)
            s = scores(Z, P, U, "euclidean")
            for c, by in enumerate(("behaviour", "prompt version")):
                ax = axes[i, 2 * j + c]
                draw(ax, Z, P, U, by)
                key = "sil_beh" if by == "behaviour" else "sil_ver"
                ax.set_title(f"n_neighbors={nn} · by {by}\nsilhouette {s[key]:+.2f}", fontsize=8.5, color=INK, loc="left")
        axes[i, 0].set_ylabel(name, fontsize=9, color=INK)
    legend(fig)
    q = QUESTION[pid]
    fig.suptitle(f"{pid}: UMAP (cosine, seed 0) of every completion. Grader question: {q[:150]}{'…' if len(q) > 150 else ''}",
                 x=0.01, ha="left", fontsize=10, color=INK)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(HERE / f"umap_examples_{pid}.png", dpi=120, bbox_inches="tight")
    plt.close(fig)

# ---------- figure: seed stability for one investigation (bge-m3) ----------
E, P, U = EMB[("bge-m3", SEED_EXAMPLE)]
fig, axes = plt.subplots(len(NNS), 2 * len(SEEDS), figsize=(16, 2.9 * len(NNS)))
for i, nn in enumerate(NNS):
    for j, s in enumerate(SEEDS):
        Z = umap_fit(E, nn, s)
        for c, by in enumerate(("behaviour", "prompt version")):
            draw(axes[i, 2 * j + c], Z, P, U, by)
            axes[i, 2 * j + c].set_title(f"n_neighbors={nn} · seed {s} · by {by}", fontsize=8.5, color=INK, loc="left")
legend(fig)
fig.suptitle(f"Seed stability: {SEED_EXAMPLE} with bge-m3", x=0.01, ha="left", fontsize=10, color=INK)
fig.tight_layout(rect=(0, 0.05, 1, 1))
fig.savefig(HERE / "umap_seeds.png", dpi=120, bbox_inches="tight")
plt.close(fig)

# ---------- figure: summary, behaviour vs prompt-version grouping ----------
fig, axes = plt.subplots(1, 2, figsize=(12, 4.4), sharey=True)
COLM = {"bge-m3": "#1baf7a"}
xs = ["orig"] + NNS
xl = ["original\nspace"] + [f"UMAP\nnn={nn}" for nn in NNS]
for ax, (k, c, title) in zip(axes, (("knn_beh", "chance_beh", "5-NN share with the same BEHAVIOUR"),
                                     ("knn_ver", "chance_ver", "5-NN share with the same PROMPT VERSION"))):
    for n, col in COLM.items():
        ax.plot(range(len(xs)), [summary[(n, x)][k] * 100 for x in xs], marker="o", color=col, lw=2, label=n)
    ax.plot(range(len(xs)), [summary[(next(iter(MODELS)), x)][c] * 100 for x in xs], color=MUTED, ls=":", lw=1.2,
            label="chance (label frequencies)")
    ax.set_xticks(range(len(xs)), xl, color=MUTED, fontsize=9)
    ax.set_title(title, loc="left", fontsize=10.5, color=INK)
    ax.grid(axis="y", color="#ecebe7", lw=.8)
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
axes[0].set_ylabel("% of 5 nearest neighbours (mean over 100 investigations, 3 seeds)", color=MUTED)
axes[1].legend(frameon=False, fontsize=8.5, loc="lower right")
fig.suptitle("What do local neighbourhoods inside an investigation share: behaviour or prompt version?",
             x=0.01, ha="left", fontsize=11, color=INK)
fig.tight_layout()
fig.savefig(HERE / "umap_summary.png", dpi=150, bbox_inches="tight")
print("saved umap_summary.png, umap_seeds.png, umap_examples_*.png")
