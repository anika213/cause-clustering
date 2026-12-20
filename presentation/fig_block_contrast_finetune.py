"""Slide figure: experiment 27's block contrast for MiniLM before vs after 26's contrastive fine-tuning.

Same data, metric and model settings as experiments/27_within_investigation_separation/heatmaps.py:
100 held-out test investigations from 26; block contrast = mean cosine within blocks - mean cosine between blocks
(diagonal excluded; prompt-version blocks need >= 2 completions).
  before: sentence-transformers/all-MiniLM-L6-v2, 256 tokens
  after : 26's best-on-validation fine-tune (lr 1e-4, 512 tokens, 5 epochs), data/derived/26/model_response_lr0.0001_len512_ep5
One dot per investigation; x = contrast by behaviour (P vs N), y = contrast by prompt version.
Writes block_contrast_finetune.png and block_contrast_finetune.csv next to this script.
"""
import csv
import json
import os
from pathlib import Path

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).resolve().parent
D26 = HERE.parent / "data" / "derived" / "26"
MODELS = {
    "before": ("sentence-transformers/all-MiniLM-L6-v2", 256),
    "after": (D26 / "model_response_lr0.0001_len512_ep5", 512),
}
TITLES = {"before": "Before fine-tuning (MiniLM)", "after": "After contrastive fine-tuning"}
INK, MUTED, GRID = "#191919", "#666666", "#e4e3df"
VER, BEH = "#257de0", "#f47230"   # categorical slots 1 and 2 (validated all-pairs)


def flatten(r):  # as in 27
    t, b, u = [], [], []
    for k, x in enumerate(r["units"]):
        t += x["completions"]; b += x["behaviour"]; u += [k] * len(x["completions"])
    return t, np.array(b), np.array(u)


def contrast(S, labels):  # as in 27
    n = len(labels)
    off = ~np.eye(n, dtype=bool)
    same = (labels[:, None] == labels[None, :]) & off
    diff = labels[:, None] != labels[None, :]
    return S[same].mean() - S[diff].mean() if same.any() and diff.any() else np.nan


cache = HERE / "block_contrast_finetune.csv"
if cache.exists():
    rows = [dict(model=r["model"], pid=r["pid"], beh=float(r["beh"]), ver=float(r["ver"])) for r in csv.DictReader(open(cache))]
else:
    import torch
    from sentence_transformers import SentenceTransformer
    RECS = [r for r in map(json.loads, open(D26 / "investigations.jsonl")) if r["split"] == "test"]
    rows = []
    for name, (path, maxlen) in MODELS.items():
        m = SentenceTransformer(str(path), device="cuda")
        m.max_seq_length = maxlen
        for r in RECS:
            t, P, U = flatten(r)
            E = m.encode(t, batch_size=64, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)
            S = E @ E.T
            keep = np.isin(U, [u for u in np.unique(U) if (U == u).sum() >= 2])
            rows.append(dict(model=name, pid=r["prompt_id"], beh=contrast(S, P.astype(int)),
                             ver=contrast(S[np.ix_(keep, keep)], U[keep])))
        del m
        torch.cuda.empty_cache()
    with open(cache, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["model", "pid", "beh", "ver"]); w.writeheader(); w.writerows(rows)

data = {}
for name in MODELS:
    b = np.array([x["beh"] for x in rows if x["model"] == name]); v = np.array([x["ver"] for x in rows if x["model"] == name])
    ok = ~np.isnan(b) & ~np.isnan(v)
    data[name] = (b[ok], v[ok])
    k = int((v[ok] > b[ok]).sum())
    print(f"{name}: n={ok.sum()}; version > behaviour {k} ({k / ok.sum():.0%}); "
          f"median behaviour {np.median(b[ok]):+.3f}, median version {np.median(v[ok]):+.3f}")

allv = np.concatenate([np.concatenate(x) for x in data.values()])
lo, hi = min(allv.min(), 0) - 0.03, allv.max() + 0.03

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 12})
fig, axes = plt.subplots(1, 2, figsize=(13, 6.6), sharex=True, sharey=True)
for ax, name in zip(axes, MODELS):
    b, v = data[name]
    above = v > b
    n, k = len(b), int(above.sum())
    ax.fill_between([lo, hi], [lo, hi], hi, color=VER, alpha=0.06, lw=0, zorder=0)
    ax.plot([lo, hi], [lo, hi], color=MUTED, lw=1.2, ls="--", zorder=1)
    ax.axhline(0, color=GRID, lw=1, zorder=0); ax.axvline(0, color=GRID, lw=1, zorder=0)
    ax.scatter(b[above], v[above], s=60, color=VER, edgecolor="white", lw=1.5, zorder=3)
    ax.scatter(b[~above], v[~above], s=60, color=BEH, edgecolor="white", lw=1.5, zorder=3)
    mb, mv = np.median(b), np.median(v)
    ax.scatter([mb], [mv], s=150, marker="D", color=INK, edgecolor="white", lw=1.8, zorder=4)
    ax.annotate(f"median\nbehaviour {mb:+.3f}\nprompt version {mv:+.3f}", (mb, mv), xytext=(0.30, 0.42),
                textcoords="data", color=INK, fontsize=10.5, va="center",
                bbox=dict(boxstyle="round,pad=0.3", fc="white", ec=GRID),
                arrowprops=dict(arrowstyle="-", color=INK, lw=1, shrinkA=0, shrinkB=6))
    ax.text(lo + 0.02, hi - 0.03, f"prompt version\ndominates: {k} of {n}", color=VER, fontsize=13,
            fontweight="bold", va="top")
    ax.text(hi - 0.02, lo + 0.03, f"behaviour\ndominates: {n - k} of {n}", color=BEH, fontsize=13,
            fontweight="bold", ha="right")
    ax.set_xlim(lo, hi); ax.set_ylim(lo, hi); ax.set_aspect("equal")
    ax.set_title(TITLES[name], loc="left", fontsize=13.5, color=INK, pad=8)
    ax.set_xlabel("how strongly completions group by behaviour\n(within − between cosine, P vs N)", color=INK)
    ax.tick_params(colors=MUTED)
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
    for s in ["left", "bottom"]:
        ax.spines[s].set_color(MUTED)
axes[0].set_ylabel("how strongly completions group by prompt version\n(within − between cosine)", color=INK)
kb = int((data["before"][1] > data["before"][0]).sum()); ka = int((data["after"][1] > data["after"][0]).sum())
fig.suptitle(f"Contrastive fine-tuning shrinks the prompt-version grouping ({kb} → {ka} of 100),\n"
             f"but barely adds behaviour grouping", x=0.01, ha="left", fontsize=15, color=INK)
fig.text(0.01, 0.005, "100 held-out CHIVE investigations (Qwen3-8B, WildChat); one dot each. "
         "Fine-tune = experiment 26 (best on validation); metric from experiment 27.", color=MUTED, fontsize=9.5)
fig.subplots_adjust(left=0.09, right=0.99, top=0.83, bottom=0.17, wspace=0.12)
fig.savefig(HERE / "block_contrast_finetune.png", dpi=200, bbox_inches="tight")
print("saved", HERE / "block_contrast_finetune.png")
