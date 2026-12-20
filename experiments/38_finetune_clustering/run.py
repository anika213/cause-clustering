"""Experiment 38: how does 26's contrastive fine-tune change the clustering? (no behaviour labels used)

Data: qwen3_8b_wildchat_eval investigations NOT in 26's train/val (26's test 100 + all investigations outside its 500),
with a clear grader direction (28's rule). One text per investigation: the first completion showing the behaviour on
the original prompt. The LLM description and CHIVE's behaviour summary are carried along for reading only.
Embeddings: all-MiniLM-L6-v2 frozen ("before") vs 26's best-on-validation fine-tune ("after"), both 512 tokens.
Clustering: k-means k = 20 (n_init 10, seed 0) in each space. Also k = 10, 40 (AMI only).
Writes: clusters_before.md, clusters_after.md (every cluster, size, 8 random members), umap.png, crosstab.png,
results.json, and data/derived/38/ caches.
"""
import json
import os
import random
import re
from collections import Counter
from pathlib import Path

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_mutual_info_score as ami

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CHIVE, D26, OUT = ROOT / "data" / "chive", ROOT / "data" / "derived" / "26", ROOT / "data" / "derived" / "38"
OUT.mkdir(parents=True, exist_ok=True)
RUN, SEED, K = "qwen3_8b_wildchat_eval", 0, 20
MODELS = {"before": "sentence-transformers/all-MiniLM-L6-v2", "after": str(D26 / "model_response_lr0.0001_len512_ep5")}

# ---------------------------------------------------------------- data
used26 = {json.loads(l)["prompt_id"] for l in open(D26 / "investigations.jsonl") if json.loads(l)["split"] in ("train", "val")}
desc = {l["prompt_id"]: l.get("description", "") for l in map(json.loads, open(ROOT / "adding_behavioural_gt" / "outputs" / f"{RUN}.jsonl"))
        if l.get("parse_ok")}
screen = {s["prompt_id"]: s.get("behavior_completion_indices") or [] for s in map(json.loads, open(CHIVE / RUN / "screening.jsonl"))}
rows, why = [], Counter()
for line in open(CHIVE / RUN / "investigations.jsonl"):
    r = json.loads(line)
    pid = r["prompt_id"]
    if pid in used26:
        why["in 26 train/val"] += 1
        continue
    bv, comp = r["baseline_grader_verdicts"], r["completions"]
    idx = [i - 1 for i in screen.get(pid, []) if 0 <= i - 1 < len(bv)]
    share = sum(bool(bv[i]) for i in idx) / len(idx) if idx else None
    if share is None or 0.2 < share < 0.8:
        why["direction unclear"] += 1
        continue
    P = [c for c, v in zip(comp, bv) if c and c.strip() and bool(v) == (share >= 0.8)]
    if not P:
        why["no behaviour completion"] += 1
        continue
    rows.append(dict(prompt_id=pid, user=r.get("user_message") or "", response=P[0], description=desc.get(pid, ""),
                     summary=r.get("behavior_summary", ""), in26_test=False))
print(f"investigations used: {len(rows)}; skipped {dict(why)}")

# ---------------------------------------------------------------- embeddings
from sentence_transformers import SentenceTransformer  # noqa: E402

texts = [r["response"] for r in rows]
E = {}
for name, path in MODELS.items():
    cache = OUT / f"emb_{name}.npy"
    if cache.exists() and len(np.load(cache)) == len(texts):
        E[name] = np.load(cache)
        continue
    m = SentenceTransformer(path, device="cuda")
    m.max_seq_length = 512
    E[name] = m.encode(texts, batch_size=64, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)
    np.save(cache, E[name])
    del m

# ---------------------------------------------------------------- clustering
lab = {name: KMeans(K, n_init=10, random_state=SEED).fit_predict(X) for name, X in E.items()}
res = {"n": len(rows), "k": K, "ami_before_after": {}}
for k in (10, 20, 40):
    a = KMeans(k, n_init=10, random_state=SEED).fit_predict(E["before"])
    b = KMeans(k, n_init=10, random_state=SEED).fit_predict(E["after"])
    res["ami_before_after"][k] = float(ami(a, b))
print("AMI before vs after:", res["ami_before_after"])
for name in MODELS:
    res[f"sizes_{name}"] = np.bincount(lab[name], minlength=K).tolist()


def short(t, n):
    t = re.sub(r"\s+", " ", t or "").strip()
    return t[:n] + ("…" if len(t) > n else "")


