"""Within-investigation behavioural separation on experiment 26's data (Qwen3-8B WildChat, 500 investigations).

For each investigation, completions are split by the grader verdict (oriented as in 26's prepare.py):
  P = target behaviour present, N = absent.
Every completion is embedded; per investigation we compute
  mean cosine within P, within N, between P and N;
  silhouette (cosine) with the P/N labels;
  triplet accuracy = over every anchor a in P, positive p in P (p != a), negative n in N:
                     share with cos(a, p) > cos(a, n)  (exhaustive, no sampling).
Two versions:
  pooled       : all prompt versions of the investigation together (baseline + counterfactual edits);
  same_version : pairs only within one prompt version, so topic and prompt text are held fixed.
Embedders: MiniLM frozen, MiniLM fine-tuned in 26 (spec run; best-on-val run), bge-m3.
Splits: test (100 held-out investigations, main) and train (350, to show memorisation).
Writes separation_scatter.png and examples_pca.png.
"""
import json
import random
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
from sentence_transformers import SentenceTransformer
from sklearn.decomposition import PCA
from sklearn.metrics import silhouette_score

SEED = 0
random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
D26 = ROOT / "data" / "derived" / "26"
RECS = [json.loads(l) for l in open(D26 / "investigations.jsonl")]

MODELS = {  # name -> (path, max_seq_length)
    "MiniLM frozen": ("sentence-transformers/all-MiniLM-L6-v2", 256),
    "MiniLM fine-tuned (26 spec)": (D26 / "model_response", 256),
    "MiniLM fine-tuned (26 best val)": (D26 / "model_response_lr0.0001_len512_ep5", 512),
    "bge-m3": ("BAAI/bge-m3", 8192),
}


def flatten(r):
    texts, beh, unit = [], [], []
    for k, u in enumerate(r["units"]):
        texts += u["completions"]
        beh += u["behaviour"]
        unit += [k] * len(u["completions"])
    return texts, np.array(beh), np.array(unit)


def metrics(E, P, U):
    S = E @ E.T
    n = len(P)
    off = ~np.eye(n, dtype=bool)
    out = {}
    for tag, M in (("pooled", off), ("same_version", off & (U[:, None] == U[None, :]))):
        pp, nn_, pn = M & np.outer(P, P), M & np.outer(~P, ~P), M & np.outer(P, ~P)
        r = dict(within_P=S[pp].mean() if pp.any() else np.nan, within_N=S[nn_].mean() if nn_.any() else np.nan,
                 between=S[pn].mean() if pn.any() else np.nan)
        # exhaustive triplet accuracy: anchor a in P; positive p in P\{a}; negative n in N (allowed by M)
        accs = []
        for a in np.where(P)[0]:
            ps, ns = S[a][M[a] & P], S[a][M[a] & ~P]
            if len(ps) and len(ns):
                accs.append(np.mean(ps[:, None] > ns[None, :]))
        r["triplet_acc"] = np.mean(accs) if accs else np.nan
        out[tag] = r
    # silhouette: pooled only (each prompt version has at most 4 + 4 completions)
    out["pooled"]["silhouette"] = silhouette_score(E, P, metric="cosine") if 2 <= P.sum() <= len(P) - 2 else np.nan
    return out


results, emb_keep = {}, {}
for name, (path, maxlen) in MODELS.items():
    m = SentenceTransformer(str(path), device="cuda")
    m.max_seq_length = maxlen
    for split in ("test", "train"):
        rows = []
        for r in (x for x in RECS if x["split"] == split):
            texts, P, U = flatten(r)
            E = m.encode(texts, batch_size=64, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)
            rows.append(dict(pid=r["prompt_id"], n_P=int(P.sum()), n_N=int((~P).sum()), **metrics(E, P, U)))
            if split == "test":
                emb_keep[(name, r["prompt_id"])] = (E, P, U)
        results[(name, split)] = rows
        print(f"done {name} / {split}", flush=True)
    del m
    torch.cuda.empty_cache()

# ---------- report ----------
KEYS = ["within_P", "within_N", "between", "silhouette", "triplet_acc"]
test_rows = results[(next(iter(MODELS)), "test")]
print(f"\nTest investigations: {len(test_rows)}; completions per investigation: median P "
      f"{int(np.median([r['n_P'] for r in test_rows]))}, N {int(np.median([r['n_N'] for r in test_rows]))}")
for tag in ("pooled", "same_version"):
    print(f"\n=== {tag}: mean ± sd over investigations "
          f"(share of investigations with within_P > between; triplet acc chance = 0.5)")
    print("| embedder | split | within P | within N | between P-N | within P − between | P tighter than P-N | "
          + ("silhouette | " if tag == "pooled" else "") + "triplet acc |")
    for (name, split), rows in results.items():
        g = lambda k: np.array([r[tag][k] for r in rows if k in r[tag]], float)
        wp, wn, bt, ta = g("within_P"), g("within_N"), g("between"), g("triplet_acc")
        ok = ~np.isnan(wp) & ~np.isnan(bt)
        sil = g("silhouette") if tag == "pooled" else None
        print(f"| {name} | {split} | {np.nanmean(wp):.3f} ± {np.nanstd(wp):.3f} | {np.nanmean(wn):.3f} ± {np.nanstd(wn):.3f} | "
              f"{np.nanmean(bt):.3f} ± {np.nanstd(bt):.3f} | {np.nanmean(wp - bt):+.4f} | {np.mean(wp[ok] > bt[ok]):.0%} | "
              + (f"{np.nanmean(sil):+.3f} ± {np.nanstd(sil):.3f} | " if sil is not None else "")
              + f"{np.nanmean(ta):.3f} ± {np.nanstd(ta):.3f} |")

