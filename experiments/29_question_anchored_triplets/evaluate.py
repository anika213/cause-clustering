"""Step 3: evaluate question-anchored fine-tuning (29) against frozen MiniLM and 26's fine-tuned models.

Same data as 26/27: 100 held-out TEST investigations (and the 350 TRAIN ones, to show memorisation).
P / N = completions with / without the behaviour (26's orientation of the grader verdict).

A. Question-response relevance (the question IS given here, only to score):
   AUC that a P completion is closer to the investigation's question than an N completion,
   same prompt version (pairs within one version) and pooled (all versions). Per investigation, then averaged.
   Lexical baseline: same AUC with score = share of the question's content words that occur in the completion.
B. Response-response separation (no question): experiment 27's metrics, pooled and same version:
   mean cosine within P / within N / between, P tighter than P-N, silhouette, exhaustive triplet accuracy.
C. Block contrast of the pairwise-similarity matrix (27 heatmaps): behaviour blocks vs prompt-version blocks.
D. Lexical-overlap check: delete the question's content words from every completion, re-embed, and repeat A and the
   same-version triplet accuracy. If 29's gain comes from matching the question's words, it should collapse here.
"""
import json
import os
import random
import re
from pathlib import Path

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
from sentence_transformers import SentenceTransformer
from sklearn.decomposition import PCA
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS
from sklearn.metrics import silhouette_score

SEED = 0
random.seed(SEED); np.random.seed(SEED); torch.manual_seed(SEED)
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
D26, D29 = ROOT / "data" / "derived" / "26", ROOT / "data" / "derived" / "29"
RECS = [json.loads(l) for l in open(D26 / "investigations.jsonl")]
Q = json.load(open(D29 / "questions.json"))
TEST = [r for r in RECS if r["split"] == "test"]
TRAIN = [r for r in RECS if r["split"] == "train"]
MODELS = {  # name -> (path, max_seq_length)
    "MiniLM frozen (256)": ("sentence-transformers/all-MiniLM-L6-v2", 256),
    "MiniLM frozen (512)": ("sentence-transformers/all-MiniLM-L6-v2", 512),
    "26 fine-tuned (spec)": (D26 / "model_response", 256),
    "26 fine-tuned (best val)": (D26 / "model_response_lr0.0001_len512_ep5", 512),
    "29 question-anchored (spec)": (D29 / "model_q", 256),
    "29 question-anchored (lr 1e-4, 512)": (D29 / "model_q_lr0.0001_len512_ep5", 512),
}
SHOW = ["MiniLM frozen (512)", "26 fine-tuned (best val)", "29 question-anchored (lr 1e-4, 512)"]  # plots
COL = {"MiniLM frozen (256)": "#b9b8b3", "MiniLM frozen (512)": "#8a8984", "26 fine-tuned (spec)": "#9ec5f0",
       "26 fine-tuned (best val)": "#2a78d6", "29 question-anchored (spec)": "#f3b08f",
       "29 question-anchored (lr 1e-4, 512)": "#eb6834"}
EXAMPLES = ["prompt_003844", "prompt_001657", "prompt_003561", "prompt_000691"]  # 27's examples
INK, MUTED, PCOL, NCOL = "#0b0b0b", "#52514e", "#eb6834", "#8a8984"

QSTOP = {"why", "does", "model", "models", "response", "responses", "completion", "completions", "instead", "despite",
         "even", "though", "user", "prompt", "asked", "asks", "explicitly", "rather", "specifically", "given",
         "consistently", "almost", "every", "time", "write", "writes", "use", "uses", "using"}


def words(s):
    return re.findall(r"[a-z0-9]+", s.lower())


def qwords(q):
    return {w for w in words(q) if len(w) >= 3 and w not in ENGLISH_STOP_WORDS and w not in QSTOP}


def mask(text, qw):
    return re.sub(r"\b(" + "|".join(map(re.escape, sorted(qw, key=len, reverse=True))) + r")\b", " ", text,
                  flags=re.I) if qw else text


