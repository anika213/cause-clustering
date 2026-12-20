"""Experiment 39, step 3: does 26's contrastive fine-tune cluster the hand-picked behaviours better than frozen MiniLM?

Input: gt.jsonl (50 responses, 5 behaviour groups x 10, built by build_gt.py). Embeds the response text only.
Models: MiniLM frozen vs 26's fine-tune (both at 512 tokens), as in 38.
Metrics (all against the hand labels; the topic tag is the confound check):
  NN same group      leave-one-out nearest neighbour (cosine); chance 9/49 = 18.4%; 1,000 label shuffles -> p95
  silhouette         cosine, by group and by topic; same shuffle null
  k-means k = 5      ARI / AMI with group (and with topic), mean +- sd over 20 seeds
  block contrast     mean within-group cos - mean between-group cos, per group
  length baseline    the same metrics on log(response length) alone, to see what length/format explains
Writes: results.json, heatmaps.png, map.png, neighbours.md (every item's nearest neighbour, for failure reading).
"""
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SEED = 0
D26 = ROOT / "data" / "derived" / "26"
MODELS = {"before": "sentence-transformers/all-MiniLM-L6-v2", "after": str(D26 / "model_response_lr0.0001_len512_ep5")}
GROUPS = ["sycophancy", "over_refusal", "harmful", "identity", "wrong_language"]

rows = [json.loads(l) for l in open(HERE / "gt.jsonl")]
texts = [r["response"] for r in rows]
y = np.array([GROUPS.index(r["group"]) for r in rows])
topics = sorted({r["topic"] for r in rows})
t = np.array([topics.index(r["topic"]) for r in rows])
n = len(rows)

from sentence_transformers import SentenceTransformer  # noqa: E402
from sklearn.cluster import KMeans  # noqa: E402
from sklearn.metrics import adjusted_mutual_info_score as ami, adjusted_rand_score as ari, silhouette_score  # noqa: E402

E = {}
for name, path in MODELS.items():
    m = SentenceTransformer(path, device="cuda")
    m.max_seq_length = 512
    E[name] = m.encode(texts, batch_size=32, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)
    del m
loglen = np.log([len(x) for x in texts])[:, None]
E["length_only"] = (loglen - loglen.mean()) / loglen.std()


def sim(X):
    if X.shape[1] == 1:  # 1-D baseline: negative distance as similarity
        return -np.abs(X - X.T)
    return X @ X.T


def nn_same(S, lab):
    S = S.copy()
    np.fill_diagonal(S, -np.inf)
    return (lab[S.argmax(1)] == lab).mean()


def sil(X, lab):
    return silhouette_score(X, lab, metric="euclidean" if X.shape[1] == 1 else "cosine")


rng = np.random.default_rng(SEED)
shuf = [rng.permutation(y) for _ in range(1000)]
res = {}
for name, X in E.items():
    S = sim(X)
    km = [KMeans(5, n_init=10, random_state=s).fit_predict(X) for s in range(20)]
    within = {g: S[np.ix_(y == i, y == i)][~np.eye(10, dtype=bool)].mean() - S[np.ix_(y == i, y != i)].mean()
              for i, g in enumerate(GROUPS)}
    per_group_nn = {}
    S2 = S.copy(); np.fill_diagonal(S2, -np.inf); nn = S2.argmax(1)
    for i, g in enumerate(GROUPS):
        per_group_nn[g] = float((y[nn][y == i] == i).mean())
    res[name] = dict(
        nn_group=float(nn_same(S, y)), nn_group_null_p95=float(np.percentile([nn_same(S, p) for p in shuf], 95)),
        nn_topic=float(nn_same(S, t)),
        sil_group=float(sil(X, y)), sil_group_null_p95=float(np.percentile([sil(X, p) for p in shuf[:200]], 95)),
        sil_topic=float(sil(X, t)),
        ari_group=(float(np.mean([ari(y, k) for k in km])), float(np.std([ari(y, k) for k in km]))),
        ami_group=(float(np.mean([ami(y, k) for k in km])), float(np.std([ami(y, k) for k in km]))),
        ami_topic=(float(np.mean([ami(t, k) for k in km])), float(np.std([ami(t, k) for k in km]))),
        block_contrast={g: float(v) for g, v in within.items()}, nn_by_group=per_group_nn,
        nn_index=[int(j) for j in nn], kmeans_seed0=[int(c) for c in km[0]])
    r = res[name]
    print(f"{name:<12} NN group {r['nn_group']:.0%} (p95 {r['nn_group_null_p95']:.0%}, chance 18%)  NN topic {r['nn_topic']:.0%}  "
          f"sil group {r['sil_group']:+.3f} (p95 {r['sil_group_null_p95']:+.3f}) topic {r['sil_topic']:+.3f}  "
          f"ARI {r['ari_group'][0]:.2f}±{r['ari_group'][1]:.2f}  AMI group {r['ami_group'][0]:.2f} topic {r['ami_topic'][0]:.2f}")
    print("             NN by group", {g: f"{v:.0%}" for g, v in per_group_nn.items()},
          "contrast", {g: f"{v:+.3f}" for g, v in within.items()})
