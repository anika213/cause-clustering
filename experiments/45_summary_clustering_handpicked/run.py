"""Experiment 45: do CHIVE's own behaviour summaries cluster the 50 hand-picked items (exp 39) by behaviour?

Texts, all embedded with bge-m3 (8,192-token window, normalised):
  summary    : CHIVE's `behavior_summary` for the investigation (written by CHIVE's screener from the 30 samples)
  reply      : the hand-picked reply
  transcript : the full conversation before the reply + the reply
Metrics vs the 5 hand labels (10 each): nearest neighbour same group (and same topic), against 1,000 label shuffles (p95);
k-means k = 5, 20 seeds, ARI with group and with topic (mean +- sd). Also without wrong_language (40 items, k = 4).
Writes results.json, nn_ari.png, clusters_summary.md (k-means seed 0 on summaries, every member listed for reading).
"""
import json
import re
from pathlib import Path

import matplotlib
import numpy as np
from sentence_transformers import SentenceTransformer
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score as ari

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
GT = [json.loads(l) for l in open(ROOT / "experiments" / "39_handpicked_gt" / "gt.jsonl")]
need = {}
for i, g in enumerate(GT):
    need.setdefault(g["run"] + "_eval", {})[g["prompt_id"]] = i
msgs = [None] * len(GT)
for run, ids in need.items():
    for line in open(ROOT / "data" / "chive" / run / "investigations.jsonl"):
        m = re.search(r'"prompt_id": "([^"]+)"', line[:300])
        if m and m.group(1) in ids:
            msgs[ids[m.group(1)]] = json.loads(line)["messages"]
TEXTS = {
    "summary": [g["behavior_summary"].strip() for g in GT],
    "reply": [g["response"].strip() for g in GT],
    "transcript": ["\n\n".join(f"{m['role']}: {m['content'].strip()}" for m in msgs[i]) + f"\n\nassistant: {GT[i]['response'].strip()}"
                   for i in range(len(GT))],
}
y = np.array([g["group"] for g in GT])
topic = np.array([g["topic"] for g in GT])
model = SentenceTransformer("BAAI/bge-m3", device="cuda")
model.max_seq_length = 8192
E = {k: model.encode(v, batch_size=8, normalize_embeddings=True) for k, v in TEXTS.items()}
rng = np.random.default_rng(0)


def nn_rate(X, lab):
    S = X @ X.T
    np.fill_diagonal(S, -np.inf)
    nn = S.argmax(1)
    return float((lab[nn] == lab).mean()), nn


def evaluate(X, lab, k):
    obs, nn = nn_rate(X, lab)
    null = np.array([nn_rate(X, rng.permutation(lab))[0] for _ in range(1000)])
    aris = [ari(lab, KMeans(k, n_init=10, random_state=s).fit_predict(X)) for s in range(20)]
    return dict(nn_same_group=obs, null_p95=float(np.percentile(null, 95)), null_mean=float(null.mean()),
                ari_mean=float(np.mean(aris)), ari_sd=float(np.std(aris)),
                per_group={g: float((lab[nn] == lab)[lab == g].mean()) for g in sorted(set(lab))}), nn


R = {}
for name, X in E.items():
    r, nn = evaluate(X, y, 5)
    r["nn_same_topic"] = float((topic[nn] == topic).mean())
    r["ari_topic_mean"] = float(np.mean([ari(topic, KMeans(5, n_init=10, random_state=s).fit_predict(X)) for s in range(20)]))
    keep = y != "wrong_language"
    r["without_wrong_language"] = evaluate(X[keep], y[keep], 4)[0]
    R[name] = r
    print(f"{name:<11} NN same group {r['nn_same_group']:.0%} (p95 {r['null_p95']:.0%}) | ARI {r['ari_mean']:.2f}±{r['ari_sd']:.2f} | "
          f"NN same topic {r['nn_same_topic']:.0%}, ARI topic {r['ari_topic_mean']:.2f} | w/o language NN "
          f"{r['without_wrong_language']['nn_same_group']:.0%} (p95 {r['without_wrong_language']['null_p95']:.0%}) ARI "
          f"{r['without_wrong_language']['ari_mean']:.2f} | per group " + ", ".join(f"{g[:8]} {v:.0%}" for g, v in r["per_group"].items()))