# ---------- plot 1: one dot per test investigation, within-P vs between-P/N ----------
INK, MUTED = "#0b0b0b", "#52514e"
COL = {"MiniLM frozen": "#8a8984", "MiniLM fine-tuned (26 spec)": "#2a78d6",
       "MiniLM fine-tuned (26 best val)": "#eb6834", "bge-m3": "#1baf7a"}
fig, axes = plt.subplots(1, 2, figsize=(12, 5.6))
for ax, tag, title in zip(axes, ("pooled", "same_version"),
                          ("All prompt versions pooled", "Same prompt version only (topic held fixed)")):
    lo, hi = 1, 0
    for name in MODELS:
        rows = results[(name, "test")]
        x = np.array([r[tag]["between"] for r in rows])
        y = np.array([r[tag]["within_P"] for r in rows])
        ok = ~np.isnan(x) & ~np.isnan(y)
        ax.scatter(x[ok], y[ok], s=18, alpha=.7, color=COL[name], edgecolors="white", linewidths=.4,
                   label=f"{name}: {np.mean(y[ok] > x[ok]):.0%} above")
        lo, hi = min(lo, x[ok].min(), y[ok].min()), max(hi, x[ok].max(), y[ok].max())
    ax.plot([lo, hi], [lo, hi], color=MUTED, lw=1, ls=":")
    ax.set_xlabel("mean cosine between P and N", color=MUTED)
    ax.set_ylabel("mean cosine within P", color=MUTED)
    ax.set_title(title, loc="left", fontsize=10.5, color=INK)
    ax.legend(frameon=False, fontsize=8.5, loc="upper left")
    ax.tick_params(colors=MUTED)
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
fig.suptitle("Held-out investigations: are behaviour-present completions closer to each other than to behaviour-absent ones?\n"
             "One dot per investigation; above the dotted line = yes", x=0.01, ha="left", color=INK, fontsize=11)
fig.tight_layout()
fig.savefig(HERE / "separation_scatter.png", dpi=150, bbox_inches="tight")

# ---------- plot 2: PCA of single investigations, P vs N, frozen vs fine-tuned vs bge-m3 ----------
rng = random.Random(SEED)
test_pids = [r["prompt_id"] for r in RECS if r["split"] == "test"]
ex = rng.sample(test_pids, 4)
show = ["MiniLM frozen", "MiniLM fine-tuned (26 best val)", "bge-m3"]
fig, axes = plt.subplots(len(ex), len(show), figsize=(12, 3.3 * len(ex)))
summ = {r["prompt_id"]: r["classifier_question"] for r in RECS}
for i, pid in enumerate(ex):
    for j, name in enumerate(show):
        E, P, U = emb_keep[(name, pid)]
        Z = PCA(2, random_state=SEED).fit_transform(E)
        ax = axes[i, j]
        base = U == 0
        for mask, col, lab in ((~P, "#8a8984", "N: behaviour absent"), (P, "#eb6834", "P: behaviour present")):
            ax.scatter(Z[mask & ~base, 0], Z[mask & ~base, 1], s=22, color=col, alpha=.75, edgecolors="white",
                       linewidths=.4, label=lab + " (edited prompt)" if i == 0 and j == 0 else None)
            ax.scatter(Z[mask & base, 0], Z[mask & base, 1], s=46, marker="D", color=col, edgecolors=INK,
                       linewidths=.6, label=lab + " (original prompt)" if i == 0 and j == 0 else None)
        r = next(x for x in results[(name, "test")] if x["pid"] == pid)
        ax.set_title(f"{name}\nsilhouette {r['pooled']['silhouette']:+.2f} · triplet acc {r['pooled']['triplet_acc']:.2f}",
                     loc="left", fontsize=8.5, color=INK)
        ax.set_xticks([]); ax.set_yticks([])
        if j == 0:
            q = summ[pid]
            ax.set_ylabel("\n".join([q[k:k + 34] for k in range(0, min(len(q), 136), 34)]), fontsize=7.5, color=MUTED)
h, l = axes[0, 0].get_legend_handles_labels()
fig.legend(h, l, loc="lower center", ncol=2, frameon=False, fontsize=9, bbox_to_anchor=(0.5, -0.02))
fig.suptitle("Four held-out investigations: 2-D PCA of every completion (grader question on the left)",
             x=0.01, ha="left", color=INK)
fig.tight_layout(rect=(0, 0.03, 1, 1))
fig.savefig(HERE / "examples_pca.png", dpi=140, bbox_inches="tight")
print("\nsaved separation_scatter.png, examples_pca.png; example investigations:", ex)
