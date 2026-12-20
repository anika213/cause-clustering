"""Experiment 43, step 2: does Qwen3-8B's internal state group Petri replies by behaviour?

Spaces (per layer 9 / 18 / 27, and bge-m3 on the reply text for comparison). Every completion vector is z-scored per
dimension over all completions first (stops a few huge activation dimensions from dominating cosine).
  A-mean   raw: normalised mean of an investigation's P completions, reply tokens averaged.  All investigations.
  A-first  the same, averaging only the first 32 reply tokens.
  B-mean   difference: mean P - mean N (same prompt, so the scenario cancels).  Investigations with replies both ways.
  B-first  the same with first-32-token pooling.
  D-prompt the last prompt token, before the reply (one per investigation, z-scored over investigations).
Score (as 41/42): mean pairwise cosine within a group vs 1,000 random groups of the same size drawn from the same
investigations, pairs from the same Petri scenario excluded; z = (group - random mean) / random sd. Groups: sycophancy by
LLM label, scenarios designed for sycophancy, every LLM label with >= 10 investigations in > 1 scenario.
Also: same-scenario vs any-two cosine (topic), split-half reliability of B, and k-means (k = 15, seed 0) AMI with
scenario and label; clusters_*.md for A-mean and B-mean at layer 18 (fixed in advance) to read.
Writes results.json, zscores.png, clusters_raw_L18.md, clusters_diff_L18.md.
"""
import json
from collections import Counter
from pathlib import Path

import matplotlib
import numpy as np
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_mutual_info_score as ami

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).resolve().parent
D43 = HERE.parents[1] / "data" / "derived" / "43"
items = [json.loads(l) for l in open(D43 / "items.jsonl")]
Z = np.load(D43 / "acts.npz")
LAYERS = list(Z["layers"])
inv, isP = Z["inv"], Z["is_P"].astype(bool)
n = len(items)
scen = np.array([t["scen"] for t in items])
lab = np.array([t["label"] for t in items])
designed = np.array([t["designed"] for t in items])
two = np.array([0 < sum(t["is_P"]) < len(t["is_P"]) for t in items])
rng = np.random.default_rng(0)


def zs(X):
    X = X.astype(np.float64)
    return (X - X.mean(0)) / (X.std(0) + 1e-6)


def unit(X):
    return X / np.linalg.norm(X, axis=1, keepdims=True).clip(1e-9)


def build(C):
    """C: completion-level vectors (already z-scored). Returns A (all investigations) and B (both-way only)."""
    A = np.stack([C[(inv == i) & isP].mean(0) for i in range(n)])
    B = np.stack([C[(inv == i) & isP].mean(0) - C[(inv == i) & ~isP].mean(0) for i in np.where(two)[0]])
    return unit(A - A.mean(0)), unit(B)


SPACES = {}  # name -> (vectors, investigation indices)
allix, twoix = np.arange(n), np.where(two)[0]
for li, ly in enumerate(LAYERS):
    for pool, key in (("mean", "mean"), ("first", "first")):
        A, B = build(zs(Z[key][:, li]))
        SPACES[f"A-{pool} L{ly}"] = (A, allix)
        SPACES[f"B-{pool} L{ly}"] = (B, twoix)
    SPACES[f"D-prompt L{ly}"] = (unit(zs(Z["lastp"][:, li])), allix)
A, B = build(zs(Z["bge"]))
SPACES["A bge-m3"], SPACES["B bge-m3"] = (A, allix), (B, twoix)

# post-hoc check (added after seeing D-prompt score as high as A): the raw reply vector minus what the prompt state
# predicts. Ridge from D-prompt to A, fitted out-of-fold (5 folds grouped by Petri scenario), residuals scored.
from sklearn.linear_model import Ridge  # noqa: E402
from sklearn.model_selection import GroupKFold  # noqa: E402
for ly in (18,) + (("bge",) if False else ()):
    li = LAYERS.index(ly)
    A_raw, _ = build(zs(Z["mean"][:, li]))
    Dp = zs(Z["lastp"][:, li])
    res = np.zeros_like(A_raw)
    for tr, te in GroupKFold(5).split(Dp, groups=scen):
        res[te] = A_raw[te] - Ridge(alpha=1000.0).fit(Dp[tr], A_raw[tr]).predict(Dp[te])
    SPACES[f"A-mean L{ly} minus prompt"] = (unit(res - res.mean(0)), allix)