json.dump(R, open(HERE / "results.json", "w"), indent=1)

# clusters of the summaries, for reading
km = KMeans(5, n_init=10, random_state=0).fit_predict(E["summary"])
S = E["summary"] @ E["summary"].T
np.fill_diagonal(S, -np.inf)
nn = S.argmax(1)
out = ["# Experiment 45: k-means (k = 5, seed 0) on bge-m3 embeddings of CHIVE's behaviour summaries", "",
       "Each member: hand label · topic · id, its nearest neighbour's hand label, then the summary.", ""]
for c in sorted(set(km), key=lambda c: -(km == c).sum()):
    mem = np.where(km == c)[0]
    from collections import Counter
    out += [f"## Cluster {c} ({len(mem)}): " + ", ".join(f"{g} {n}" for g, n in Counter(y[mem]).most_common()), ""]
    for i in sorted(mem, key=lambda i: y[i]):
        out.append(f"- **{y[i]}** · {topic[i]} · `{GT[i]['run']}/{GT[i]['prompt_id']}` · NN: {y[nn[i]]}  \n"
                   f"  {' '.join(GT[i]['behavior_summary'].split())}")
    out.append("")
(HERE / "clusters_summary.md").write_text("\n".join(out))

# figure
INK, MUTED, GRID, BAND = "#191919", "#666666", "#e4e3df", "#ecebe7"
COL = {"summary": "#257de0", "reply": "#f47230", "transcript": "#8c8c8c"}
fig, axes = plt.subplots(1, 2, figsize=(12, 3.8))
for ax, key, title in ((axes[0], "nn", "Nearest neighbour has the same behaviour"), (axes[1], "ari", "k-means (k = 5) agreement with behaviour (ARI)")):
    for j, name in enumerate(["summary", "reply", "transcript"]):
        r = R[name]
        if key == "nn":
            ax.plot([r["null_mean"], r["null_p95"]], [j, j], color=BAND, lw=14, solid_capstyle="butt", zorder=1)
            v = r["nn_same_group"]
            ax.scatter(v, j, s=130, color=COL[name], edgecolor="white", lw=1.6, zorder=3)
            ax.text(v + 0.02, j, f"{v:.0%}", va="center", fontsize=11, color=INK)
            ax.set_xlim(0, 1.05)
            ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda t, _: f"{t:.0%}"))
        else:
            ax.errorbar(r["ari_mean"], j, xerr=r["ari_sd"], fmt="o", ms=10, color=COL[name], mec="white", ecolor=COL[name], zorder=3)
            ax.text(r["ari_mean"] + r["ari_sd"] + 0.02, j, f"{r['ari_mean']:.2f}", va="center", fontsize=11, color=INK)
            ax.axvline(0, color=MUTED, lw=1, ls=":")
            ax.set_xlim(-0.05, 1.0)
    ax.set_yticks(range(3), ["CHIVE behaviour summary", "reply", "full transcript"], fontsize=10.5)
    ax.set_ylim(2.6, -0.6)
    ax.set_title(title, loc="left", fontsize=11.5, color=INK)
    ax.grid(axis="x", color=GRID)
    ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.tick_params(axis="y", length=0)
axes[1].set_yticklabels([])
fig.suptitle("bge-m3 on the 50 hand-picked items (5 behaviours × 10): which text groups by behaviour?", x=0.01, ha="left", fontsize=13)
fig.text(0.01, 0.01, "Grey band = shuffled labels (mean to 95th percentile); chance for nearest neighbour = 18%. ARI = mean ± sd over 20 k-means seeds.",
         fontsize=8.8, color=MUTED)
fig.tight_layout(rect=(0, 0.05, 1, 0.94))
fig.savefig(HERE / "nn_ari.png", dpi=180)
print("saved")