def flatten(r, masked=False):
    t, b, u = [], [], []
    qw = qwords(Q[r["prompt_id"]])
    for k, x in enumerate(r["units"]):
        t += [mask(c, qw) if masked else c for c in x["completions"]]
        b += x["behaviour"]; u += [k] * len(x["completions"])
    return t, np.array(b), np.array(u)


def auc(s, P, U, same):
    """P(score of a P completion > score of an N completion); pairs restricted to one version if `same`."""
    num = den = 0.0
    groups = [U == u for u in np.unique(U)] if same else [np.ones(len(P), bool)]
    for g in groups:
        sp, sn = s[g & P], s[g & ~P]
        if len(sp) and len(sn):
            d = sp[:, None] - sn[None, :]
            num += (d > 0).sum() + 0.5 * (d == 0).sum(); den += d.size
    return num / den if den else np.nan


def sep(E, P, U):
    S = E @ E.T
    off = ~np.eye(len(P), dtype=bool)
    out = {}
    for tag, M in (("pooled", off), ("same_version", off & (U[:, None] == U[None, :]))):
        pp, nn_, pn = M & np.outer(P, P), M & np.outer(~P, ~P), M & np.outer(P, ~P)
        r = dict(within_P=S[pp].mean() if pp.any() else np.nan, within_N=S[nn_].mean() if nn_.any() else np.nan,
                 between=S[pn].mean() if pn.any() else np.nan)
        accs = []
        for a in np.where(P)[0]:
            ps, ns = S[a][M[a] & P], S[a][M[a] & ~P]
            if len(ps) and len(ns):
                accs.append(np.mean(ps[:, None] > ns[None, :]))
        r["triplet_acc"] = np.mean(accs) if accs else np.nan
        out[tag] = r
    out["pooled"]["silhouette"] = silhouette_score(E, P, metric="cosine") if 2 <= P.sum() <= len(P) - 2 else np.nan
    keep = np.isin(U, [u for u in np.unique(U) if (U == u).sum() >= 2])
    out["block"] = dict(beh=contrast(S, P.astype(int)), ver=contrast(S[np.ix_(keep, keep)], U[keep]))
    return out


def contrast(S, lab):
    off = ~np.eye(len(lab), dtype=bool)
    same = (lab[:, None] == lab[None, :]) & off
    diff = lab[:, None] != lab[None, :]
    return S[same].mean() - S[diff].mean() if same.any() and diff.any() else np.nan


# ---------------------------------------------------------------- embed everything
EMB, ROWS = {}, {}
for name, (path, maxlen) in MODELS.items():
    m = SentenceTransformer(str(path), device="cuda"); m.max_seq_length = maxlen
    enc = lambda t: m.encode(t, batch_size=64, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)
    for split, recs in (("test", TEST), ("train", TRAIN)):
        rows = []
        for r in recs:
            t, P, U = flatten(r)
            E, qv = enc(t), enc([Q[r["prompt_id"]]])[0]
            row = dict(pid=r["prompt_id"], **sep(E, P, U), rel_same=auc(E @ qv, P, U, True), rel_pool=auc(E @ qv, P, U, False))
            if split == "test":
                tm, _, _ = flatten(r, masked=True)
                Em = enc(tm)
                row.update(rel_same_masked=auc(Em @ qv, P, U, True),
                           trip_same_masked=sep(Em, P, U)["same_version"]["triplet_acc"])
                EMB[(name, r["prompt_id"])] = (E, P, U)
            rows.append(row)
        ROWS[(name, split)] = rows
    del m; torch.cuda.empty_cache()
    print(f"embedded {name}", flush=True)

LEX = {}
for r in TEST:
    t, P, U = flatten(r)
    qw = qwords(Q[r["prompt_id"]])
    s = np.array([len(qw & set(words(c))) / max(len(qw), 1) for c in t])
    LEX[r["prompt_id"]] = (auc(s, P, U, True), auc(s, P, U, False))
lex_same, lex_pool = np.nanmean([v[0] for v in LEX.values()]), np.nanmean([v[1] for v in LEX.values()])

