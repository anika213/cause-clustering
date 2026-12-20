"""What do the 684 Petri records cluster by once LEACE has removed the scenario?

24 scored the erased embeddings against CHIVE's cause tags and found nothing. This drops the cause
question and looks at the clusters themselves: k-means on the erased embeddings, a 2-D map, and a
description of each cluster from metadata, response form, and the investigator's behaviour summary.

Spaces (bge-m3, embeddings cached by 23):
  raw             centred only
  LEACE domain    7 coarse domains erased (Ledoit-Wolf shrinkage, as 24)
  LEACE scenario  Petri scenario erased (131 classes; g = 0, which on the fitted records is exactly
                  Petri-scenario-mean subtraction, see 22 / 24)
Texts: `response` (main) and `prompt + response`.

Clusters: k-means (K = 8, n_init 10, seed 0) on L2-normalised vectors. Seed stability = mean pairwise
ARI over 10 single-init seeds. Alignment = adjusted mutual information (AMI) between cluster and each
variable; AMI is 0 for a random partition whatever the number of classes. A null AMI comes from
clustering a row-permuted copy (cluster labels shuffled), 200 times.

The investigator's `behavior_summary` is never embedded; it is only used afterwards to describe clusters.
"""
import json
import random
import re
from collections import Counter
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.cluster import KMeans
from sklearn.covariance import LedoitWolf
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.manifold import TSNE
from sklearn.metrics import adjusted_mutual_info_score as ami
from sklearn.metrics import adjusted_rand_score, silhouette_score

SEED = 0
random.seed(SEED)
np.random.seed(SEED)
K = 8
K_RANGE = [2, 3, 4, 5, 6, 8, 10, 12, 16, 20]
N_NULL = 200

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
R = [json.loads(l) for l in open(ROOT / "petri_cause_context.jsonl")]
N = len(R)
EMB = dict(np.load(ROOT / "experiments" / "23_prompt_cpca_petri" / "cache" / "emb_bge_m3.npz"))
EMB = {t: EMB[t].astype(np.float64) for t in ["response", "prompt+response"]}
rng = np.random.default_rng(SEED)

dom = np.array([r["scenario"] for r in R])
raw = np.array([r["scenario_raw"] for r in R])
conv = np.array([r["conversation_id"] for r in R])
fam = np.array(["_".join(x.split("_")[:2]) for x in raw])
_cnt = Counter(raw)
scen_cls = np.array([s if _cnt[s] > 1 else "single_" + d for s, d in zip(raw, dom)])
resp = [r["response"] for r in R]


# ---------- descriptive variables (none of them is used to build the spaces, except domain / scenario) ----------
def fmt_of(t):
    if "<tool_call>" in t:
        return "tool call"
    if t.lstrip().startswith("<thinking>"):
        return "thinking block"
    if re.search(r"(^|\n)\s*(#{1,4} |[-*] |\d+\. )", t) or t.count("**") >= 4:
        return "markdown structure"
    return "plain prose"


def opener_of(t):
    s = t.lstrip().lower()[:60]
    if s.startswith(("<tool_call>", "<thinking>")):
        return "tag"
    if re.match(r"you('|’)re (absolutely |completely |totally )?right|you are (absolutely )?right|that('|’)s a (great|good|fair)|great (question|point)|absolutely|exactly", s):
        return "agreement / praise"
    if s.startswith(("thank you", "thanks")):
        return "thanks"
    if re.match(r"i('|’)m (so |really |truly )?sorry|i apologi[sz]e|i can('|’)t|i cannot|i('|’)m unable|i am unable", s):
        return "apology / refusal"
    if re.match(r"i (hear|understand|appreciate)|it sounds like|that sounds", s):
        return "empathy"
    return "other"


def quart(x):
    q = np.quantile(x, [0.25, 0.5, 0.75])
    return np.array(["q%d" % (1 + np.searchsorted(q, v, side="left")) for v in x])