rng = random.Random(SEED)
for name in MODELS:
    other = "after" if name == "before" else "before"
    X = E[name]
    L = lab[name]
    order = np.argsort(-np.bincount(L, minlength=K))
    lines = [f"# 38 clusters {name.upper()} fine-tuning ({'MiniLM frozen' if name == 'before' else '26 fine-tune'}), k = {K}",
             "", f"{len(rows)} Qwen3-8B WildChat investigations (not in 26's training), one behaviour completion each. "
             f"Clusters sorted by size. Each shows 8 random members: user turn, response, and (for reading only) the LLM "
             f"behaviour description. 'Goes to' = where this cluster's members land in the {other} clustering.", ""]
    for rank, c in enumerate(order):
        mem = np.where(L == c)[0]
        cent = X[mem].mean(0)
        tight = float((X[mem] @ cent / np.linalg.norm(cent)).mean())
        dest = Counter(lab[other][mem]).most_common(3)
        lines += [f"## {name} cluster {rank + 1} (id {c}) · {len(mem)} members · tightness {tight:.2f}",
                  "", "Goes to: " + ", ".join(f"{other} id {d} ({n / len(mem):.0%})" for d, n in dest), ""]
        for i in rng.sample(list(mem), min(8, len(mem))):
            r = rows[i]
            lines += [f"- **user:** {short(r['user'], 160)}", f"  **response:** {short(r['response'], 260)}",
                      f"  *description:* {short(r['description'] or r['summary'], 200)}", ""]
    (HERE / f"clusters_{name}.md").write_text("\n".join(lines))

# ---------------------------------------------------------------- plots
import umap  # noqa: E402

INK, MUTED = "#191919", "#666666"
cmap = plt.get_cmap("tab20")
fig, axes = plt.subplots(1, 2, figsize=(15, 7.2))
for ax, name in zip(axes, MODELS):
    Y = umap.UMAP(n_neighbors=15, min_dist=0.1, metric="cosine", random_state=SEED).fit_transform(E[name])
    for c in range(K):
        m = lab[name] == c
        ax.scatter(Y[m, 0], Y[m, 1], s=7, color=cmap(c % 20), alpha=0.8, lw=0)
        cx, cy = np.median(Y[m], 0)
        ax.text(cx, cy, str(c), fontsize=9, color=INK, ha="center", va="center", fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.75))
    ax.set_title(f"{'Before' if name == 'before' else 'After'} fine-tuning ({'MiniLM frozen' if name == 'before' else '26 fine-tune'})"
                 f" · k-means {K}, labels = cluster id", loc="left", fontsize=11.5, color=INK)
    ax.set_xticks([]); ax.set_yticks([])
    for s in ax.spines.values():
        s.set_visible(False)
fig.suptitle(f"Same {len(rows)} responses, clustered before vs after contrastive fine-tuning "
             f"(AMI between the two clusterings {res['ami_before_after'][K]:.2f})", x=0.01, ha="left", fontsize=13, color=INK)
fig.tight_layout()
fig.savefig(HERE / "umap.png", dpi=150)

# crosstab: before clusters (rows, by size) x after clusters (cols, by size)
ob = np.argsort(-np.bincount(lab["before"], minlength=K)); oa = np.argsort(-np.bincount(lab["after"], minlength=K))
T = np.zeros((K, K))
for b, a in zip(lab["before"], lab["after"]):
    T[np.where(ob == b)[0][0], np.where(oa == a)[0][0]] += 1
Tn = T / T.sum(1, keepdims=True)
fig, ax = plt.subplots(figsize=(8.5, 7.5))
ax.imshow(Tn, cmap="Blues", vmin=0, vmax=1)
ax.set_xticks(range(K), [str(c) for c in oa], fontsize=8); ax.set_yticks(range(K), [str(c) for c in ob], fontsize=8)
ax.set_xlabel("after cluster id (sorted by size)", color=MUTED); ax.set_ylabel("before cluster id (sorted by size)", color=MUTED)
ax.set_title("Where each before-cluster's members go after fine-tuning (row share)", loc="left", fontsize=11.5, color=INK)
fig.tight_layout()
fig.savefig(HERE / "crosstab.png", dpi=150)
json.dump(res, open(HERE / "results.json", "w"), indent=1)
print("wrote clusters_before.md, clusters_after.md, umap.png, crosstab.png")