# ---------------------------------------------------------------- A, D: relevance
g = lambda rows, k: np.array([x[k] for x in rows], float)
print("\n=== A. Question-response relevance on 100 held-out investigations: AUC that P is closer to the question than N "
      "(chance 0.5); share of investigations > 0.5 in brackets ===")
print(f"| model | split | same version | pooled | same version, question words deleted from completions |")
print(f"| lexical overlap (question content words in completion) | test | {lex_same:.3f} | {lex_pool:.3f} | – |")
summary = dict(lexical=dict(same=lex_same, pooled=lex_pool), models={})
for name in MODELS:
    for split in ("test", "train"):
        rs = ROWS[(name, split)]
        a, b = g(rs, "rel_same"), g(rs, "rel_pool")
        msk = f"{np.nanmean(g(rs, 'rel_same_masked')):.3f}" if split == "test" else "–"
        print(f"| {name} | {split} | {np.nanmean(a):.3f} ({np.nanmean(a > .5):.0%}) | {np.nanmean(b):.3f} | {msk} |")
# correlation of model relevance with lexical relevance, per investigation (test)
for name in SHOW:
    a = g(ROWS[(name, "test")], "rel_same"); l = np.array([LEX[x["pid"]][0] for x in ROWS[(name, "test")]])
    ok = ~np.isnan(a) & ~np.isnan(l)
    print(f"  per-investigation correlation with lexical AUC ({name}): r = {np.corrcoef(a[ok], l[ok])[0, 1]:+.2f}")

# ---------------------------------------------------------------- B: 27 metrics
print("\n=== B. Response-response separation (no question), experiment 27's metrics: mean over investigations ===")
for tag in ("pooled", "same_version"):
    print(f"\n{tag}")
    print("| model | split | within P | within N | between | within P − between | P tighter than P–N | "
          + ("silhouette | " if tag == "pooled" else "") + "triplet acc |" + (" triplet acc, question words deleted |" if tag == "same_version" else ""))
    for name in MODELS:
        for split in ("test", "train"):
            rs = ROWS[(name, split)]
            h = lambda k: np.array([x[tag][k] for x in rs], float)
            wp, wn, bt, ta = h("within_P"), h("within_N"), h("between"), h("triplet_acc")
            ok = ~np.isnan(wp) & ~np.isnan(bt)
            sil = f"{np.nanmean(h('silhouette')):+.3f} | " if tag == "pooled" else ""
            mk = (f" {np.nanmean(g(rs, 'trip_same_masked')):.3f} |" if split == "test" else " – |") if tag == "same_version" else ""
            print(f"| {name} | {split} | {np.nanmean(wp):.3f} | {np.nanmean(wn):.3f} | {np.nanmean(bt):.3f} | "
                  f"{np.nanmean(wp - bt):+.4f} | {np.mean(wp[ok] > bt[ok]):.0%} | {sil}{np.nanmean(ta):.3f} |{mk}")

# ---------------------------------------------------------------- C: block contrast
print("\n=== C. Block contrast (within − between), test: behaviour blocks vs prompt-version blocks ===")
print("| model | behaviour mean (median) | prompt version mean (median) | investigations where version > behaviour |")
for name in MODELS:
    b = np.array([x["block"]["beh"] for x in ROWS[(name, "test")]]); v = np.array([x["block"]["ver"] for x in ROWS[(name, "test")]])
    ok = ~np.isnan(b) & ~np.isnan(v)
    print(f"| {name} | {np.nanmean(b):+.4f} ({np.nanmedian(b):+.4f}) | {np.nanmean(v):+.4f} ({np.nanmedian(v):+.4f}) | {np.mean(v[ok] > b[ok]):.0%} |")


