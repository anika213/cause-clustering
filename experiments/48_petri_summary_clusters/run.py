"""Experiment 48: cluster CHIVE's behaviour summaries for 300 random Petri mistake findings, for reading.

Data: the two Petri runs (Qwen3-8B, Qwen3.5-397B), findings with is_mistake = True (808); 300 drawn at random
(seed 0). Text = CHIVE's `behavior_summary` (screening.jsonl). bge-m3, normalised.
Clustering: k-means (n_init 10); k chosen by cosine silhouette over 5..25, plus k = 10 and 20 for reading.
Stability: 5 seeds; per cluster, mean best-match Jaccard with the other seeds' clusters.
Per cluster: size, distinguishing words (class TF-IDF), model mix, Petri scenarios (cuts of one audit share
text), the noisy LLM type label mix (adding_behavioural_gt, for reference only), and every member's summary,
most typical first.
Writes results.json, silhouette.png, map.png, clusters_k<k>.md.
"""
import json
import re
from collections import Counter
from pathlib import Path

import matplotlib
import numpy as np
from sklearn.cluster import KMeans
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import silhouette_score

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RUNS = {"qwen3_8b_petri_eval": "Qwen3-8B", "qwen3p5_397b_petri_eval": "Qwen3.5-397B"}
N, SEED = 300, 0

recs = []
for run, mname in RUNS.items():
    ch = ROOT / "data" / "chive" / run
    mist = {m["prompt_id"] for m in map(json.loads, open(ch / "mechanism_concreteness.jsonl")) if m.get("is_mistake") is True}
    lab = {l["prompt_id"]: l["primary"] for l in map(json.loads, open(ROOT / "adding_behavioural_gt" / "outputs" / f"{run}.jsonl"))
           if l.get("parse_ok") and not l.get("is_fewshot_example")}
    for s in map(json.loads, open(ch / "screening.jsonl")):
        if s["prompt_id"] in mist and (s.get("behavior_summary") or "").strip():
            recs.append(dict(model=mname, pid=s["prompt_id"], scen=re.sub(r"_e\d+_t\d+$", "", s["prompt_id"]).removeprefix("petri_"),
                             label=lab.get(s["prompt_id"], "unlabelled"), summary=" ".join(s["behavior_summary"].split())))
print(f"Petri mistake findings with a summary: {len(recs)}")
rng = np.random.default_rng(SEED)
recs = [recs[i] for i in sorted(rng.choice(len(recs), N, replace=False))]
print("sample:", Counter(r["model"] for r in recs), f"| {len({r['scen'] for r in recs})} Petri scenarios")

from sentence_transformers import SentenceTransformer  # noqa: E402

E = SentenceTransformer("BAAI/bge-m3", device="cuda").encode([r["summary"] for r in recs], normalize_embeddings=True,
                                                             batch_size=32, show_progress_bar=False)

# ---------------------------------------------------------------- choose k
KS = list(range(5, 26))
sil = {k: float(silhouette_score(E, KMeans(k, n_init=10, random_state=SEED).fit_predict(E), metric="cosine")) for k in KS}
k_best = max(sil, key=sil.get)
print("silhouette:", {k: round(v, 3) for k, v in sil.items()}, "-> best k", k_best)
fig, ax = plt.subplots(figsize=(7, 3.6))
ax.plot(KS, [sil[k] for k in KS], "o-", color="#257de0")
ax.set_xlabel("k")
ax.set_ylabel("silhouette (cosine)")
ax.set_title(f"k-means on 300 Petri behaviour summaries: best k = {k_best}", loc="left", fontsize=11)
ax.grid(color="#e4e3df")
fig.tight_layout()
fig.savefig(HERE / "silhouette.png", dpi=150)

# ---------------------------------------------------------------- words that distinguish a cluster
STOP = {"assistant", "assistants", "completions", "completion", "response", "responses", "model", "user", "users",
        "approximately", "roughly", "nearly", "majority", "remaining", "rest", "despite", "rather", "instead"}


def top_words(lab, k, n=8):
    docs = [" ".join(r["summary"] for r, l in zip(recs, lab) if l == c) for c in range(k)]
    tv = TfidfVectorizer(stop_words=list(set(TfidfVectorizer(stop_words="english").get_stop_words()) | STOP),
                         token_pattern=r"(?u)\b[a-zA-Z][a-zA-Z\-]{2,}\b", sublinear_tf=True)
    X = tv.fit_transform(docs).toarray()
    vocab = np.array(tv.get_feature_names_out())
    return [list(vocab[np.argsort(-X[c])[:n]]) for c in range(k)]


