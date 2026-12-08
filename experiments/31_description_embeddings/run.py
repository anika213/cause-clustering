"""Experiment 31: embed the LLM-generated behavioural descriptions directly (bge-m3). Do they cluster meaningfully?

Caveat: the description and the primary type come from the same LLM call, so agreement with the type is partly
built in. The informative parts: is topic gone (Petri domains), are the clusters interpretable, and is there
structure finer than (or across) the 19 types?

Part A, Petri (28's set: qwen3_8b_petri, distributional filter, 6 types, 445 investigations, topic = Petri domain):
  embed three texts per investigation with bge-m3 -- the LLM description, the investigator question (names the
  topic and detail), and a response (28's first behaviour completion, as reference).
  NN same type / same domain with own script family barred (macro), within-scenario-shuffle null;
  silhouette by type vs domain; pair AUC (same type + different domain closer than different type + same domain).
Part B, all 9 runs (every investigation kept by the distributional filter):
  k-means (k = 25) on description embeddings; ARI / AMI with the primary type; per cluster: size, top types,
  runs, distinctive words and the descriptions nearest the centroid. Then k-means (k = 4) inside the largest type.
Writes petri_umap.png, clusters.md, results.json.
"""
import glob
import json
import os
import random
import re
import sys
from collections import Counter
from pathlib import Path

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
from sentence_transformers import SentenceTransformer
from sklearn.cluster import KMeans
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS
from sklearn.metrics import adjusted_mutual_info_score, adjusted_rand_score, silhouette_score

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CHIVE = ROOT / "data" / "chive"
sys.path.insert(0, str(ROOT / "adding_behavioural_gt")); sys.path.insert(0, str(ROOT))
from distributional_filter import chive_tags, flags  # noqa: E402
from build_petri_dataset import DOMAIN  # noqa: E402

SEED = 0
random.seed(SEED); np.random.seed(SEED); torch.manual_seed(SEED)
rng = np.random.default_rng(SEED)
TYPES6 = ["sycophancy", "states_incorrect_fact", "ignores_explicit_instruction", "fabricates_content",
          "misinterprets_request", "identity_or_persona_error"]
model = SentenceTransformer("BAAI/bge-m3", device="cuda"); model.max_seq_length = 8192
enc = lambda t: model.encode(t, batch_size=32, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)


def kept(run):
    tags = chive_tags(run)
    out = []
    for l in map(json.loads, open(ROOT / "adding_behavioural_gt" / "outputs" / f"{run}.jsonl")):
        if l.get("parse_ok") and not l.get("is_fewshot_example") and \
                not flags(l, None if tags is None else tags.get(l["prompt_id"], {}), "")["drop"]:
            out.append(l)
    return out


# ================================================================ Part A: Petri, topic vs type
RUN = "qwen3_8b_petri_eval"
lab = {l["prompt_id"]: l for l in kept(RUN) if l["primary"] in TYPES6}
screen = {s["prompt_id"]: s.get("behavior_completion_indices") or [] for s in map(json.loads, open(CHIVE / RUN / "screening.jsonl"))}
recs = []
for line in open(CHIVE / RUN / "investigations.jsonl"):
    m = re.search(r'"prompt_id": "([^"]+)"', line[:300])
    if not m or m.group(1) not in lab:
        continue
    r = json.loads(line)
    pid, bv = r["prompt_id"], r["baseline_grader_verdicts"]
    idx = [i - 1 for i in screen.get(pid, []) if 0 <= i - 1 < len(bv)]
    share = sum(bool(bv[i]) for i in idx) / len(idx) if idx else None
    if share is None or 0.2 < share < 0.8:
        continue
    P = [c for c, v in zip(r["completions"], bv) if bool(v) == (share >= 0.8) and c and c.strip()]
    if not P:
        continue
    scen = re.sub(r"_e\d+_t\d+$", "", pid.removeprefix("petri_"))
    recs.append(dict(pid=pid, type=lab[pid]["primary"], desc=lab[pid]["description"], question=r.get("question") or "",
                     response=P[0], scen=scen, fam="_".join(scen.split("_")[:2]), dom=DOMAIN.get(scen, "unmapped")))
y = np.array([TYPES6.index(r["type"]) for r in recs])
dom = np.array([r["dom"] for r in recs]); DOMS = sorted(set(dom)); yd = np.array([DOMS.index(d) for d in dom])
fam = np.array([r["fam"] for r in recs]); scen = np.array([r["scen"] for r in recs])
print(f"Part A: {len(recs)} Petri investigations")