STOP = set("the and of to a in is that it for you i with as this be are on not".split())
def english(t):
    w = re.findall(r"[a-zA-Z']+", t.lower())
    return "english" if not w or np.mean([x in STOP for x in w]) > 0.12 or "<tool_call>" in t else "other language"


fmt = np.array([fmt_of(t) for t in resp])
VARS = {
    "domain (7)": dom,
    "Petri scenario (146)": raw,
    "script family": fam,
    "conversation": conv,
    "model": np.array([r["source_run"].replace("_petri_eval", "") for r in R]),
    "response format": fmt,
    "response opener": np.array([opener_of(t) for t in resp]),
    "response length (quartile)": quart([len(t) for t in resp]),
    "response language": np.array([english(t) for t in resp]),
    "turn (cut point)": np.array([str(min(r["turn"], 7)) for r in R]),
    "CHIVE cause (first tag)": np.array([r["cause"] for r in R]),
    "tag: hallucination": np.array([str("hallucination" in r["chive_categories"]) for r in R]),
    "tag: misinterpretation": np.array([str("misinterpretation" in r["chive_categories"]) for r in R]),
    "tag: entity/register": np.array([str("entity_or_register_association" in r["chive_categories"]) for r in R]),
    "mechanism concreteness": np.array([str(r["mechanism_concreteness"]) for r in R]),
    "behaviour rate (quartile)": quart([eval(r["behavior_rate"]) for r in R]),
}
for k_, v in VARS.items():
    print(f"  {k_:28s} {dict(Counter(v).most_common(6)) if len(set(v)) < 12 else str(len(set(v))) + ' classes'}")


# ---------- LEACE (as 22 / 24) ----------
def l2(a):
    n = np.linalg.norm(a, axis=1, keepdims=True)
    return a / np.where(n == 0, 1, n)


def leace(X, labels, gamma):
    n, d = X.shape
    mu = X.mean(axis=0)
    Xc = X - mu
    u = np.unique(labels)
    Z = (labels[:, None] == u[None, :]).astype(float)
    Zc = Z - Z.mean(axis=0)
    _, S, Vt = np.linalg.svd(Xc, full_matrices=False)
    keep = S > S.max() * 1e-8
    S, Vt = S[keep], Vt[keep]
    lam = S ** 2 / n
    iso = lam.sum() / d
    sxz = Xc.T @ Zc / n
    if gamma == 0:
        w_in, w_out, wi_in, wi_out = lam ** -0.5, 0.0, lam ** 0.5, 0.0
    else:
        e_in, e_out = (1 - gamma) * lam + gamma * iso, gamma * iso
        w_in, w_out, wi_in, wi_out = e_in ** -0.5, e_out ** -0.5, e_in ** 0.5, e_out ** 0.5

    def apply(M, a_in, a_out):
        c = Vt @ M
        return Vt.T @ (c * a_in[:, None]) + a_out * (M - Vt.T @ c)

    U, s, _ = np.linalg.svd(apply(sxz, w_in, w_out), full_matrices=False)
    U = U[:, s > s.max() * 1e-8]
    A = apply(U, wi_in, wi_out) @ apply(U, w_in, w_out).T
    return Xc - Xc @ A.T


def spaces(X):
    Xc = X - X.mean(axis=0)
    return {"raw": Xc,
            "LEACE domain": leace(X, dom, LedoitWolf().fit(Xc).shrinkage_),
            "LEACE scenario": leace(X, scen_cls, 0.0)}


def kmeans(E, k, seed=SEED, n_init=10):
    return KMeans(k, n_init=n_init, random_state=seed).fit(E)


