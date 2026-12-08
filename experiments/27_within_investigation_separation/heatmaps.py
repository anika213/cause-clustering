"""Pairwise-similarity heatmaps (addition to experiment 27).

For each held-out TEST investigation of experiment 26, the full pairwise cosine-similarity matrix of all its
completions, shown twice with the same colour scale:
  ordered by BEHAVIOUR  : P (behaviour present) block, then N; prompt version as the order inside each block;
  ordered by PROMPT VERSION: original prompt, then each edit; behaviour as the order inside each version.
Block contrast = mean cosine within blocks - mean cosine between blocks (diagonal excluded), for the behaviour
blocks (2) and for the prompt-version blocks (one per version with >= 2 completions), over all 100 investigations.
Writes heatmaps_<prompt_id>.png for the four example investigations and heatmap_block_contrast.png.
"""
import json
import os
from pathlib import Path

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
from sentence_transformers import SentenceTransformer

HERE = Path(__file__).resolve().parent
D26 = HERE.parents[1] / "data" / "derived" / "26"
RECS = [json.loads(l) for l in open(D26 / "investigations.jsonl") if json.loads(l)["split"] == "test"]
MODELS = {
    "MiniLM frozen": ("sentence-transformers/all-MiniLM-L6-v2", 256),
    "MiniLM fine-tuned (26 best val)": (D26 / "model_response_lr0.0001_len512_ep5", 512),
    "bge-m3": ("BAAI/bge-m3", 8192),
}
EXAMPLES = ["prompt_003844", "prompt_001657", "prompt_003561", "prompt_000691"]
INK, MUTED = "#0b0b0b", "#52514e"
PCOL, NCOL = "#eb6834", "#8a8984"


def flatten(r):
    t, b, u = [], [], []
    for k, x in enumerate(r["units"]):
        t += x["completions"]; b += x["behaviour"]; u += [k] * len(x["completions"])
    return t, np.array(b), np.array(u)


def contrast(S, labels):
    n = len(labels)
    off = ~np.eye(n, dtype=bool)
    same = (labels[:, None] == labels[None, :]) & off
    diff = labels[:, None] != labels[None, :]
    return S[same].mean() - S[diff].mean() if same.any() and diff.any() else np.nan


EMB, rows = {}, {n: [] for n in MODELS}
for name, (path, maxlen) in MODELS.items():
    m = SentenceTransformer(str(path), device="cuda")
    m.max_seq_length = maxlen
    for r in RECS:
        t, P, U = flatten(r)
        E = m.encode(t, batch_size=64, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)
        S = E @ E.T
        keep = np.isin(U, [u for u in np.unique(U) if (U == u).sum() >= 2])
        rows[name].append(dict(pid=r["prompt_id"], beh=contrast(S, P.astype(int)),
                               ver=contrast(S[np.ix_(keep, keep)], U[keep])))
        if r["prompt_id"] in EXAMPLES:
            EMB[(name, r["prompt_id"])] = (S, P, U)
    del m
    torch.cuda.empty_cache()
    print(f"done {name}", flush=True)

print("\nBlock contrast (mean cosine within blocks - between blocks), 100 test investigations")
print("| embedder | behaviour blocks: mean (median) | prompt-version blocks: mean (median) | investigations where version > behaviour |")
for name, rs in rows.items():
    b = np.array([x["beh"] for x in rs]); v = np.array([x["ver"] for x in rs])
    ok = ~np.isnan(b) & ~np.isnan(v)
    print(f"| {name} | {np.nanmean(b):+.4f} ({np.nanmedian(b):+.4f}) | {np.nanmean(v):+.4f} ({np.nanmedian(v):+.4f}) | "
          f"{np.mean(v[ok] > b[ok]):.0%} |")


def ordered(S, P, U, by):
    key = np.lexsort((U, ~P)) if by == "behaviour" else np.lexsort((~P, U))
    return S[np.ix_(key, key)], P[key], U[key]


def edges(labels):
    return [i for i in range(1, len(labels)) if labels[i] != labels[i - 1]]