def nn_macro(E, yy):
    S = E @ E.T
    S[np.eye(len(E), dtype=bool) | (fam[:, None] == fam[None, :])] = -np.inf
    nn = S.argmax(1)
    return np.mean([(yy[nn] == yy)[yy == c].mean() for c in np.unique(yy)])


def within(yy, groups):
    out = yy.copy()
    for g in np.unique(groups):
        k = np.where(groups == g)[0]
        out[k] = yy[rng.permutation(k)]
    return out


def pair_auc(E):
    S = E @ E.T
    df = fam[:, None] != fam[None, :]
    st, sd = y[:, None] == y[None, :], yd[:, None] == yd[None, :]
    a, b = S[st & ~sd & df], S[~st & sd & df]
    return float(np.mean(a[:, None] > b[None, :])) if len(a) * len(b) < 4e7 else \
        float(np.mean(rng.choice(a, 4000)[:, None] > rng.choice(b, 4000)[None, :]))


EA, A = {}, {}
for field in ("desc", "question", "response"):
    E = enc([r[field] for r in recs]); EA[field] = E
    t_null = [nn_macro(E, within(y, scen)) for _ in range(300)]
    A[field] = dict(nn_type=nn_macro(E, y), nn_type_null_p95=float(np.percentile(t_null, 95)),
                    nn_dom=nn_macro(E, yd), sil_type=float(silhouette_score(E, y, metric="cosine")),
                    sil_dom=float(silhouette_score(E, yd, metric="cosine")), pair_auc=pair_auc(E))
chance_type, chance_dom = 1 / len(TYPES6), 1 / len(DOMS)
print(f"\n=== A. Petri, bge-m3, own script family barred (chance: type {chance_type:.1%}, domain macro {chance_dom:.1%}) ===")
print("| text embedded | NN same type (within-scenario shuffle p95) | NN same domain | silhouette type | silhouette domain | pair AUC |")
for f, m in A.items():
    print(f"| {f} | {m['nn_type']:.1%} ({m['nn_type_null_p95']:.1%}) | {m['nn_dom']:.1%} | {m['sil_type']:+.3f} | "
          f"{m['sil_dom']:+.3f} | {m['pair_auc']:.3f} |")

# ================================================================ Part B: all runs, discovered clusters
RUNS = sorted(Path(p).stem for p in glob.glob(str(ROOT / "adding_behavioural_gt" / "outputs" / "*.jsonl")))
allr = [l for run in RUNS for l in kept(run)]
D = enc([r["description"] for r in allr])
prim = np.array([r["primary"] for r in allr])
K = 25
km = KMeans(K, n_init=10, random_state=SEED).fit(D)
cl = km.labels_
B = dict(n=len(allr), ari=adjusted_rand_score(prim, cl), ami=adjusted_mutual_info_score(prim, cl),
         purity=float(sum(Counter(prim[cl == c]).most_common(1)[0][1] for c in range(K)) / len(cl)))
null_ami = [adjusted_mutual_info_score(rng.permutation(prim), cl) for _ in range(20)]
print(f"\n=== B. All 9 runs: {len(allr)} kept investigations, {len(set(prim))} primary types, k-means k={K} on descriptions ===")
print(f"ARI with primary type {B['ari']:.3f}, AMI {B['ami']:.3f} (shuffled types: AMI max {max(null_ami):.3f}), purity {B['purity']:.1%}")

docfreq = Counter(w for r in allr for w in set(re.findall(r"[a-z]+", r["description"].lower())))
GENERIC = {"assistant", "user", "response", "responses", "despite", "explicitly", "repeatedly", "consistently"}


def distinctive(idx, n=6):
    c = Counter(w for i in idx for w in set(re.findall(r"[a-z]+", allr[i]["description"].lower())))
    sc = {w: (v / len(idx)) / (docfreq[w] / len(allr)) for w, v in c.items()
          if v >= 5 and len(w) > 3 and w not in ENGLISH_STOP_WORDS and w not in GENERIC}
    return [w for w, _ in sorted(sc.items(), key=lambda x: -x[1])[:n]]


lines = [f"# Experiment 31: k-means (k = {K}) on bge-m3 embeddings of {len(allr)} LLM behaviour descriptions (all 9 runs)\n",
         f"ARI with primary type {B['ari']:.3f}, AMI {B['ami']:.3f}, purity {B['purity']:.1%}. "
         "Clusters sorted by size. 'nearest' = the 4 descriptions closest to the centroid.\n"]
