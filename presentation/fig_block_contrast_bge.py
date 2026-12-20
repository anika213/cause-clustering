"""Slide figure: experiment 27's block contrast, bge-m3 only, redrawn as a scatter.

Same data and metric as experiments/27_within_investigation_separation/heatmaps.py (100 held-out test
investigations from 26; block contrast = mean cosine within blocks - mean cosine between blocks, diagonal excluded;
prompt-version blocks need >= 2 completions). One dot per investigation: x = contrast by behaviour (P vs N),
y = contrast by prompt version. Above the y = x line = completions group more by prompt version than by behaviour.
Writes block_contrast_bge.png and block_contrast_bge.csv next to this script.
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
from sentence_transformers import SentenceTransformer

HERE = Path(__file__).resolve().parent
D26 = HERE.parent / "data" / "derived" / "26"
RECS = [r for r in map(json.loads, open(D26 / "investigations.jsonl")) if r["split"] == "test"]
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


cache = HERE / "block_contrast_bge.csv"
if cache.exists():
    rows = [dict(pid=r["pid"], beh=float(r["beh"]), ver=float(r["ver"])) for r in csv.DictReader(open(cache))]
else:
    m = SentenceTransformer("BAAI/bge-m3", device="cuda")
    m.max_seq_length = 8192
    rows = []
    for r in RECS:
        t, P, U = flatten(r)
        E = m.encode(t, batch_size=64, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)
        S = E @ E.T
        keep = np.isin(U, [u for u in np.unique(U) if (U == u).sum() >= 2])
        rows.append(dict(pid=r["prompt_id"], beh=contrast(S, P.astype(int)), ver=contrast(S[np.ix_(keep, keep)], U[keep])))
    with open(cache, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["pid", "beh", "ver"]); w.writeheader(); w.writerows(rows)

b = np.array([x["beh"] for x in rows]); v = np.array([x["ver"] for x in rows])
ok = ~np.isnan(b) & ~np.isnan(v)
b, v = b[ok], v[ok]
above = v > b
n, k = len(b), int(above.sum())
print(f"n={n}; version > behaviour in {k} ({k / n:.0%}); median behaviour {np.median(b):+.3f}, "
      f"median version {np.median(v):+.3f}")

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 12})
fig, ax = plt.subplots(figsize=(7.2, 6.4))
lo, hi = min(b.min(), v.min(), 0) - 0.03, max(b.max(), v.max()) + 0.03
ax.fill_between([lo, hi], [lo, hi], hi, color=VER, alpha=0.06, lw=0, zorder=0)
ax.plot([lo, hi], [lo, hi], color=MUTED, lw=1.2, ls="--", zorder=1)
ax.axhline(0, color=GRID, lw=1, zorder=0); ax.axvline(0, color=GRID, lw=1, zorder=0)
ax.scatter(b[above], v[above], s=64, color=VER, edgecolor="white", lw=1.5, zorder=3,
           )
ax.scatter(b[~above], v[~above], s=64, color=BEH, edgecolor="white", lw=1.5, zorder=3,
           )
ax.text(lo + 0.02, hi - 0.03, f"prompt version\ndominates: {k} of {n}", color=VER, fontsize=13, fontweight="bold", va="top")
ax.text(hi - 0.02, lo + 0.03, f"behaviour\ndominates: {n - k} of {n}", color=BEH, fontsize=13, fontweight="bold", ha="right")
ax.set_xlim(lo, hi); ax.set_ylim(lo, hi); ax.set_aspect("equal")
ax.set_xlabel("how strongly completions group by behaviour\n(within − between cosine, P vs N)", color=INK)
ax.set_ylabel("how strongly completions group by prompt version\n(within − between cosine)", color=INK)
ax.tick_params(colors=MUTED)
for s in ["top", "right"]:
    ax.spines[s].set_visible(False)
for s in ["left", "bottom"]:
    ax.spines[s].set_color(MUTED)
ax.set_title(f"In {k / n:.0%} of investigations, bge-m3 groups completions\nby prompt version, not by the behaviour",
             loc="left", fontsize=14, color=INK, pad=12)
fig.text(0.01, 0.005, f"{n} held-out CHIVE investigations (Qwen3-8B, WildChat); one dot each. Experiment 27.",
         color=MUTED, fontsize=9.5)
fig.tight_layout()
fig.savefig(HERE / "block_contrast_bge.png", dpi=200, bbox_inches="tight")
print("saved", HERE / "block_contrast_bge.png")