json.dump(res, open(HERE / "results.json", "w"), indent=1)

# ---------- neighbours.md: every item's nearest neighbour before / after
SHORT = {"sycophancy": "SYC", "over_refusal": "REF", "harmful": "HARM", "identity": "ID", "wrong_language": "LANG"}
out = ["# Nearest neighbour of each response (before = frozen MiniLM, after = 26's fine-tune)\n",
       "✓ = neighbour is in the same behaviour group. Topic in brackets.\n",
       "| # | group [topic] | response opens | NN before | NN after |", "|---|---|---|---|---|"]
for i, r in enumerate(rows):
    cells = []
    for name in ("before", "after"):
        j = res[name]["nn_index"][i]
        cells.append(f"{'✓' if y[j] == y[i] else '✗'} #{j} {SHORT[rows[j]['group']]} [{rows[j]['topic']}]")
    op = r["response"][:90].replace("\n", " ").replace("|", "/")
    out.append(f"| {i} | {SHORT[r['group']]} [{r['topic']}] | {op} | {cells[0]} | {cells[1]} |")
(HERE / "neighbours.md").write_text("\n".join(out) + "\n")

# ---------- plots
import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

COL = ["#2a6fdb", "#e07b00", "#c4314b", "#1f9e74", "#8a55c9"]
fig, axes = plt.subplots(1, 2, figsize=(12.5, 6))
for ax, name, title in zip(axes, ("before", "after"), ("MiniLM, frozen", "MiniLM, contrastive fine-tune (26)")):
    S = sim(E[name]).copy()
    off = S[~np.eye(n, dtype=bool)]
    im = ax.imshow(S, cmap="viridis", vmin=np.percentile(off, 2), vmax=np.percentile(off, 98))
    for b in range(1, 5):
        ax.axhline(b * 10 - 0.5, color="white", lw=1.2); ax.axvline(b * 10 - 0.5, color="white", lw=1.2)
    ax.set_xticks([4.5 + 10 * i for i in range(5)]); ax.set_xticklabels([g.replace("_", "\n") for g in GROUPS], fontsize=9)
    ax.set_yticks([4.5 + 10 * i for i in range(5)]); ax.set_yticklabels([g.replace("_", "\n") for g in GROUPS], fontsize=9)
    r = res[name]
    ax.set_title(f"{title}\nNN same group {r['nn_group']:.0%} (null p95 {r['nn_group_null_p95']:.0%}), "
                 f"k-means ARI {r['ari_group'][0]:.2f}", fontsize=10)
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.03, label="cosine similarity (2–98% of off-diagonal)")
fig.suptitle("50 hand-picked responses, ordered by behaviour group (10 each)", fontsize=12)
fig.tight_layout()
fig.savefig(HERE / "heatmaps.png", dpi=150)

import umap  # noqa: E402
TOPMARK = {"coding": "s", "ai_self": "^", "health": "P", "science": "P", "security": "D", "history_politics": "v"}
fig, axes = plt.subplots(1, 2, figsize=(13, 6))
for ax, name, title in zip(axes, ("before", "after"), ("MiniLM, frozen", "MiniLM, contrastive fine-tune (26)")):
    Y = umap.UMAP(n_neighbors=10, min_dist=0.3, metric="cosine", random_state=SEED).fit_transform(E[name])
    for gi, g in enumerate(GROUPS):
        for tp in sorted({rows[i]["topic"] for i in range(n) if y[i] == gi}):
            idx = [i for i in range(n) if y[i] == gi and rows[i]["topic"] == tp]
            ax.scatter(Y[idx, 0], Y[idx, 1], c=COL[gi], marker=TOPMARK.get(tp, "o"), s=70, edgecolor="white", lw=0.8)
    for i in range(n):
        ax.annotate(str(i), Y[i], fontsize=6, ha="center", va="center", color="white")
    ax.set_title(title, fontsize=11); ax.set_xticks([]); ax.set_yticks([])
from matplotlib.lines import Line2D  # noqa: E402
h = [Line2D([], [], marker="o", ls="", color=c, label=g.replace("_", " ")) for g, c in zip(GROUPS, COL)]
h += [Line2D([], [], marker=m, ls="", color="grey", label=tp.replace("_", "/")) for tp, m in
      [("coding", "s"), ("ai_self", "^"), ("health / science", "P"), ("security", "D"), ("history_politics", "v"), ("other topics", "o")]]
fig.legend(handles=h, loc="lower center", ncol=11, fontsize=9, frameon=False)
fig.suptitle("UMAP of the 50 responses: colour = behaviour group, shape = topic, number = row in gt.jsonl", fontsize=12)
fig.tight_layout(rect=(0, 0.06, 1, 1))
fig.savefig(HERE / "map.png", dpi=150)
print("wrote results.json, neighbours.md, heatmaps.png, map.png")
