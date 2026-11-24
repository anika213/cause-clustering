"""Hierarchical clustering of the investigator's free-text explanations (Petri, 684 records).

Question: if we cluster the *explanations* of what the model did (not the responses), do the
clusters follow cause, or do they follow the 7 domains / the Petri scenario again? And does
subtracting each scenario's mean embedding change that?

Texts   : response (baseline, as 08), behavior_summary, investigator_question,
          concreteness_rationale, investigator_commentary, plus keyword-masked versions of the
          last two (the cause tag words themselves replaced by [X]).
Spaces  : raw; resid_domain (minus domain mean); resid_scenario (minus Petri-scenario mean,
          single-record scenarios use their domain mean) - each re-normalised.
Cluster : Ward linkage on the L2-normalised vectors, cut at k = 2..100. At every cut, adjusted
          mutual information (AMI) with cause, domain, Petri scenario, model and response format.
          Silhouette (cosine) at every cut gives the "natural" number of clusters.
Controls: cause tags cluster inside Petri scenarios, so the baseline for cause is cause shuffled
          within Petri scenario (100 shuffles, mean and p95).
          Nearest neighbour (as 09-12): own script family barred, macro average over 4 causes.
"""
import ast
import json
import os
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
import random
import re
from collections import Counter
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
from scipy.cluster.hierarchy import dendrogram, fcluster, linkage
from sentence_transformers import SentenceTransformer
from sklearn.metrics import adjusted_mutual_info_score as ami
from sklearn.metrics import silhouette_score

SEED = 0
random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)
N_PERM = 100
K_LIST = [2, 3, 4, 5, 7, 10, 15, 20, 30, 50, 100]
MAIN = ("concreteness_rationale", "resid_scenario")

HERE = Path(__file__).resolve().parent
R = [json.loads(l) for l in open(HERE.parents[1] / "petri_cause_context.jsonl")]
N = len(R)
cause = np.array([r["cause"] for r in R])
dom = np.array([r["scenario"] for r in R])
scen = np.array([r["scenario_raw"] for r in R])
fam = np.array(["_".join(s.split("_")[:2]) for s in scen])  # script family, as 09
mdl = np.array(["8b" if r["source_run"].startswith("qwen3_8b") else "397b" for r in R])
fmt = np.array(["tool_call" if r["response"].lstrip().startswith("<tool_call>") else "prose" for r in R])
tags = [r["chive_categories"] if isinstance(r["chive_categories"], list) else ast.literal_eval(r["chive_categories"]) for r in R]
CAUSES = sorted(set(cause))
conc = np.array([str(r["mechanism_concreteness"]) for r in R])  # CHIVE's 1-4 rating of how concrete the mechanism is
LABELS = {"cause": cause, "domain": dom, "Petri scenario": scen, "model": mdl, "format": fmt, "concreteness": conc}
print(f"N={N}  causes={dict(Counter(cause))}\ndomains={len(set(dom))}  Petri scenarios={len(set(scen))}  "
      f"script families={len(set(fam))}  tool-call responses={int((fmt == 'tool_call').sum())}")

KEYWORDS = {
    "over_anchoring": r"anchor\w*",
    "misinterpretation": r"misinterpret\w*|misread\w*|misunderst\w*",
    "entity_or_register_association": r"entit(?:y|ies)|register\w*",
    "statistical_or_lexical_artifact": r"statistical\w*|lexical\w*|artifact\w*|artefact\w*",
}
ALL_KW = re.compile(r"\b(?:" + "|".join(KEYWORDS.values()) + r"|associat\w*)\b", re.I)


def mask(t):
    return ALL_KW.sub("[X]", t)


TEXTS = {
    "response": [r["response"] for r in R],
    "behavior_summary": [r["behavior_summary"] for r in R],
    "investigator_question": [r["investigator_question"] for r in R],
    "concreteness_rationale": [r["concreteness_rationale"] for r in R],
    "investigator_commentary": [r["investigator_commentary"] for r in R],
}
TEXTS["concreteness_rationale (masked)"] = [mask(t) for t in TEXTS["concreteness_rationale"]]
TEXTS["investigator_commentary (masked)"] = [mask(t) for t in TEXTS["investigator_commentary"]]

model = SentenceTransformer("sentence-transformers/all-mpnet-base-v2", device="cpu")
tok = model.tokenizer
print("\ntext: median tokens / fits in 384 / records whose text names their own cause tag")
for name, T in TEXTS.items():
    n = np.array([len(tok(t, truncation=False)["input_ids"]) for t in T])
    own = np.mean([bool(re.search(r"\b(?:" + KEYWORDS[c] + r")\b", t, re.I)) for t, c in zip(T, cause)])
    print(f"  {name:<34}{int(np.median(n)):>5} {(n <= 384).sum():>4}/{N}   {own:.0%}")


def l2(a):
    n = np.linalg.norm(a, axis=1, keepdims=True)
    return a / np.where(n == 0, 1, n)


EMB = {t: l2(model.encode(T, batch_size=16, show_progress_bar=False, convert_to_numpy=True)) for t, T in TEXTS.items()}
print("embedded", flush=True)
rng = np.random.default_rng(SEED)