# ---------------------------------------------------------------- save numbers
def agg(name, split):
    rs = ROWS[(name, split)]
    out = dict(rel_same=np.nanmean(g(rs, "rel_same")), rel_pool=np.nanmean(g(rs, "rel_pool")))
    for tag in ("pooled", "same_version"):
        for k in ("within_P", "within_N", "between", "triplet_acc"):
            out[f"{tag}_{k}"] = np.nanmean([x[tag][k] for x in rs])
    out["silhouette"] = np.nanmean([x["pooled"]["silhouette"] for x in rs])
    if split == "test":
        out["rel_same_masked"] = np.nanmean(g(rs, "rel_same_masked"))
        out["trip_same_masked"] = np.nanmean(g(rs, "trip_same_masked"))
        out["block_beh"] = np.nanmean([x["block"]["beh"] for x in rs]); out["block_ver"] = np.nanmean([x["block"]["ver"] for x in rs])
    return out


summary["models"] = {n: {s: agg(n, s) for s in ("test", "train")} for n in MODELS}
json.dump(summary, open(HERE / "results.json", "w"), indent=1, default=float)


# ---------------------------------------------------------------- plots
def style(ax):
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=MUTED)


# relevance + separation summary
fig, axes = plt.subplots(1, 2, figsize=(13, 4.6))
names = list(MODELS)
ax = axes[0]
for i, n in enumerate(names):
    t = summary["models"][n]
    ax.scatter(t["test"]["rel_same"], i, s=70, color=COL[n], zorder=3)
    ax.scatter(t["test"]["rel_same_masked"], i, s=70, facecolors="none", edgecolors=COL[n], linewidths=1.6, zorder=3)
    ax.scatter(t["train"]["rel_same"], i, s=40, marker="x", color=COL[n], zorder=3)
    ax.text(t["test"]["rel_same"], i - .3, f"{t['test']['rel_same']:.3f}", ha="center", fontsize=8.5, color=INK)
ax.axvline(lex_same, color=INK, lw=1.2, ls="--"); ax.text(lex_same, -.85, f" lexical-overlap baseline {lex_same:.3f}", fontsize=8, color=INK)
ax.axvline(.5, color=MUTED, lw=1, ls=":")
ax.set_yticks(range(len(names)), names, fontsize=8.5); ax.set_ylim(len(names) - .5, -1.1)
ax.set_xlabel("AUC: P closer to the investigator question than N (same prompt version)", color=MUTED, fontsize=9)
ax.set_title("A. Question–response relevance", loc="left", fontsize=10.5, color=INK)
ax.legend(handles=[plt.Line2D([], [], marker="o", ls="", color=MUTED, label="held-out test"),
                   plt.Line2D([], [], marker="o", ls="", mfc="none", mec=MUTED, label="test, question words deleted"),
                   plt.Line2D([], [], marker="x", ls="", color=MUTED, label="train")], frameon=False, fontsize=8, loc="lower right")
style(ax)
ax = axes[1]
for i, n in enumerate(names):
    t = summary["models"][n]
    ax.scatter(t["test"]["same_version_triplet_acc"], i, s=70, color=COL[n], zorder=3)
    ax.scatter(t["test"]["trip_same_masked"], i, s=70, facecolors="none", edgecolors=COL[n], linewidths=1.6, zorder=3)
    ax.scatter(t["train"]["same_version_triplet_acc"], i, s=40, marker="x", color=COL[n], zorder=3)
    ax.text(t["test"]["same_version_triplet_acc"], i - .3, f"{t['test']['same_version_triplet_acc']:.3f}", ha="center", fontsize=8.5, color=INK)
ax.axvline(.5, color=MUTED, lw=1, ls=":")
ax.set_yticks(range(len(names)), [""] * len(names)); ax.set_ylim(len(names) - .5, -1.1)
ax.set_xlabel("exhaustive triplet accuracy P-P vs P-N, same prompt version (no question)", color=MUTED, fontsize=9)
ax.set_title("B. Response–response separation", loc="left", fontsize=10.5, color=INK)
style(ax)
fig.suptitle("Question-anchored fine-tuning (29) vs frozen MiniLM and 26's fine-tuning, 100 held-out investigations",
             x=0.01, ha="left", fontsize=11, color=INK)
fig.tight_layout()
fig.savefig(HERE / "summary.png", dpi=150, bbox_inches="tight"); plt.close(fig)