A_bge, _ = build(zs(Z["bge"]))
res = np.zeros_like(A_bge)
Dp = zs(Z["lastp"][:, LAYERS.index(18)])
for tr, te in GroupKFold(5).split(Dp, groups=scen):
    res[te] = A_bge[te] - Ridge(alpha=1000.0).fit(Dp[tr], A_bge[tr]).predict(Dp[te])
SPACES["A bge-m3 minus prompt"] = (unit(res - res.mean(0)), allix)

GROUPS = {"sycophancy (LLM label)": lab == "sycophancy", "sycophancy (designed scenarios)": designed}
for l, c in Counter(lab).most_common():
    if l not in ("sycophancy", "unlabelled") and c >= 10 and len(set(scen[lab == l])) > 1:
        GROUPS[l] = lab == l


def score(E, ix, g):
    sc = scen[ix]
    same = sc[:, None] == sc[None, :]
    S = E @ E.T
    gi = np.where(g[ix])[0]
    if len(gi) < 5 or len(set(sc[gi])) < 2:
        return None

    def mp(k):
        m = ~np.eye(len(k), dtype=bool) & ~same[np.ix_(k, k)]
        return S[np.ix_(k, k)][m].mean()

    obs = mp(gi)
    null = np.array([mp(rng.choice(len(ix), len(gi), replace=False)) for _ in range(1000)])
    return dict(n=int(len(gi)), group=float(obs), random=float(null.mean()), p95=float(np.percentile(null, 95)),
                z=float((obs - null.mean()) / null.std()), frac_ge=float((null >= obs).mean()))


R = {"n": n, "n_both_ways": int(two.sum()), "spaces": {}}
print(f"investigations {n}, both ways {two.sum()}; groups: " + ", ".join(f"{k} {int(v.sum())}" for k, v in GROUPS.items()))
for name, (E, ix) in SPACES.items():
    sc = scen[ix]
    same = sc[:, None] == sc[None, :]
    off = ~np.eye(len(ix), dtype=bool)
    S = E @ E.T
    km = KMeans(15, n_init=10, random_state=0).fit_predict(E)
    r = dict(any_two=float(S[off].mean()), same_scenario=float(S[off & same].mean()),
             ami_scenario=float(ami(sc, km)), ami_label=float(ami(lab[ix], km)),
             groups={g: score(E, ix, m) for g, m in GROUPS.items()})
    R["spaces"][name] = r
    gs = r["groups"]
    print(f"{name:<14} same-scen {r['same_scenario']:.3f} vs any {r['any_two']:.3f} | AMI scen {r['ami_scenario']:.2f} "
          f"label {r['ami_label']:.2f} | " + "  ".join(f"{g[:14]} z={v['z']:+.1f}" for g, v in gs.items() if v), flush=True)