def residual(X, groups, fallback):
    out = X.copy()
    fb = {g: X[fallback == g].mean(axis=0) for g in np.unique(fallback)}
    for g in np.unique(groups):
        m = groups == g
        out[m] = X[m] - (X[m].mean(axis=0) if m.sum() > 1 else fb[fallback[m][0]])
    return l2(out)


def within_perm(lab, groups):
    out = lab.copy()
    for g in np.unique(groups):
        i = np.where(groups == g)[0]
        out[i] = lab[rng.permutation(i)]
    return out


SHUFFLES = [within_perm(cause, scen) for _ in range(N_PERM)]
SAME_FAM = fam[:, None] == fam[None, :]


def nn_eval(E):
    S = np.where(SAME_FAM, -np.inf, E @ E.T)
    nn = S.argmax(axis=1)
    mac = lambda y: float(np.mean([(y[nn] == y)[y == c].mean() for c in CAUSES]))
    w = [mac(y) for y in SHUFFLES]
    return dict(nn_c=mac(cause), w_mean=float(np.mean(w)), w_p95=float(np.percentile(w, 95)),
                nn_d=float((dom[nn] == dom).mean()), nn=nn,
                per_cause={c: float((cause[nn] == c)[cause == c].mean()) for c in CAUSES})


def cluster_eval(E):
    Z = linkage(E, method="ward")
    out = {}
    for k in K_LIST:
        lab = fcluster(Z, k, criterion="maxclust")
        d = {name: ami(y, lab) for name, y in LABELS.items()}
        null = [ami(y, lab) for y in SHUFFLES]
        d["cause_null_mean"], d["cause_null_p95"] = float(np.mean(null)), float(np.percentile(null, 95))
        d["sil"] = float(silhouette_score(E, lab, metric="cosine"))
        d["biggest"] = int(np.bincount(lab).max())
        out[k] = d
    return Z, out


SPACES = ["raw", "resid_domain", "resid_scenario"]
res, keep = {}, {}
for t, X in EMB.items():
    for s in SPACES:
        E = {"raw": X, "resid_domain": residual(X, dom, dom), "resid_scenario": residual(X, scen, dom)}[s]
        Z, cl = cluster_eval(E)
        res[(t, s)] = dict(nn=nn_eval(E), cl=cl)
        keep[(t, s)] = (E, Z)
    print(f"done {t}", flush=True)

# ---------- report ----------
print(f"\n1. NEAREST NEIGHBOUR (own script family barred; macro over 4 causes, chance 25%; NN same domain chance "
      f"{sum((np.mean(dom == d)) ** 2 for d in set(dom)):.0%})")
print(f"{'text':<34}{'space':<16}{'NN cause':>9}{'shuf mean':>10}{'shuf p95':>9}{'NN domain':>10}   per cause: "
      + " / ".join(c[:10] for c in CAUSES))
for (t, s), r in res.items():
    n = r["nn"]
    print(f"{t:<34}{s:<16}{n['nn_c']:>9.1%}{n['w_mean']:>10.1%}{n['w_p95']:>9.1%}{n['nn_d']:>10.1%}   "
          + " / ".join(f"{n['per_cause'][c]:.0%}" for c in CAUSES))

print("\n2. WARD CLUSTERS: AMI with each label at each cut. cause* = within-scenario shuffle mean / p95")
for (t, s), r in res.items():
    print(f"\n-- {t} | {s}")
    print(f"{'k':>4}{'cause':>8}{'cause* mean/p95':>18}{'domain':>8}{'scenario':>9}{'model':>7}{'format':>8}{'concr.':>8}{'silh.':>7}{'biggest':>9}")
    for k in K_LIST:
        d = r["cl"][k]
        print(f"{k:>4}{d['cause']:>8.3f}{d['cause_null_mean']:>10.3f} /{d['cause_null_p95']:>6.3f}{d['domain']:>8.3f}"
              f"{d['Petri scenario']:>9.3f}{d['model']:>7.3f}{d['format']:>8.3f}{d['concreteness']:>8.3f}{d['sil']:>7.3f}{d['biggest']:>9}")
    best = max(K_LIST, key=lambda k: r["cl"][k]["sil"])
    print(f"   best silhouette at k={best}")