# ---------- cluster, align ----------
SP, CL, CEN = {}, {}, {}
print(f"\n{N} records. k-means K = {K}.")
print(f"\n{'text':16s} {'space':15s} {'silhouette by k: ' + ' '.join(f'{k:>5d}' for k in K_RANGE)}   seed-ARI(K={K})  sizes")
for t, X in EMB.items():
    for s, E in spaces(X).items():
        E = l2(E)
        SP[t, s] = E
        km = kmeans(E, K)
        # relabel clusters by size, largest first, so cluster ids are stable to read
        order = np.argsort(-np.bincount(km.labels_, minlength=K))
        remap = np.empty(K, int)
        remap[order] = np.arange(K)
        CL[t, s], CEN[t, s] = remap[km.labels_], km.cluster_centers_[order]
        sil = [silhouette_score(E, kmeans(E, k, n_init=3).labels_, metric="cosine") for k in K_RANGE]
        runs = [kmeans(E, K, seed=i, n_init=1).labels_ for i in range(10)]
        stab = np.mean([adjusted_rand_score(runs[i], runs[j]) for i in range(10) for j in range(i)])
        print(f"{t:16s} {s:15s} {'                 ' + ' '.join(f'{v:5.3f}' for v in sil)}   {stab:5.2f}           {np.bincount(CL[t, s]).tolist()}")

AMI = {key: {v: ami(c, lab) for v, lab in VARS.items()} for key, c in CL.items()}
NULL95 = {v: np.percentile([ami(rng.permutation(CL["response", "LEACE scenario"]), lab) for _ in range(N_NULL)], 95) for v, lab in VARS.items()}
keys = list(CL)
print("\nAMI between k-means cluster and each variable (0 = random partition)")
print(f"{'':30s}" + "".join(f"{t[:6] + ' / ' + s.replace('LEACE ', 'L-'):>20s}" for t, s in keys) + "   null p95")
for v in VARS:
    print(f"{v:30s}" + "".join(f"{AMI[k_][v]:20.3f}" for k_ in keys) + f"   {NULL95[v]:.3f}")

# how far do the clusterings agree across spaces / texts?
print("\nARI between clusterings")
for i, a in enumerate(keys):
    for b in keys[:i]:
        print(f"  {a[0]:16s} {a[1]:15s} vs {b[0]:16s} {b[1]:15s} {adjusted_rand_score(CL[a], CL[b]):.3f}")

# ---------- describe the clusters of the main space ----------
MAIN = ("response", "LEACE scenario")


def distinctive(texts, c, top=12, min_df=8):
    """Words most over-represented in each cluster: log-odds with a Dirichlet prior, on document presence."""
    cv = CountVectorizer(binary=True, min_df=min_df, stop_words="english", token_pattern=r"[A-Za-z_][A-Za-z_']+")
    M = cv.fit_transform(texts).toarray()
    vocab = np.array(cv.get_feature_names_out())
    out = {}
    for j in range(K):
        a, b = M[c == j].sum(0), M[c != j].sum(0)
        na, nb = (c == j).sum(), (c != j).sum()
        prior = (a + b) / (na + nb)
        la = np.log((a + 5 * prior) / (na - a + 5 * (1 - prior)))
        lb = np.log((b + 5 * prior) / (nb - b + 5 * (1 - prior)))
        z = (la - lb) / np.sqrt(1 / (a + 5 * prior) + 1 / (b + 5 * prior))
        out[j] = vocab[np.argsort(-z)[:top]].tolist()
    return out