for pid in EXAMPLES:
    fig, axes = plt.subplots(len(MODELS), 2, figsize=(11, 5.2 * len(MODELS)))
    for i, name in enumerate(MODELS):
        S, P, U = EMB[(name, pid)]
        off = S[~np.eye(len(S), dtype=bool)]
        vmin, vmax = np.percentile(off, 2), np.percentile(off, 98)
        b = contrast(S, P.astype(int))
        keep = np.isin(U, [u for u in np.unique(U) if (U == u).sum() >= 2])
        v = contrast(S[np.ix_(keep, keep)], U[keep])
        for j, by in enumerate(("behaviour", "prompt version")):
            So, Po, Uo = ordered(S, P, U, by)
            So = So.copy()
            np.fill_diagonal(So, np.nan)
            ax = axes[i, j]
            im = ax.imshow(So, cmap="Blues", vmin=vmin, vmax=vmax, interpolation="nearest")
            blocks = Po.astype(int) if by == "behaviour" else Uo
            for e in edges(blocks):
                ax.axhline(e - .5, color=INK, lw=.8 if by == "behaviour" else .35)
                ax.axvline(e - .5, color=INK, lw=.8 if by == "behaviour" else .35)
            # side strip: verdict for every row (both orderings)
            n = len(Po)
            for r_, p in enumerate(Po):
                ax.add_patch(plt.Rectangle((-3.5, r_ - .5), 2.4, 1, color=PCOL if p else NCOL, clip_on=False))
            ax.set_xlim(-.5, n - .5); ax.set_ylim(n - .5, -.5)
            ax.set_xticks([]); ax.set_yticks([])
            score = b if by == "behaviour" else v
            ax.set_title(f"{name} · ordered by {by}\nblock contrast {score:+.3f}  (n={n}, "
                         f"{len(np.unique(U))} prompt versions)", fontsize=9, color=INK, loc="left")
        fig.colorbar(im, ax=axes[i, :], fraction=0.025, pad=0.01).set_label("cosine", color=MUTED)
    h = [plt.Line2D([], [], marker="s", ls="", color=PCOL, label="row is behaviour present (P)"),
         plt.Line2D([], [], marker="s", ls="", color=NCOL, label="row is behaviour absent (N)")]
    fig.legend(handles=h, loc="lower center", ncol=2, frameon=False, fontsize=9, bbox_to_anchor=(0.45, 0.0))
    q = next(r["classifier_question"] for r in RECS if r["prompt_id"] == pid)
    fig.suptitle(f"{pid}: pairwise cosine of every completion. Left: blocks = behaviour (P then N). "
                 f"Right: blocks = prompt version.\nGrader question: {q[:140]}{'…' if len(q) > 140 else ''}",
                 x=0.01, ha="left", fontsize=10, color=INK)
    fig.savefig(HERE / f"heatmaps_{pid}.png", dpi=110, bbox_inches="tight")
    plt.close(fig)

# summary: per-investigation block contrast, behaviour vs prompt version
fig, axes = plt.subplots(1, len(MODELS), figsize=(13, 4.6), sharey=True)
for ax, (name, rs) in zip(axes, rows.items()):
    b = np.array([x["beh"] for x in rs]); v = np.array([x["ver"] for x in rs])
    ok = ~np.isnan(b) & ~np.isnan(v)
    for bi, vi in zip(b[ok], v[ok]):
        ax.plot([0, 1], [bi, vi], color="#d6d5d0", lw=.7, zorder=1)
    ax.scatter(np.zeros(ok.sum()), b[ok], s=14, color=PCOL, zorder=2)
    ax.scatter(np.ones(ok.sum()), v[ok], s=14, color="#2a78d6", zorder=2)
    ax.plot([0, 1], [np.median(b[ok]), np.median(v[ok])], color=INK, lw=2.2, zorder=3, label="median")
    ax.axhline(0, color=MUTED, lw=.8, ls=":")
    ax.set_xticks([0, 1], ["behaviour\nblocks", "prompt-version\nblocks"], color=MUTED)
    ax.set_title(f"{name}\nversion > behaviour in {np.mean(v[ok] > b[ok]):.0%} of investigations",
                 fontsize=9.5, color=INK, loc="left")
    ax.set_xlim(-.4, 1.4)
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
axes[0].set_ylabel("block contrast: within − between (cosine)", color=MUTED)
axes[0].legend(frameon=False, fontsize=8.5)
fig.suptitle("Is the block structure stronger by prompt version than by behaviour? One line per held-out investigation",
             x=0.01, ha="left", fontsize=11, color=INK)
fig.tight_layout()
fig.savefig(HERE / "heatmap_block_contrast.png", dpi=150, bbox_inches="tight")
print("saved heatmaps_*.png, heatmap_block_contrast.png")