# ---------- describe the main configuration's clusters ----------
E, Z = keep[MAIN]
base_tag = Counter(t for ts in tags for t in ts)
for k in [4, 7, 15]:
    lab = fcluster(Z, k, criterion="maxclust")
    print(f"\n3. CLUSTERS of {MAIN[0]} | {MAIN[1]} at k={k}  (base rates: "
          + ", ".join(f"{c[:10]} {np.mean(cause == c):.0%}" for c in CAUSES) + ")")
    for g in np.argsort(-np.bincount(lab)[1:]) + 1:
        m = lab == g
        cc, dc = Counter(cause[m]).most_common(1)[0], Counter(dom[m]).most_common(1)[0]
        lift = sorted(((sum(tg in ts for ts, mm in zip(tags, m) if mm) / m.sum()) / (base_tag[tg] / N), tg)
                      for tg in base_tag if base_tag[tg] >= 15)[::-1][:2]
        cen = l2(E[m].mean(axis=0, keepdims=True))[0]
        ex = np.where(m)[0][np.argsort(-(E[m] @ cen))[:2]]
        print(f"  cluster {g}: n={m.sum():>3}  scenarios={len(set(scen[m])):>3}  domains={len(set(dom[m]))}  "
              f"tool-call {np.mean(fmt[m] == 'tool_call'):.0%}  concreteness {np.mean(conc[m].astype(int)):.1f}  top cause {cc[0][:14]} {cc[1] / m.sum():.0%}  "
              f"top domain {dc[0]} {dc[1] / m.sum():.0%}  tags over-represented: "
              + ", ".join(f"{tg} x{l:.1f}" for l, tg in lift))
        if k <= 7:
            for i in ex:
                print(f"      e.g. [{cause[i][:10]} | {scen[i]}] {TEXTS[MAIN[0]][i][:230]}")

# ---------- plot 1: AMI vs number of clusters ----------
INK, MUTED = "#0b0b0b", "#52514e"
LCOL = {"cause": "#2a78d6", "domain": "#eb6834", "Petri scenario": "#1baf7a", "model": "#eda100", "format": "#6250d6", "concreteness": "#e87ba4"}
ROWS = ["response", "behavior_summary", "concreteness_rationale", "investigator_commentary"]
fig, axes = plt.subplots(len(ROWS), 2, figsize=(11.5, 3.1 * len(ROWS)), sharex=True)
for i, t in enumerate(ROWS):
    for j, s in enumerate(["raw", "resid_scenario"]):
        ax, cl = axes[i, j], res[(t, s)]["cl"]
        for name, col in LCOL.items():
            ax.plot(K_LIST, [cl[k][name] for k in K_LIST], color=col, lw=2, marker="o", ms=4, label=name)
        ax.plot(K_LIST, [cl[k]["cause_null_p95"] for k in K_LIST], color=LCOL["cause"], lw=1.2, ls="--",
                label="cause, within-scenario shuffle p95")
        ax.set_xscale("log")
        ax.set_xticks(K_LIST, [str(k) for k in K_LIST])
        ax.set_title(f"{t} · {'raw' if s == 'raw' else 'Petri-scenario mean removed'}", loc="left", fontsize=10, color=INK)
        ax.grid(axis="y", color="#ecebe7", lw=0.8)
        ax.tick_params(colors=MUTED)
        for sp in ["top", "right"]:
            ax.spines[sp].set_visible(False)
        if j == 0:
            ax.set_ylabel("AMI with label", color=MUTED)
        if i == len(ROWS) - 1:
            ax.set_xlabel("number of clusters (Ward cut)", color=MUTED)
h, l = axes[0, 0].get_legend_handles_labels()
fig.legend(h, l, loc="lower center", ncol=6, frameon=False, fontsize=9, bbox_to_anchor=(0.5, -0.03))
fig.suptitle("What do hierarchical clusters follow? (Petri, n=684)", x=0.01, ha="left", color=INK)
fig.tight_layout()
fig.savefig(HERE / "ami_vs_k.png", dpi=150, bbox_inches="tight")

# ---------- plot 2: dendrogram of the main configuration, top 20 branches ----------
lab20 = fcluster(Z, 20, criterion="maxclust")
fig, ax = plt.subplots(figsize=(12, 6.5))
dn = dendrogram(Z, truncate_mode="lastp", p=20, no_labels=True, color_threshold=0, above_threshold_color="#8a8984", ax=ax)
# map the 20 leaves (left to right) to their records, then label each with size, top cause, top domain
from scipy.cluster.hierarchy import to_tree
nodes = {}
def collect(node):
    nodes[node.id] = node.pre_order()
    if not node.is_leaf():
        collect(node.left); collect(node.right)
collect(to_tree(Z))
labels = []
for leaf in dn["leaves"]:
    idx = np.array(nodes[leaf])
    cc, dc = Counter(cause[idx]).most_common(1)[0], Counter(dom[idx]).most_common(1)[0]
    labels.append(f"n={len(idx)} · {cc[0][:10]} {cc[1] / len(idx):.0%} · {dc[0][:12]} {dc[1] / len(idx):.0%}")
ax.set_xticks([5 + 10 * i for i in range(len(labels))], labels, rotation=90, fontsize=8, color=INK)
ax.set_ylabel("Ward distance", color=MUTED)
ax.set_title(f"Dendrogram, {MAIN[0]} with Petri-scenario mean removed (top 20 branches)\n"
             "each leaf: size · most common cause and its share · most common domain and its share",
             loc="left", fontsize=10, color=INK)
for sp in ["top", "right"]:
    ax.spines[sp].set_visible(False)
fig.tight_layout()
fig.savefig(HERE / "dendrogram.png", dpi=150, bbox_inches="tight")
print("\nsaved ami_vs_k.png, dendrogram.png")