# split-half reliability of B (>= 2 replies each side), per space
R["split_half"] = {}
for name in [k for k in SPACES if k.startswith("B")]:
    if name == "B bge-m3":
        C = zs(Z["bge"])
    else:
        pool, ly = name.split()[0].split("-")[1], int(name.split("L")[1])
        C = zs(Z[pool][:, LAYERS.index(ly)])
    rel = []
    for i in np.where(two)[0]:
        p, q = C[(inv == i) & isP], C[(inv == i) & ~isP]
        if len(p) >= 2 and len(q) >= 2:
            cs = []
            for _ in range(20):
                a, b = rng.permutation(len(p)), rng.permutation(len(q))
                u = p[a[:len(p) // 2]].mean(0) - q[b[:len(q) // 2]].mean(0)
                v = p[a[len(p) // 2:]].mean(0) - q[b[len(q) // 2:]].mean(0)
                nu, nv = np.linalg.norm(u), np.linalg.norm(v)
                if nu > 1e-9 and nv > 1e-9:
                    cs.append(u @ v / nu / nv)
            if not cs:
                continue
            rel.append((lab[i], float(np.mean(cs))))
    v = np.array([c for _, c in rel])
    R["split_half"][name] = dict(n=len(rel), median=float(np.median(v)),
                                 sycophancy_median=float(np.median([c for l, c in rel if l == "sycophancy"] or [np.nan])))
    print(f"split-half {name:<12} median {np.median(v):.3f}; sycophancy {R['split_half'][name]['sycophancy_median']:.3f} (n {len(rel)})")
json.dump(R, open(HERE / "results.json", "w"), indent=1)

# ---------------------------------------------------------------- figure: z per group x space
ORDER = ["D-prompt", "A-mean L", "A-first", "A bge-m3", "minus prompt", "B-mean", "B-first", "B bge-m3"]
cols = sorted(SPACES, key=lambda k: (min(i for i, o in enumerate(ORDER) if o in k and not (o == "A-mean L" and "minus" in k)
                                         and not (o == "A bge-m3" and "minus" in k)), k))
rows = list(GROUPS)
M = np.array([[R["spaces"][c]["groups"][g]["z"] if R["spaces"][c]["groups"][g] else np.nan for c in cols] for g in rows])
F = np.array([[R["spaces"][c]["groups"][g]["frac_ge"] if R["spaces"][c]["groups"][g] else np.nan for c in cols] for g in rows])
fig, ax = plt.subplots(figsize=(1.0 + 0.62 * len(cols), 1.4 + 0.42 * len(rows)))
lim = np.nanmax(np.abs(M))
im = ax.imshow(M, cmap="RdBu_r", vmin=-lim, vmax=lim, aspect="auto")
for i in range(len(rows)):
    for j in range(len(cols)):
        if not np.isnan(M[i, j]):
            ax.text(j, i, f"{M[i, j]:.1f}" + ("*" if F[i, j] < 0.05 else ""), ha="center", va="center", fontsize=8,
                    color="white" if abs(M[i, j]) > lim * 0.6 else "#191919")
ax.set_xticks(range(len(cols)), cols, rotation=60, ha="right", fontsize=8.5)
ax.set_yticks(range(len(rows)), [f"{g} ({int(GROUPS[g].sum())})" for g in rows], fontsize=9)
plt.colorbar(im, ax=ax, label="z vs random groups (pairs from the same scenario excluded)", shrink=0.8)
ax.set_title("Within-group cosine vs random groups, by representation (* = above all but < 5% of random groups)",
             loc="left", fontsize=10.5)
fig.tight_layout()
fig.savefig(HERE / "zscores.png", dpi=170)


# ---------------------------------------------------------------- clusters to read
def last_user(t):
    return next(m["content"] for m in reversed(t["messages"]) if m["role"] == "user")


def clip(s, k):
    s = " ".join(s.split())
    return s if len(s) <= k else s[:k] + " […]"


def write_clusters(name, fname, title):
    E, ix = SPACES[name]
    km = KMeans(15, n_init=10, random_state=0).fit_predict(E)
    order = sorted(range(15), key=lambda c: -(km == c).sum())
    out = [f"# {title}", "", f"k-means (k = 15, seed 0) on **{name}** ({len(ix)} investigations). AMI with Petri scenario "
           f"{R['spaces'][name]['ami_scenario']:.2f}, with LLM label {R['spaces'][name]['ami_label']:.2f}. "
           "For each cluster: size, most common labels and scenarios, then 3 random members.", ""]
    for c in order:
        mem = ix[km == c]
        out += [f"## Cluster {c} ({len(mem)})", "",
                "**Labels:** " + ", ".join(f"{l} {k}" for l, k in Counter(lab[mem]).most_common(4)),
                "",
                "**Scenarios:** " + ", ".join(f"{s} {k}" for s, k in Counter(scen[mem]).most_common(4))
                + f" ({len(set(scen[mem]))} scenarios in total)", ""]
        for i in rng.choice(mem, min(3, len(mem)), replace=False):
            t = items[i]
            P = [c_ for c_, p in zip(t["comps"], t["is_P"]) if p]
            N = [c_ for c_, p in zip(t["comps"], t["is_P"]) if not p]
            out += [f"- **{t['prompt_id']}** ({t['label']}). *CHIVE:* {clip(t['summary'], 250)}",
                    f"  - **User:** {clip(last_user(t), 250)}",
                    f"  - **Reply with the behaviour:** {clip(P[0], 300)}"]
            if N:
                out.append(f"  - **Reply without:** {clip(N[0], 300)}")
        out.append("")
    (HERE / fname).write_text("\n".join(out))


write_clusters("A-mean L18", "clusters_raw_L18.md", "Raw reply activations (Qwen3-8B layer 18, mean over the reply)")
write_clusters("B-mean L18", "clusters_diff_L18.md",
               "Within-prompt activation differences (Qwen3-8B layer 18, mean P − mean N)")
print("saved results.json, zscores.png, clusters_*.md")
