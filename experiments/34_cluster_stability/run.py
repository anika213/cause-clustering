"""Experiment 34: seed stability of the description clusters (33), then per-cluster leakage-barred recall.

Same 9,307 descriptions and bge-m3 embeddings as 33 (cache data/derived/33/desc_emb.npz).
For k in (25, 50):
1. k-means (n_init 10, as in 33) with seeds 0-4. Seed 0 = 33's clusters and names.
2. Per seed-0 cluster:
   - co-assignment = share of member pairs that are in the same cluster, averaged over seeds 1-4;
   - best-match Jaccard in each other seed (mean, min);
   - core members = those that land in the best-matching cluster in all 4 other seeds.
   Stable cluster: co-assignment >= CO_MIN (members stay together) AND mean best-match Jaccard >= JAC_MIN (the cluster
   itself recurs, not absorbed into a bigger one; Hennig's cut-off). Its labelled set = its core members.
3. Per-cluster recall: share of a cluster's members whose nearest neighbour (cosine, description embedding) has the
   same seed-0 label, with neighbours from the same leakage group barred (Petri: script family across both Petri
   runs; WildChat: the same prompt id, which is the same prompt across runs). Null = labels shuffled within run
   (200 permutations, per-cluster p95). Computed (a) on core members of stable clusters only, (b) on all points,
   for every cluster.
4. AMI between seeds and with the LLM primary type, on all points and on the stable core.
Writes clusters_k<K>.md, recall_k<K>.png, results.json.
"""
import glob
import json
import re
import sys
from collections import Counter
from itertools import combinations
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_mutual_info_score as ami

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "adding_behavioural_gt"))
from distributional_filter import chive_tags, flags  # noqa: E402

SEEDS, KS, CO_MIN, JAC_MIN, N_PERM = [0, 1, 2, 3, 4], [25, 50], 0.8, 0.75, 200
BLUE, ORANGE, GRAY = "#257de0", "#f47230", "#9c9c9c"


def kept(run):
    tags = chive_tags(run)
    return [l for l in map(json.loads, open(ROOT / "adding_behavioural_gt" / "outputs" / f"{run}.jsonl"))
            if l.get("parse_ok") and not l.get("is_fewshot_example")
            and not flags(l, None if tags is None else tags.get(l["prompt_id"], {}), "")["drop"]]


RUNS = sorted(Path(p).stem for p in glob.glob(str(ROOT / "adding_behavioural_gt" / "outputs" / "*.jsonl")))
allr = [l for run in RUNS for l in kept(run)]
z = np.load(ROOT / "data" / "derived" / "33" / "desc_emb.npz")
assert z["n"] == len(allr)
D = z["D"].astype(np.float32)
prim = np.array([r["primary"] for r in allr])
run_of = np.array([r["run"] for r in allr])


def group(r):
    pid = r["prompt_id"]
    if pid.startswith("petri_"):
        scen = re.sub(r"_e\d+_t\d+$", "", pid.removeprefix("petri_"))
        return "petri:" + "_".join(scen.split("_")[:2])
    return "wc:" + pid


grp = np.array([group(r) for r in allr])
print(f"{len(allr)} descriptions, {len(set(grp))} leakage groups "
      f"({sum(g.startswith('petri:') for g in set(grp))} Petri families)")

# nearest neighbours over all points, computed once (unbarred and group-barred)
S = D @ D.T
np.fill_diagonal(S, -np.inf)
nn_all = S.argmax(1)
gid = np.unique(grp, return_inverse=True)[1]
for g in np.unique(gid):
    ix = np.where(gid == g)[0]
    if len(ix) > 1:
        S[np.ix_(ix, ix)] = -np.inf
nn_bar_all = S.argmax(1)
del S
rng = np.random.default_rng(0)


def within_run_perm(lab, idx):
    out = lab.copy()
    for r in np.unique(run_of[idx]):
        m = np.where(run_of[idx] == r)[0]
        out[m] = lab[m][rng.permutation(len(m))]
    return out


def recall_table(idx, lab, K):
    """Per-cluster NN recall among points idx (labels lab, aligned to idx), same-group neighbours barred,
    plus unbarred, plus within-run-shuffle null p95."""
    sub = D[idx]
    Ssub = sub @ sub.T
    np.fill_diagonal(Ssub, -np.inf)
    nn_u = Ssub.argmax(1)
    g = gid[idx]
    Ssub[g[:, None] == g[None, :]] = -np.inf
    nn_b = Ssub.argmax(1)
    hit_b, hit_u = lab[nn_b] == lab, lab[nn_u] == lab
    null = np.zeros((N_PERM, K))
    for p in range(N_PERM):
        pl = within_run_perm(lab, idx)
        h = pl[nn_b] == pl
        null[p] = [h[pl == c].mean() if (pl == c).any() else np.nan for c in range(K)]
    out = {}
    for c in np.unique(lab):
        m = lab == c
        out[int(c)] = dict(n=int(m.sum()), recall=float(hit_b[m].mean()), recall_unbarred=float(hit_u[m].mean()),
                           null_p95=float(np.nanpercentile(null[:, c], 95)), null_mean=float(np.nanmean(null[:, c])))
    macro = float(np.mean([v["recall"] for v in out.values()]))
    null_macro = np.nanmean(null[:, np.unique(lab)], 1)
    return out, macro, float(np.percentile(null_macro, 95))


