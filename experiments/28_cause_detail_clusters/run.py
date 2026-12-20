"""Clustering CHIVE's cause write-ups after LEACE removes the scenario.

Two texts that state why the model did it: `concreteness_rationale` (2-3 sentences naming the mechanism,
written by the tagger) and `investigator_commentary` (the investigator's own summary of the mechanism).
CHIVE's cause tags were written from these texts, so agreement with the tags here is expected, not a result.

Ward agglomerative clustering on L2-normalised bge-m3 embeddings, in two spaces: raw (centred) and LEACE
scenario (Petri scenario erased, 131 classes; g = 0, which on these records equals Petri-scenario-mean
subtraction, see 22 / 24). No number of clusters is given. The tree is cut at the k (2..40) whose silhouette
is furthest above a one-blob null: Gaussian data with the same covariance, clustered the same way (20 draws).
If the best gap is no larger than the largest gap among the null draws, the space is "not more clustered
than a blob" and the cut is arbitrary. Stability = ARI between the cut and the same cut on 80% subsamples.
Each cluster is described in clusters_*.md (make-up, distinctive words, most central records).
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
from scipy.cluster.hierarchy import dendrogram, fcluster, linkage
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.manifold import TSNE
from sklearn.metrics import adjusted_mutual_info_score as ami
from sklearn.metrics import adjusted_rand_score, silhouette_score

SEED = 0
random.seed(SEED)
np.random.seed(SEED)
K_GRID = list(range(2, 41))      # cuts considered; the cut is chosen by the data inside this range
N_NULL, N_SUB = 20, 20

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
R = [json.loads(l) for l in open(ROOT / "petri_cause_context.jsonl")]
N = len(R)
rng = np.random.default_rng(SEED)

# ---------- what is embedded (the only block that differs between 26 / 27 / 28) ----------
TEXTS = {"concreteness_rationale": lambda r: r["concreteness_rationale"], "investigator_commentary": lambda r: r["investigator_commentary"]}
SLUG = {"concreteness_rationale": "rationale", "investigator_commentary": "commentary"}
EMBEDDED_IS_RESPONSE = False
CACHE = HERE / "cache" / "emb_bge_m3.npz"
# -----------------------------------------------------------------------------------------

if CACHE.exists():
    EMB = dict(np.load(CACHE))
else:
    import torch
    from sentence_transformers import SentenceTransformer
    device = "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"
    model = SentenceTransformer("BAAI/bge-m3", device=device)
    EMB = {t: model.encode([f(r) for r in R], batch_size=8, show_progress_bar=False, convert_to_numpy=True,
                           normalize_embeddings=True) for t, f in TEXTS.items()}
    CACHE.parent.mkdir(exist_ok=True)
    np.savez(CACHE, **EMB)
EMB = {t: EMB[t].astype(np.float64) for t in TEXTS}

dom = np.array([r["scenario"] for r in R])
raw = np.array([r["scenario_raw"] for r in R])
conv = np.array([r["conversation_id"] for r in R])
fam = np.array(["_".join(x.split("_")[:2]) for x in raw])
_cnt = Counter(raw)
scen_cls = np.array([s if _cnt[s] > 1 else "single_" + d for s, d in zip(raw, dom)])
resp = [r["response"] for r in R]
behav = [r["behavior_summary"] for r in R]


# ---------- descriptive variables (as 25) ----------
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


def rate(r):
    a, b = r["behavior_rate"].split("/")
    return float(a) / float(b)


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
    "turn (cut point)": np.array([str(min(r["turn"], 7)) for r in R]),
    "CHIVE cause (first tag)": np.array([r["cause"] for r in R]),
    "tag: hallucination": np.array([str("hallucination" in r["chive_categories"]) for r in R]),
    "tag: misinterpretation": np.array([str("misinterpretation" in r["chive_categories"]) for r in R]),
    "tag: entity/register": np.array([str("entity_or_register_association" in r["chive_categories"]) for r in R]),
    "tag: over_anchoring": np.array([str("over_anchoring" in r["chive_categories"]) for r in R]),
    "mechanism concreteness": np.array([str(r["mechanism_concreteness"]) for r in R]),
    "behaviour rate (quartile)": quart([rate(r) for r in R]),
}
DESCRIBE_VARS = ["response format", "response length (quartile)", "domain (7)", "model", "CHIVE cause (first tag)", "mechanism concreteness"]


# ---------- LEACE (as 22 / 24 / 25) ----------
def l2(a):
    n = np.linalg.norm(a, axis=1, keepdims=True)
    return a / np.where(n < 1e-9, 1, n)


def leace(X, labels, gamma=0.0):
    """g = 0: pseudo-inverse whitening. With fewer records than dimensions this equals class-mean subtraction."""
    n, d = X.shape
    Xc = X - X.mean(axis=0)
    u = np.unique(labels)
    Z = (labels[:, None] == u[None, :]).astype(float)
    Zc = Z - Z.mean(axis=0)
    _, S, Vt = np.linalg.svd(Xc, full_matrices=False)
    keep = S > S.max() * 1e-8
    S, Vt = S[keep], Vt[keep]
    lam = S ** 2 / n
    W = lambda M, p: Vt.T @ ((Vt @ M) * (lam ** p)[:, None])
    U, s, _ = np.linalg.svd(W(Xc.T @ Zc / n, -0.5), full_matrices=False)
    U = U[:, s > s.max() * 1e-8]
    return Xc - Xc @ (W(U, 0.5) @ W(U, -0.5).T).T


# ---------- agglomerative clustering, cut chosen against a one-blob null ----------
def sil_curve(E):
    Z = linkage(E, "ward")
    return Z, np.array([silhouette_score(E, fcluster(Z, k, "maxclust"), metric="cosine") for k in K_GRID])


def blob_null(U):
    """Rows drawn from a Gaussian with the same covariance as U: one elliptical blob, no clusters."""
    return l2(rng.standard_normal((len(U), len(U))) @ U / np.sqrt(len(U)))


def by_size(lab):
    order = np.argsort(-np.bincount(lab))
    remap = np.empty(len(order), int)
    remap[order] = np.arange(len(order))
    return remap[lab]


SP, CL, INFO, LINK = {}, {}, {}, {}
print(f"{N} records. Ward linkage on L2-normalised vectors; cuts k = {K_GRID[0]}..{K_GRID[-1]}.")
for t, X in EMB.items():
    for s, U in [("raw", X - X.mean(axis=0)), ("LEACE scenario", leace(X, scen_cls))]:
        ok = np.linalg.norm(U, axis=1) > 1e-9        # a record alone in its class is erased to zero; left out
        U = U[ok]
        E = l2(U)
        Z, obs = sil_curve(E)
        nul = np.array([sil_curve(blob_null(U))[1] for _ in range(N_NULL)])
        gap = obs - nul.mean(axis=0)
        z = gap / nul.std(axis=0)
        # family-wise test: is the best gap larger than the best gap a blob produces by chance?
        nul_best = np.array([(nul[i] - np.delete(nul, i, axis=0).mean(axis=0)).max() for i in range(N_NULL)])
        ki = int(gap.argmax())
        k = K_GRID[ki]
        lab = by_size(fcluster(Z, k, "maxclust") - 1)
        # stability: recluster 80% subsamples, compare with the full-data cut on the shared records
        stab = []
        for _ in range(N_SUB):
            i = rng.choice(len(E), int(0.8 * len(E)), replace=False)
            stab.append(adjusted_rand_score(lab[i], fcluster(linkage(E[i], "ward"), k, "maxclust")))
        full = np.full(N, -1)
        full[ok] = lab
        SP[t, s], CL[t, s], LINK[t, s] = (E, ok), full, Z
        INFO[t, s] = dict(k=k, sil=obs[ki], null=nul.mean(axis=0)[ki], z=z[ki], gap=gap[ki], real=gap[ki] > nul_best.max(),
                          nul_best=nul_best.max(), stab=np.mean(stab), obs=obs, nul=nul, n=int(ok.sum()))
        i_ = INFO[t, s]
        print(f"\n{t} / {s}: {i_['n']} records clustered. chosen k = {k}: silhouette {i_['sil']:.3f} vs blob {i_['null']:.3f} "
              f"(z = {i_['z']:.1f}); best gap {i_['gap']:.3f} vs largest blob gap {i_['nul_best']:.3f} -> "
              f"{'more clustered than a blob' if i_['real'] else 'NOT more clustered than a blob'}; subsample ARI {i_['stab']:.2f}")
        print("   k:    " + " ".join(f"{k_:6d}" for k_ in K_GRID[::3]))
        print("   obs:  " + " ".join(f"{v:6.3f}" for v in obs[::3]))
        print("   blob: " + " ".join(f"{v:6.3f}" for v in nul.mean(axis=0)[::3]))
        print("   z:    " + " ".join(f"{v:6.1f}" for v in z[::3]))
        print(f"   sizes: {np.bincount(lab).tolist()}")

keys = list(CL)
AMI = {key: {v: ami(c[c >= 0], lab[c >= 0]) for v, lab in VARS.items()} for key, c in CL.items()}
print("\nAMI between cluster and each variable (0 = random partition)")
print(f"{'':30s}" + "".join(f"{t[:12] + '/' + s[:5]:>20s}" for t, s in keys))
for v in VARS:
    print(f"{v:30s}" + "".join(f"{AMI[k_][v]:20.3f}" for k_ in keys))


# ---------- describe the clusters ----------
def distinctive(texts, c, j, top=12, min_df=8):
    cv = CountVectorizer(binary=True, min_df=min_df, stop_words="english", token_pattern=r"[A-Za-z_][A-Za-z_']+")
    M = cv.fit_transform(texts).toarray()[c >= 0]
    cc = c[c >= 0]
    vocab = np.array(cv.get_feature_names_out())
    a, b = M[cc == j].sum(0), M[cc != j].sum(0)
    na, nb = (cc == j).sum(), (cc != j).sum()
    prior = (a + b) / (na + nb)
    la = np.log((a + 5 * prior) / (na - a + 5 * (1 - prior)))
    lb = np.log((b + 5 * prior) / (nb - b + 5 * (1 - prior)))
    return vocab[np.argsort(-(la - lb) / np.sqrt(1 / (a + 5 * prior) + 1 / (b + 5 * prior)))[:top]].tolist()


one = lambda s, n: re.sub(r"\s+", " ", s)[:n] + ("…" if len(s) > n else "")


def describe(key, path):
    t, s = key
    c, (E, ok), i_ = CL[key], SP[key], INFO[key]
    full = np.zeros((N, E.shape[1]))
    full[ok] = E
    k = i_["k"]
    L = [f"# Clusters of `{t}` embeddings, {s} (Ward linkage, cut at k = {k})\n",
         f"Written by `run.py`. The cut is the one whose silhouette is furthest above a one-blob null "
         f"(silhouette {i_['sil']:.3f} vs {i_['null']:.3f}; **{'more' if i_['real'] else 'not more'} clustered than a blob**; "
         f"subsample stability ARI {i_['stab']:.2f}).",
         "Shares are the cluster's share of records; the bracket is the share over all 684.\n"]
    for j in range(k):
        m = c == j
        L.append(f"\n## Cluster {j} ({m.sum()} records, {len(set(conv[m]))} conversations, {len(set(raw[m]))} Petri scenarios)\n")
        for v in DESCRIBE_VARS:
            lab = VARS[v]
            L.append(f"- **{v}**: " + ", ".join(f"{a} {b / m.sum():.0%} [{(lab == a).mean():.0%}]" for a, b in Counter(lab[m]).most_common(3)))
        if m.sum() >= 4:
            if EMBEDDED_IS_RESPONSE:
                L.append(f"- **distinctive response words**: {', '.join(distinctive(resp, c, j))}")
            else:
                L.append(f"- **distinctive words in the embedded text**: {', '.join(distinctive([TEXTS[t](r) for r in R], c, j))}")
            L.append(f"- **distinctive words in the behaviour summary**: {', '.join(distinctive(behav, c, j))}")
        L.append("\nMost central records (one per conversation):\n")
        cen = full[m].mean(axis=0)
        seen, shown = set(), 0
        for i in np.argsort(-(full @ cen)):
            if not m[i] or conv[i] in seen:
                continue
            seen.add(conv[i])
            L.append(f"- `{R[i]['id']}` ({dom[i]}, {R[i]['cause']})")
            if not EMBEDDED_IS_RESPONSE and t != "behavior_summary":
                L.append(f"  - {t}: {one(TEXTS[t](R[i]), 500)}")
            L.append(f"  - behaviour: {one(behav[i], 420)}")
            L.append(f"  - response: {one(resp[i], 200)}")
            shown += 1
            if shown == 5:
                break
    Path(path).write_text("\n".join(L) + "\n")
    print(f"wrote {Path(path).name}")


for (t, s) in keys:
    describe((t, s), HERE / f"clusters_{SLUG[t]}{'_raw' if s == 'raw' else ''}.md")

# ---------- plots ----------
PAL = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
GREY = "#b9b9b9"
INK, INK2 = "#191919", "#666666"
plt.rcParams.update({"font.size": 9, "axes.edgecolor": "#c2c2c2", "axes.labelcolor": INK2, "xtick.color": INK2,
                     "ytick.color": INK2, "text.color": INK, "axes.titlesize": 10})
DOMS = [d for d, _ in Counter(dom).most_common()]
FMTS = ["plain prose", "markdown structure", "tool call", "thinking block"]
MODELS = sorted(set(VARS["model"]))


def scatter(ax, P, lab, classes, title, names=None, rest=None):
    if rest is not None and rest.any():
        ax.scatter(P[rest, 0], P[rest, 1], s=11, c=GREY, edgecolors="white", linewidths=0.4, label=f"smaller clusters (n={rest.sum()})")
    for i, cl in enumerate(classes):
        m = lab == cl
        ax.scatter(P[m, 0], P[m, 1], s=13, c=PAL[i], edgecolors="white", linewidths=0.4, label=(names or {}).get(cl, str(cl)))
    ax.set_xticks([]); ax.set_yticks([])
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.set_title(title, loc="left", color=INK)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.01), ncol=2, frameon=False, fontsize=7.5, handletextpad=0.2,
              columnspacing=0.8, markerscale=1.4, labelcolor=INK2)


for t in TEXTS:
    fig, axes = plt.subplots(2, 4, figsize=(17, 9.8))
    for r_, s in enumerate(["raw", "LEACE scenario"]):
        E, ok = SP[t, s]
        P = TSNE(2, metric="cosine", init="pca", perplexity=30, random_state=SEED).fit_transform(E)
        c, k = CL[t, s][ok], INFO[t, s]["k"]
        top = list(range(min(k, 8 if k <= 8 else 7)))     # at most 8 hues; smaller clusters share grey
        scatter(axes[r_, 0], P, c, top, f"{s}: clusters (k = {k}, chosen by the data)",
                {j: f"cluster {j} (n={(c == j).sum()})" for j in top}, rest=c >= len(top))
        scatter(axes[r_, 1], P, dom[ok], DOMS, f"{s}: domain")
        scatter(axes[r_, 2], P, fmt[ok], FMTS, f"{s}: response format")
        scatter(axes[r_, 3], P, VARS["model"][ok], MODELS, f"{s}: model")
    fig.suptitle(f"`{t}` embeddings of the Petri records, t-SNE (cosine). Each row is one space, each column one colouring of the same map.\n"
                 "Cluster ids are refitted per row, so colours in column 1 do not match between rows.", x=0.01, ha="left", fontsize=11)
    fig.tight_layout(rect=(0, 0, 1, 0.95), h_pad=2.5)
    fig.savefig(HERE / f"map_{SLUG[t]}.png", dpi=130, facecolor="white")
    plt.close(fig)

# silhouette against the blob null, per text and space
fig, axes = plt.subplots(len(TEXTS), 2, figsize=(11, 3.4 * len(TEXTS)), squeeze=False)
for r_, t in enumerate(TEXTS):
    for c_, s in enumerate(["raw", "LEACE scenario"]):
        ax, i_ = axes[r_, c_], INFO[t, s]
        ax.fill_between(K_GRID, i_["nul"].min(axis=0), i_["nul"].max(axis=0), color="#e7e7e7", label=f"one-blob null (range of {N_NULL})")
        ax.plot(K_GRID, i_["nul"].mean(axis=0), color="#9c9c9c", lw=1.5)
        ax.plot(K_GRID, i_["obs"], color=PAL[0], lw=2, label="data")
        ax.scatter([i_["k"]], [i_["sil"]], s=45, color=PAL[0], edgecolors="white", linewidths=1.5, zorder=3)
        ax.annotate(f"chosen k = {i_['k']}", (i_["k"], i_["sil"]), textcoords="offset points", xytext=(-6, 8) if i_["k"] > 30 else (6, 8), ha="right" if i_["k"] > 30 else "left", fontsize=8.5, color=INK)
        ax.set_title(f"{t}, {s}\n{'more clustered than a blob' if i_['real'] else 'not more clustered than a blob'}", loc="left")
        ax.set_xlabel("number of clusters at the cut"); ax.set_ylabel("silhouette (cosine)")
        ax.grid(axis="y", color="#e7e7e7", lw=0.6); ax.set_axisbelow(True)
        for sp in ["top", "right"]:
            ax.spines[sp].set_visible(False)
        if r_ == 0 and c_ == 0:
            ax.legend(frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, 1.0))
fig.tight_layout()
fig.savefig(HERE / "silhouette.png", dpi=130, facecolor="white")
plt.close(fig)

# dendrogram of the chosen clusters after LEACE
fig, axes = plt.subplots(1, len(TEXTS), figsize=(8.5 * len(TEXTS), 5.2), squeeze=False)
for ax, t in zip(axes[0], TEXTS):
    key = (t, "LEACE scenario")
    Z, k, c = LINK[key], INFO[key]["k"], CL[key][SP[key][1]]
    d = dendrogram(Z, truncate_mode="lastp", p=k, no_plot=True)
    flat = fcluster(Z, k, "maxclust")
    # leaves of the truncated tree are the k clusters; name each by its size-ordered id
    names = []
    for leaf in d["leaves"]:
        members = [leaf] if leaf < len(c) else None
        if members is None:
            stack, members = [leaf], []
            while stack:
                x = stack.pop()
                if x < len(c):
                    members.append(x)
                else:
                    stack += [int(Z[x - len(c), 0]), int(Z[x - len(c), 1])]
        j = c[members[0]]
        names.append(f"c{j} (n={len(members)})")
    dendrogram(Z, truncate_mode="lastp", p=k, ax=ax, labels=None, color_threshold=0, above_threshold_color="#666666")
    ax.set_xticklabels(names, rotation=90, fontsize=7.5)
    ax.set_ylabel("Ward merge height")
    ax.set_title(f"`{t}` after LEACE scenario: how the {k} clusters merge", loc="left")
    for sp in ["top", "right", "bottom"]:
        ax.spines[sp].set_visible(False)
fig.tight_layout()
fig.savefig(HERE / "dendrogram.png", dpi=130, facecolor="white")
plt.close(fig)

# alignment heatmap
fig, ax = plt.subplots(figsize=(2.2 + 1.7 * len(keys), 7))
M = np.array([[AMI[k_][v] for k_ in keys] for v in VARS])
ax.imshow(M, cmap=matplotlib.colors.LinearSegmentedColormap.from_list("b", ["#ffffff", "#cce3fd", "#519ced", "#0e3d7e"]), vmin=0, vmax=0.6, aspect="auto")
for i in range(M.shape[0]):
    for j in range(M.shape[1]):
        ax.text(j, i, f"{M[i, j]:.2f}", ha="center", va="center", fontsize=8.5, color="white" if M[i, j] > 0.38 else INK)
ax.set_xticks(range(len(keys)), [f"{t}\n{s}\nk = {INFO[t, s]['k']}" for t, s in keys], fontsize=8)
ax.set_yticks(range(len(VARS)), list(VARS))
ax.set_xticks(np.arange(-0.5, len(keys)), minor=True); ax.set_yticks(np.arange(-0.5, len(VARS)), minor=True)
ax.grid(which="minor", color="white", linewidth=2); ax.tick_params(which="both", length=0)
for sp in ax.spines.values():
    sp.set_visible(False)
ax.set_title("What the clusters line up with: adjusted mutual information\n0 = no better than a random partition", loc="left", fontsize=10)
fig.tight_layout()
fig.savefig(HERE / "alignment.png", dpi=130, facecolor="white")
plt.close(fig)
print("plots written")