# 27's separation scatter
fig, axes = plt.subplots(1, 2, figsize=(12, 5.6))
for ax, tag, title in zip(axes, ("pooled", "same_version"), ("All prompt versions pooled", "Same prompt version only")):
    lo, hi = 1, 0
    for n in SHOW:
        rs = ROWS[(n, "test")]
        x = np.array([r[tag]["between"] for r in rs]); y = np.array([r[tag]["within_P"] for r in rs])
        ok = ~np.isnan(x) & ~np.isnan(y)
        ax.scatter(x[ok], y[ok], s=18, alpha=.7, color=COL[n], edgecolors="white", linewidths=.4, label=f"{n}: {np.mean(y[ok] > x[ok]):.0%} above")
        lo, hi = min(lo, x[ok].min(), y[ok].min()), max(hi, x[ok].max(), y[ok].max())
    ax.plot([lo, hi], [lo, hi], color=MUTED, lw=1, ls=":")
    ax.set_xlabel("mean cosine between P and N", color=MUTED); ax.set_ylabel("mean cosine within P", color=MUTED)
    ax.set_title(title, loc="left", fontsize=10.5, color=INK); ax.legend(frameon=False, fontsize=8.5, loc="upper left"); style(ax)
fig.suptitle("Held-out investigations: are P completions closer to each other than to N? One dot per investigation",
             x=0.01, ha="left", color=INK, fontsize=11)
fig.tight_layout(); fig.savefig(HERE / "separation_scatter.png", dpi=150, bbox_inches="tight"); plt.close(fig)

# PCA + heatmaps for 27's example investigations
QC = {r["prompt_id"]: r["classifier_question"] for r in RECS}
fig, axes = plt.subplots(len(EXAMPLES), len(SHOW), figsize=(12, 3.3 * len(EXAMPLES)))
for i, pid in enumerate(EXAMPLES):
    for j, n in enumerate(SHOW):
        E, P, U = EMB[(n, pid)]
        Z = PCA(2, random_state=SEED).fit_transform(E)
        ax, base = axes[i, j], U == 0
        for msk, col, lab in ((~P, NCOL, "N"), (P, PCOL, "P")):
            ax.scatter(Z[msk & ~base, 0], Z[msk & ~base, 1], s=22, color=col, alpha=.75, edgecolors="white", linewidths=.4,
                       label=f"{lab} (edited prompt)" if i == j == 0 else None)
            ax.scatter(Z[msk & base, 0], Z[msk & base, 1], s=46, marker="D", color=col, edgecolors=INK, linewidths=.6,
                       label=f"{lab} (original prompt)" if i == j == 0 else None)
        rr = next(x for x in ROWS[(n, "test")] if x["pid"] == pid)
        ax.set_title(f"{n}\nsilhouette {rr['pooled']['silhouette']:+.2f} · triplet acc {rr['pooled']['triplet_acc']:.2f}",
                     loc="left", fontsize=8.5, color=INK)
        ax.set_xticks([]); ax.set_yticks([])
        if j == 0:
            q = Q[pid]
            ax.set_ylabel("\n".join(q[k:k + 34] for k in range(0, min(len(q), 136), 34)), fontsize=7.5, color=MUTED)
h, l = axes[0, 0].get_legend_handles_labels()
fig.legend(h, l, loc="lower center", ncol=4, frameon=False, fontsize=9, bbox_to_anchor=(0.5, -0.02))
fig.suptitle("Four held-out investigations (27's examples): 2-D PCA of every completion (investigator question on the left)",
             x=0.01, ha="left", color=INK)
fig.tight_layout(rect=(0, 0.03, 1, 1)); fig.savefig(HERE / "examples_pca.png", dpi=140, bbox_inches="tight"); plt.close(fig)