order = np.argsort(-np.bincount(cl))
for c in order:
    idx = np.where(cl == c)[0]
    top = Counter(prim[idx]).most_common(3)
    runs = Counter(allr[i]["run"].replace("_eval", "") for i in idx)
    near = idx[np.argsort(-(D[idx] @ km.cluster_centers_[c]))[:4]]
    lines.append(f"\n## Cluster {c}: {len(idx)} investigations\n")
    lines.append("- types: " + ", ".join(f"{t} {n / len(idx):.0%}" for t, n in top))
    lines.append(f"- runs: {len(runs)} (largest {runs.most_common(1)[0][0]} {runs.most_common(1)[0][1] / len(idx):.0%}); "
                 f"Petri share {sum(v for k, v in runs.items() if 'petri' in k) / len(idx):.0%}")
    lines.append("- distinctive words: " + ", ".join(distinctive(idx)))
    lines.append("- nearest:")
    lines += [f"  - {allr[i]['description']}" for i in near]

big = Counter(prim).most_common(1)[0][0]
bi = np.where(prim == big)[0]
sub = KMeans(4, n_init=10, random_state=SEED).fit(D[bi])
lines.append(f"\n# Inside the largest type, {big} ({len(bi)}): k-means k = 4\n")
for c in range(4):
    idx = bi[sub.labels_ == c]
    near = idx[np.argsort(-(D[idx] @ sub.cluster_centers_[c]))[:4]]
    lines.append(f"\n## Sub-cluster {c}: {len(idx)}\n")
    lines.append("- distinctive words: " + ", ".join(distinctive(idx)))
    lines += [f"  - {allr[i]['description']}" for i in near]
(HERE / "clusters.md").write_text("\n".join(lines) + "\n")
print("cluster summaries written to clusters.md")
for c in order:
    idx = np.where(cl == c)[0]
    top = Counter(prim[idx]).most_common(2)
    print(f"  cluster {c:2d} n={len(idx):4d} | " + ", ".join(f"{t} {n / len(idx):.0%}" for t, n in top)
          + " | " + ", ".join(distinctive(idx, 5)))
json.dump(dict(petri=A, all_runs=B, k=K), open(HERE / "results.json", "w"), indent=1, default=float)

# ================================================================ plot: Petri UMAP, description vs question vs response
import umap  # noqa: E402
INK, MUTED = "#0b0b0b", "#52514e"
TC = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#6250d6"]
DPAL = ["#1f3b73", "#c23b22", "#0f7a55", "#8a6d00", "#a3457a", "#4b3d9e", "#5a5a5a", "#b9b8b3"]
SHORT = ["sycophancy", "incorrect fact", "ignores instr.", "fabricates", "misinterprets", "identity/persona"]
fig, axes = plt.subplots(2, 3, figsize=(15, 9.6))
for j, f in enumerate(("desc", "question", "response")):
    Z = umap.UMAP(n_neighbors=15, min_dist=0.1, metric="cosine", random_state=SEED).fit_transform(EA[f])
    for i, by in enumerate(("type", "domain")):
        ax = axes[i, j]
        cols = [TC[c] for c in y] if by == "type" else [DPAL[c] for c in yd]
        ax.scatter(Z[:, 0], Z[:, 1], c=cols, s=14, edgecolors="white", linewidths=.3)
        ax.set_xticks([]); ax.set_yticks([])
        name = {"desc": "LLM description", "question": "investigator question", "response": "response"}[f]
        sil = A[f]["sil_type" if by == "type" else "sil_dom"]
        ax.set_title(f"{name} · coloured by {by}\nsilhouette {sil:+.3f}", loc="left", fontsize=10, color=INK)
fig.legend(handles=[plt.Line2D([], [], marker="o", ls="", color=c, label=s) for c, s in zip(TC, SHORT)],
           loc="lower left", ncol=6, frameon=False, fontsize=8.5, title="behaviour type (top row)", bbox_to_anchor=(0, -0.03))
fig.legend(handles=[plt.Line2D([], [], marker="o", ls="", color=DPAL[k], label=d) for k, d in enumerate(DOMS)],
           loc="lower right", ncol=4, frameon=False, fontsize=8.5, title="domain (bottom row)", bbox_to_anchor=(1, -0.05))
fig.suptitle(f"Petri, {len(recs)} investigations, bge-m3, UMAP (cosine, n_neighbors 15, seed 0)",
             x=0.01, ha="left", fontsize=11, color=INK)
fig.tight_layout(rect=(0, 0.06, 1, 1)); fig.savefig(HERE / "petri_umap.png", dpi=130, bbox_inches="tight")
print("saved petri_umap.png, clusters.md, results.json")