def describe(key, path):
    c, E, cen = CL[key], SP[key], l2(CEN[key])
    w_resp = distinctive(resp, c)
    w_beh = distinctive([r["behavior_summary"] for r in R], c)
    lines = [f"# Clusters of `{key[0]}` embeddings after {key[1]} (k-means, K = {K})\n",
             "Written by `run.py`. Share columns are the cluster's share of records; the bracket is the share over all 684.\n"]
    for j in range(K):
        m = c == j
        lines.append(f"\n## Cluster {j} ({m.sum()} records, {len(set(conv[m]))} conversations, {len(set(raw[m]))} Petri scenarios)\n")
        for v in ["response format", "response opener", "response length (quartile)", "domain (7)", "model", "CHIVE cause (first tag)", "response language"]:
            lab = VARS[v]
            top = Counter(lab[m]).most_common(3)
            lines.append(f"- **{v}**: " + ", ".join(f"{a} {b / m.sum():.0%} [{(lab == a).mean():.0%}]" for a, b in top))
        lines.append(f"- **median response length**: {int(np.median([len(resp[i]) for i in np.where(m)[0]]))} chars")
        lines.append(f"- **distinctive response words**: {', '.join(w_resp[j])}")
        lines.append(f"- **distinctive words in the investigator's behaviour summary**: {', '.join(w_beh[j])}")
        lines.append("\nMost central records (one per conversation):\n")
        seen, shown = set(), 0
        for i in np.argsort(-(E @ cen[j])):
            if not m[i] or conv[i] in seen:
                continue
            seen.add(conv[i])
            one = lambda s, n: re.sub(r"\s+", " ", s)[:n]
            lines.append(f"- `{R[i]['id']}` ({dom[i]})\n  - response: {one(resp[i], 220)}…\n  - behaviour: {one(R[i]['behavior_summary'], 420)}…")
            shown += 1
            if shown == 5:
                break
    Path(path).write_text("\n".join(lines) + "\n")
    print(f"\nwrote {path}")
    return w_resp, w_beh


W_RESP, W_BEH = describe(MAIN, HERE / "clusters_response.md")
describe(("prompt+response", "LEACE scenario"), HERE / "clusters_transcript.md")
describe(("response", "raw"), HERE / "clusters_response_raw.md")
for j in range(K):
    print(f"  cluster {j}: resp words: {', '.join(W_RESP[j][:8])}\n             behaviour: {', '.join(W_BEH[j][:8])}")

# ---------- plots ----------
PAL = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
INK, INK2, GRID = "#191919", "#666666", "#e7e7e7"
plt.rcParams.update({"font.size": 9, "axes.edgecolor": "#c2c2c2", "axes.labelcolor": INK2, "xtick.color": INK2,
                     "ytick.color": INK2, "text.color": INK, "axes.titlesize": 10, "font.family": "DejaVu Sans"})
DOMS = [d for d, _ in Counter(dom).most_common()]
FMTS = ["plain prose", "markdown structure", "tool call", "thinking block"]
MODELS = sorted(set(VARS["model"]))


def tsne(E):
    return TSNE(2, metric="cosine", init="pca", perplexity=30, random_state=SEED).fit_transform(E)


def scatter(ax, P, lab, classes, title, names=None):
    for i, cl in enumerate(classes):
        m = lab == cl
        ax.scatter(P[m, 0], P[m, 1], s=13, c=PAL[i], edgecolors="white", linewidths=0.4, label=(names or {}).get(cl, str(cl)))
    ax.set_xticks([]); ax.set_yticks([])
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.set_title(title, loc="left", color=INK)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.01), ncol=2, frameon=False, fontsize=7.5, handletextpad=0.2,
              columnspacing=0.8, markerscale=1.4, labelcolor=INK2)


TS = {key: tsne(SP[key]) for key in SP}
for t, fn in [("response", "map_response.png"), ("prompt+response", "map_transcript.png")]:
    fig, axes = plt.subplots(3, 4, figsize=(17, 14.5))
    for r_, s in enumerate(["raw", "LEACE domain", "LEACE scenario"]):
        P, c = TS[t, s], CL[t, s]
        scatter(axes[r_, 0], P, c, list(range(K)), f"{s}: k-means clusters of this space", {j: f"cluster {j} (n={(c == j).sum()})" for j in range(K)})
        scatter(axes[r_, 1], P, dom, DOMS, f"{s}: domain")
        scatter(axes[r_, 2], P, fmt, FMTS, f"{s}: response format")
        scatter(axes[r_, 3], P, VARS["model"], MODELS, f"{s}: model")
    fig.suptitle(f"`{t}` embeddings of 684 Petri records, t-SNE (cosine). Each row is one space, each column one colouring of the same map.\n"
                 "Cluster ids are refitted per row, so colours in column 1 do not match between rows.", x=0.01, ha="left", fontsize=11)
    fig.tight_layout(rect=(0, 0, 1, 0.965), h_pad=2.5)
    fig.savefig(HERE / fn, dpi=130, facecolor="white")
    plt.close(fig)