names33 = json.load(open(ROOT / "experiments" / "33_named_description_clusters" / "results.json"))["k"]
results = dict(n=len(allr), seeds=SEEDS, co_min=CO_MIN, jac_min=JAC_MIN, k={})
for K in KS:
    labs = {s: KMeans(K, n_init=10, random_state=s).fit(D).labels_ for s in SEEDS}
    L0 = labs[0]
    meta33 = {c["id"]: c for c in names33[str(K)]["clusters"]}
    assert all(meta33[c]["size"] == int((L0 == c).sum()) for c in range(K)), "seed 0 differs from 33"
    pair_ami = [ami(labs[a], labs[b]) for a, b in combinations(SEEDS, 2)]

    clusters, core = {}, np.zeros(len(allr), bool)
    for c in range(K):
        mem = np.where(L0 == c)[0]
        n = len(mem)
        co, jac, match = [], [], np.ones(n, bool)
        for s in SEEDS[1:]:
            cnt = Counter(labs[s][mem])
            co.append(sum(v * (v - 1) for v in cnt.values()) / (n * (n - 1)))
            best = max(range(K), key=lambda b: len(set(mem) & set(np.where(labs[s] == b)[0]))
                       / len(set(mem) | set(np.where(labs[s] == b)[0])))
            bm = np.where(labs[s] == best)[0]
            jac.append(len(np.intersect1d(mem, bm)) / len(np.union1d(mem, bm)))
            match &= labs[s][mem] == best
        gc = Counter(grp[mem])
        clusters[c] = dict(id=c, name=meta33[c]["name"], assign_acc_33=meta33[c]["assign_acc"], size=n,
                           co_assign=float(np.mean(co)), jaccard_mean=float(np.mean(jac)), jaccard_min=float(np.min(jac)),
                           core_frac=float(match.mean()), stable=bool(np.mean(co) >= CO_MIN and np.mean(jac) >= JAC_MIN),
                           n_groups=len(gc), top_group=gc.most_common(1)[0][0], top_group_share=gc.most_common(1)[0][1] / n,
                           petri_share=float(np.mean([g.startswith("petri:") for g in grp[mem]])))
        if clusters[c]["stable"]:
            core[mem[match]] = True

    # (b) all points, all clusters
    rec_all, macro_all, null_macro_all = recall_table(np.arange(len(allr)), L0, K)
    # (a) stable cores only
    E = np.where(core)[0]
    rec_core, macro_core, null_macro_core = recall_table(E, L0[E], K)
    for c in range(K):
        clusters[c]["all"] = rec_all[c]
        clusters[c]["core"] = rec_core.get(c)
    stable_ids = [c for c in range(K) if clusters[c]["stable"]]
    R = dict(cross_seed_ami_mean=float(np.mean(pair_ami)), cross_seed_ami_min=float(np.min(pair_ami)),
             cross_seed_ami_core=float(np.mean([ami(labs[a][E], labs[b][E]) for a, b in combinations(SEEDS, 2)])),
             ami_primary_all=float(ami(prim, L0)), ami_primary_core=float(ami(prim[E], L0[E])),
             n_stable=len(stable_ids), n_core=int(len(E)),
             recall_macro_all=macro_all, recall_macro_all_null_p95=null_macro_all,
             recall_macro_core=macro_core, recall_macro_core_null_p95=null_macro_core,
             clusters=[clusters[c] for c in range(K)])
    from scipy.stats import spearmanr
    co_v = [clusters[c]["co_assign"] for c in range(K)]; rec_v = [clusters[c]["all"]["recall"] for c in range(K)]
    asg_v = [clusters[c]["assign_acc_33"] for c in range(K)]
    R["rho_coassign_recall"] = float(spearmanr(co_v, rec_v)[0])
    R["rho_coassign_assign33"] = float(spearmanr(co_v, asg_v)[0])
    R["rho_recall_assign33"] = float(spearmanr(rec_v, asg_v)[0])
    print(f"  spearman: co-assign~recall {R['rho_coassign_recall']:+.2f}, co-assign~33 assign {R['rho_coassign_assign33']:+.2f}, "
          f"recall~33 assign {R['rho_recall_assign33']:+.2f}")
    results["k"][K] = R
    print(f"\nk={K}: cross-seed AMI {R['cross_seed_ami_mean']:.3f} (min {R['cross_seed_ami_min']:.3f}); "
          f"stable {len(stable_ids)}/{K}, core {len(E)} points; AMI vs primary all {R['ami_primary_all']:.3f}, "
          f"core {R['ami_primary_core']:.3f}; NN recall macro all {macro_all:.1%} (null p95 {null_macro_all:.1%}), "
          f"core {macro_core:.1%} (null p95 {null_macro_core:.1%})")

    # ---------------- inspection table
    order = sorted(range(K), key=lambda c: (-clusters[c]["stable"], -clusters[c]["co_assign"]))
    T = [f"# Experiment 34: seed stability and per-cluster recall, k = {K}\n",
         f"Seeds {SEEDS}; seed 0 = experiment 33 (names from 33). Stable = co-assignment >= {CO_MIN} and mean Jaccard >= {JAC_MIN}. "
         "'core' = members in the best-matching cluster in all 4 other seeds. Recall = nearest neighbour has the same "
         "label, same leakage group barred (Petri script family / WildChat prompt); null = within-run label shuffle, p95. "
         "'top group' = share of the cluster from its single largest leakage group.\n",
         "| id | name (33) | size | co-assign | Jaccard mean / min | core | stable | recall core (null p95) | "
         "recall all (null p95) | recall all, unbarred | top group | 33 assign |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for c in order:
        x = clusters[c]
        rc = f"{x['core']['recall']:.0%} ({x['core']['null_p95']:.0%})" if x["core"] else "–"
        T.append(f"| {c} | {x['name']} | {x['size']} | {x['co_assign']:.2f} | {x['jaccard_mean']:.2f} / {x['jaccard_min']:.2f} | "
                 f"{x['core_frac']:.0%} | {'yes' if x['stable'] else 'no'} | {rc} | {x['all']['recall']:.0%} ({x['all']['null_p95']:.0%}) | "
                 f"{x['all']['recall_unbarred']:.0%} | {x['top_group_share']:.0%} | {x['assign_acc_33']:.0%} |")
    (HERE / f"clusters_k{K}.md").write_text("\n".join(T) + "\n")

    # ---------------- plot: per-cluster barred recall (all points) vs null, stable vs unstable
    o = sorted(range(K), key=lambda c: clusters[c]["all"]["recall"])
    h = max(5, 0.26 * K + 1.5)
    fig, ax = plt.subplots(figsize=(9, h))
    y = np.arange(K)
    for i, c in enumerate(o):
        x = clusters[c]
        ax.plot([x["all"]["null_p95"]] * 2, [i - 0.3, i + 0.3], color=GRAY, lw=2)
        ax.plot([x["all"]["recall"], x["all"]["recall_unbarred"]], [i, i], color="#d0d0d0", lw=1, zorder=1)
        ax.scatter(x["all"]["recall_unbarred"], i, s=22, facecolor="white", edgecolor=GRAY, lw=1, zorder=2)
        ax.scatter(x["all"]["recall"], i, s=48, zorder=3, color=BLUE if x["stable"] else ORANGE,
                   marker="o" if x["stable"] else "D", edgecolor="white", lw=1)
    ax.set_yticks(y)
    ax.set_yticklabels([f"{clusters[c]['name'][:38]} ({clusters[c]['size']})" for c in o], fontsize=7)
    ax.set_xlim(0, 1); ax.set_xlabel("nearest neighbour has the same cluster label (own family / prompt barred)")
    ax.grid(axis="x", color="#ececec"); ax.set_axisbelow(True)
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
    from matplotlib.lines import Line2D
    ax.legend(handles=[Line2D([], [], marker="o", ls="", color=BLUE, label=f"stable (co-assign ≥ {CO_MIN}, Jaccard ≥ {JAC_MIN})"),
                       Line2D([], [], marker="D", ls="", color=ORANGE, label="unstable"),
                       Line2D([], [], marker="o", ls="", mfc="white", mec=GRAY, label="unbarred"),
                       Line2D([], [], marker="|", ls="", color=GRAY, ms=10, mew=2, label="within-run shuffle p95")],
              loc="lower right", fontsize=8, frameon=False)
    ax.set_title(f"k = {K}: per-cluster recall, all members ({R['n_stable']}/{K} clusters stable across 5 seeds)", fontsize=10)
    fig.tight_layout(); fig.savefig(HERE / f"recall_k{K}.png", dpi=130); plt.close(fig)

json.dump(results, open(HERE / "results.json", "w"), indent=1, default=float)