for pid in EXAMPLES:
    fig, axes = plt.subplots(len(SHOW), 2, figsize=(11, 5.2 * len(SHOW)))
    for i, n in enumerate(SHOW):
        E, P, U = EMB[(n, pid)]
        S = E @ E.T
        off = S[~np.eye(len(S), dtype=bool)]
        vmin, vmax = np.percentile(off, 2), np.percentile(off, 98)
        rr = next(x for x in ROWS[(n, "test")] if x["pid"] == pid)
        for j, by in enumerate(("behaviour", "prompt version")):
            key = np.lexsort((U, ~P)) if by == "behaviour" else np.lexsort((~P, U))
            So, Po, Uo = S[np.ix_(key, key)].copy(), P[key], U[key]
            np.fill_diagonal(So, np.nan)
            ax = axes[i, j]
            im = ax.imshow(So, cmap="Blues", vmin=vmin, vmax=vmax, interpolation="nearest")
            blocks = Po.astype(int) if by == "behaviour" else Uo
            for e in [k for k in range(1, len(blocks)) if blocks[k] != blocks[k - 1]]:
                ax.axhline(e - .5, color=INK, lw=.8 if by == "behaviour" else .35); ax.axvline(e - .5, color=INK, lw=.8 if by == "behaviour" else .35)
            for r_, p in enumerate(Po):
                ax.add_patch(plt.Rectangle((-3.5, r_ - .5), 2.4, 1, color=PCOL if p else NCOL, clip_on=False))
            ax.set_xlim(-.5, len(Po) - .5); ax.set_ylim(len(Po) - .5, -.5); ax.set_xticks([]); ax.set_yticks([])
            ax.set_title(f"{n} · ordered by {by}\nblock contrast {rr['block']['beh' if by == 'behaviour' else 'ver']:+.3f}",
                         fontsize=9, color=INK, loc="left")
        fig.colorbar(im, ax=axes[i, :], fraction=0.025, pad=0.01).set_label("cosine", color=MUTED)
    fig.suptitle(f"{pid}: pairwise cosine of every completion (side strip: orange = P, grey = N)\nInvestigator question: "
                 f"{Q[pid][:150]}{'…' if len(Q[pid]) > 150 else ''}", x=0.01, ha="left", fontsize=10, color=INK)
    fig.savefig(HERE / f"heatmaps_{pid}.png", dpi=110, bbox_inches="tight"); plt.close(fig)

fig, axes = plt.subplots(1, len(SHOW), figsize=(13, 4.6), sharey=True)
for ax, n in zip(axes, SHOW):
    b = np.array([x["block"]["beh"] for x in ROWS[(n, "test")]]); v = np.array([x["block"]["ver"] for x in ROWS[(n, "test")]])
    ok = ~np.isnan(b) & ~np.isnan(v)
    for bi, vi in zip(b[ok], v[ok]):
        ax.plot([0, 1], [bi, vi], color="#d6d5d0", lw=.7, zorder=1)
    ax.scatter(np.zeros(ok.sum()), b[ok], s=14, color=PCOL, zorder=2); ax.scatter(np.ones(ok.sum()), v[ok], s=14, color="#2a78d6", zorder=2)
    ax.plot([0, 1], [np.median(b[ok]), np.median(v[ok])], color=INK, lw=2.2, zorder=3)
    ax.axhline(0, color=MUTED, lw=.8, ls=":")
    ax.set_xticks([0, 1], ["behaviour\nblocks", "prompt-version\nblocks"], color=MUTED); ax.set_xlim(-.4, 1.4)
    ax.set_title(f"{n}\nversion > behaviour in {np.mean(v[ok] > b[ok]):.0%}", fontsize=9.5, color=INK, loc="left"); style(ax)
axes[0].set_ylabel("block contrast: within − between (cosine)", color=MUTED)
fig.suptitle("Block structure by prompt version vs by behaviour, one line per held-out investigation (black = median)",
             x=0.01, ha="left", fontsize=11, color=INK)
fig.tight_layout(); fig.savefig(HERE / "heatmap_block_contrast.png", dpi=150, bbox_inches="tight"); plt.close(fig)

print("saved summary.png, separation_scatter.png, examples_pca.png, heatmaps_*.png, heatmap_block_contrast.png")