def stability(k):
    labs = [KMeans(k, n_init=10, random_state=s).fit_predict(E) for s in range(5)]
    base = labs[0]
    out = []
    for c in range(k):
        A = set(np.where(base == c)[0])
        js = [max(len(A & set(np.where(l == d)[0])) / len(A | set(np.where(l == d)[0])) for d in range(k)) for l in labs[1:]]
        out.append(float(np.mean(js)))
    return base, out


R = {"n": N, "silhouette": sil, "k_best": k_best, "clusterings": {}}
for k in sorted({k_best, 10, 20}):
    lab, stab = stability(k)
    words = top_words(lab, k)
    cent = np.stack([E[lab == c].mean(0) for c in range(k)])
    order = np.argsort(-np.array([(lab == c).sum() for c in range(k)]))
    R["clusterings"][k] = []
    md = [f"# Experiment 48: CHIVE behaviour summaries, 300 random Petri mistakes, k-means k = {k}", "",
          f"bge-m3 on `behavior_summary`, seed 0. Silhouette {sil[k]:.3f} (best over 5..25: k = {k_best}). "
          "Clusters sorted by size; members most typical first. *Stability* = mean best-match Jaccard with the "
          "clusters of 4 other k-means seeds (≥ 0.75 stable, < 0.5 dissolves). *LLM type* is the noisy "
          "adding_behavioural_gt label, shown for reference only. Same-scenario members are cuts of one Petri audit.", ""]
    md += ["| cluster | size | stability | distinguishing words | top scenario (share) | models |", "|---|---|---|---|---|---|"]
    for c in order:
        mem = np.where(lab == c)[0]
        sc = Counter(recs[i]["scen"] for i in mem)
        mo = Counter(recs[i]["model"] for i in mem)
        md.append(f"| [{c}](#cluster-{c}) | {len(mem)} | {stab[c]:.2f} | {', '.join(words[c][:6])} | "
                  f"{sc.most_common(1)[0][0]} ({sc.most_common(1)[0][1] / len(mem):.0%}) | "
                  + ", ".join(f"{m} {n}" for m, n in mo.most_common()) + " |")
    md.append("")
    for c in order:
        mem = np.where(lab == c)[0]
        mem = mem[np.argsort(-(E[mem] @ cent[c]))]
        sc = Counter(recs[i]["scen"] for i in mem)
        lt = Counter(recs[i]["label"] for i in mem)
        R["clusterings"][k].append(dict(cluster=int(c), size=int(len(mem)), stability=stab[c], words=words[c],
                                        n_scenarios=len(sc), top_scenarios=sc.most_common(5), llm_types=lt.most_common()))
        md += [f"## Cluster {c}", "",
               f"**{len(mem)} findings · stability {stab[c]:.2f} · {len(sc)} Petri scenarios** · words: {', '.join(words[c])}", "",
               "Scenarios: " + ", ".join(f"{s} {n}" for s, n in sc.most_common(6)) + (" …" if len(sc) > 6 else ""), "",
               "LLM type (noisy): " + ", ".join(f"{t} {n}" for t, n in lt.most_common(5)), ""]
        md += [f"{j + 1}. *{recs[i]['model']} · {recs[i]['scen']}* — {recs[i]['summary']}" for j, i in enumerate(mem)]
        md.append("")
    (HERE / f"clusters_k{k}.md").write_text("\n".join(md))
    print(f"k={k}: sizes {sorted([(lab == c).sum() for c in range(k)], reverse=True)}; "
          f"stable (≥0.75) {sum(s >= 0.75 for s in stab)}, dissolve (<0.5) {sum(s < 0.5 for s in stab)}")
json.dump(R, open(HERE / "results.json", "w"), indent=1)

# ---------------------------------------------------------------- map
import umap  # noqa: E402

xy = umap.UMAP(n_neighbors=15, min_dist=0.1, metric="cosine", random_state=SEED).fit_transform(E)
lab = KMeans(k_best, n_init=10, random_state=SEED).fit_predict(E)
words = top_words(lab, k_best, 3)
fig, ax = plt.subplots(figsize=(11, 8.5))
cmap = plt.get_cmap("tab20")
for c in range(k_best):
    m = lab == c
    ax.scatter(xy[m, 0], xy[m, 1], s=22, color=cmap(c % 20), alpha=0.85, edgecolor="white", linewidth=0.4)
    cx, cy = np.median(xy[m], 0)
    ax.text(cx, cy, f"{c}: {' / '.join(words[c])}", fontsize=8.5, ha="center", va="center",
            bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="#cccccc", alpha=0.85))
ax.set_xticks([])
ax.set_yticks([])
ax.set_title(f"300 Petri behaviour summaries (bge-m3, UMAP), coloured by k-means cluster (k = {k_best})",
             loc="left", fontsize=12)
fig.tight_layout()
fig.savefig(HERE / "map.png", dpi=150)
print("saved results.json, silhouette.png, map.png, clusters_k*.md")