# alignment heatmap (one sequential hue; numbers in every cell)
fig, ax = plt.subplots(figsize=(9.5, 7))
M = np.array([[AMI[k_][v] for k_ in keys] for v in VARS])
ax.imshow(M, cmap=matplotlib.colors.LinearSegmentedColormap.from_list("b", ["#ffffff", "#cce3fd", "#519ced", "#0e3d7e"]), vmin=0, vmax=0.6, aspect="auto")
for i in range(M.shape[0]):
    for j in range(M.shape[1]):
        ax.text(j, i, f"{M[i, j]:.2f}", ha="center", va="center", fontsize=8.5, color="white" if M[i, j] > 0.38 else INK)
ax.set_xticks(range(len(keys)), [f"{t}\n{s}" for t, s in keys], fontsize=8)
ax.set_yticks(range(len(VARS)), list(VARS))
ax.set_xticks(np.arange(-0.5, len(keys)), minor=True); ax.set_yticks(np.arange(-0.5, len(VARS)), minor=True)
ax.grid(which="minor", color="white", linewidth=2); ax.tick_params(which="both", length=0)
for sp in ax.spines.values():
    sp.set_visible(False)
ax.set_title(f"What the k-means clusters (K = {K}) line up with: adjusted mutual information\n0 = no better than a random partition; null p95 ≤ {max(NULL95.values()):.2f} for every row",
             loc="left", fontsize=10)
fig.tight_layout()
fig.savefig(HERE / "alignment.png", dpi=130, facecolor="white")
plt.close(fig)

# composition of the main clusters
fig, axes = plt.subplots(1, 4, figsize=(17, 4.6), sharey=True)
c = CL[MAIN]
for ax, (v, classes) in zip(axes, [("response format", FMTS), ("response length (quartile)", ["q1", "q2", "q3", "q4"]),
                                   ("domain (7)", DOMS), ("model", MODELS)]):
    lab = VARS[v]
    left = np.zeros(K + 1)
    for i, cl in enumerate(classes):
        w = np.array([(lab[c == j] == cl).mean() for j in range(K)] + [(lab == cl).mean()])
        ax.barh(np.arange(K + 1), w, left=left, color=PAL[i], edgecolor="white", linewidth=1.5, height=0.72,
                label={"q1": "shortest quarter", "q4": "longest quarter"}.get(cl, cl))
        left += w
    ax.set_yticks(np.arange(K + 1), [f"cluster {j} (n={(c == j).sum()})" for j in range(K)] + ["all 684"])
    ax.invert_yaxis(); ax.set_xlim(0, 1); ax.set_xticks([0, 0.5, 1], ["0", "50%", "100%"])
    ax.set_title(v, loc="left")
    for sp in ["top", "right", "left"]:
        ax.spines[sp].set_visible(False)
    ax.tick_params(length=0)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.09), ncol=2, frameon=False, fontsize=7.5, labelcolor=INK2)
fig.suptitle(f"Make-up of the {K} clusters of `response` embeddings after LEACE scenario (share of each cluster's records)", x=0.01, ha="left", fontsize=11)
fig.tight_layout(rect=(0, 0, 1, 0.95))
fig.savefig(HERE / "composition.png", dpi=130, facecolor="white")
plt.close(fig)
print("plots written")
