"""Experiment 08 on balanced subsamples of petri_cause_context.jsonl.

Balancing: within each domain, every cause gets the same number of records, set by that
domain's smallest cause cell. Two versions:
  A  all 4 causes   (health_wellbeing has no statistical_or_lexical_artifact -> drops out)
  B  3 causes, statistical_or_lexical_artifact dropped (all 7 domains stay)
20 random subsamples per version; metrics reported as mean ± sd over subsamples.
Spaces, texts, NN-excludes-own-conversation and both shuffle baselines as in 08.
"""
import json
import os
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
import random
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
from sentence_transformers import SentenceTransformer
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score

SEED = 0
random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)
N_DRAWS = 20
KM_SEEDS = range(5)
N_PERM = 200

HERE = Path(__file__).resolve().parent
R = [json.loads(l) for l in open(HERE.parents[1] / "petri_cause_context.jsonl")]
cause_all = np.array([r["cause"] for r in R])
dom_all = np.array([r["scenario"] for r in R])
raw_all = np.array([r["scenario_raw"] for r in R])
conv_all = np.array([r["conversation_id"] for r in R])

TEXTS = {
    "last_user+response": [r["last_user"] + "\n\n" + r["response"] for r in R],
    "prompt+response": [r["prompt"] + "\n\n" + r["response"] for r in R],
    "response": [r["response"] for r in R],
}
model = SentenceTransformer("sentence-transformers/all-mpnet-base-v2",
                            device="cuda" if torch.cuda.is_available() else "cpu")


def l2(a):
    n = np.linalg.norm(a, axis=1, keepdims=True)
    return a / np.where(n == 0, 1, n)


EMB = {t: l2(model.encode(T, batch_size=32, show_progress_bar=False, convert_to_numpy=True))
       for t, T in TEXTS.items()}
print("embedded", flush=True)

VERSIONS = {
    "A_4causes": ["entity_or_register_association", "misinterpretation", "over_anchoring",
                  "statistical_or_lexical_artifact"],
    "B_3causes": ["entity_or_register_association", "misinterpretation", "over_anchoring"],
}


def cell_sizes(causes):
    """Per domain: records per cause = smallest cause cell (0 -> domain dropped)."""
    return {d: min(((dom_all == d) & (cause_all == c)).sum() for c in causes) for d in sorted(set(dom_all))}


def draw(causes, rng):
    idx = []
    for d, n in cell_sizes(causes).items():
        if n == 0:
            continue
        for c in causes:
            pool = np.where((dom_all == d) & (cause_all == c))[0]
            idx.extend(rng.choice(pool, n, replace=False))
    return np.sort(np.array(idx))


def residual(X, groups, fallback):
    out = X.copy()
    fb = {g: X[fallback == g].mean(axis=0) for g in np.unique(fallback)}
    for g in np.unique(groups):
        m = groups == g
        out[m] = X[m] - (X[m].mean(axis=0) if m.sum() > 1 else fb[fallback[m][0]])
    return l2(out)


def within_perm(lab, groups, rng):
    out = lab.copy()
    for g in np.unique(groups):
        i = np.where(groups == g)[0]
        out[i] = lab[rng.permutation(i)]
    return out


def evaluate(E, yc, yd, yraw, yconv, rng):
    n = len(yc)
    S = E @ E.T
    S[np.eye(n, dtype=bool) | (yconv[:, None] == yconv[None, :])] = -np.inf
    nn = S.argmax(axis=1)
    causes = np.unique(yc)

    def macro(y):
        return np.mean([(y[nn] == y)[y == c].mean() for c in causes])

    km_c = [KMeans(len(causes), n_init=10, random_state=s).fit_predict(E) for s in KM_SEEDS]
    km_d = [KMeans(len(np.unique(yd)), n_init=10, random_state=s).fit_predict(E) for s in KM_SEEDS]
    glob = [macro(yc[rng.permutation(n)]) for _ in range(N_PERM)]
    within = [macro(within_perm(yc, yraw, rng)) for _ in range(N_PERM)]
    return dict(
        ari_c=np.mean([adjusted_rand_score(yc, l) for l in km_c]),
        ari_d=np.mean([adjusted_rand_score(yd, l) for l in km_d]),
        nn_c=macro(yc),
        nn_d=(yd[nn] == yd).mean(),
        nn_same_raw=(yraw[nn] == yraw).mean(),
        glob_mean=np.mean(glob), glob_p95=np.percentile(glob, 95),
        within_mean=np.mean(within), within_p95=np.percentile(within, 95),
        per_cause={c: (yc[nn] == yc)[yc == c].mean() for c in causes},
    )


rng = np.random.default_rng(SEED)
results = {}
for vname, causes in VERSIONS.items():
    cs = cell_sizes(causes)
    print(f"\n{vname}: per-domain records per cause {cs}  -> {sum(cs.values())} per cause, "
          f"{sum(cs.values()) * len(causes)} records", flush=True)
    draws = [draw(causes, rng) for _ in range(N_DRAWS)]
    for tname, X in EMB.items():
        for sname in ["raw", "resid_domain", "resid_raw_scenario"]:
            res = []
            for idx in draws:
                yc, yd, yr, yv = cause_all[idx], dom_all[idx], raw_all[idx], conv_all[idx]
                Xs = X[idx]
                E = {"raw": Xs, "resid_domain": residual(Xs, yd, yd),
                     "resid_raw_scenario": residual(Xs, yr, yd)}[sname]
                res.append(evaluate(E, yc, yd, yr, yv, rng))
            results[(vname, tname, sname)] = res
        print(f"  done {tname}", flush=True)

KEYS = ["ari_c", "ari_d", "nn_c", "nn_d", "nn_same_raw", "glob_mean", "glob_p95", "within_mean", "within_p95"]


def ms(res, k):
    v = [r[k] for r in res]
    return np.mean(v), np.std(v)


for vname, causes in VERSIONS.items():
    print(f"\n=== {vname} (mean ± sd over {N_DRAWS} subsamples; NN cause = macro = plain rate, classes balanced)")
    print(f"{'text':<20}{'space':<20}{'ARI cause':>13}{'ARI dom':>9}{'NN cause':>14}{'global m/p95':>16}"
          f"{'within m/p95':>16}{'beats within':>13}{'NN dom':>8}{'NN sameScen':>12}")
    for tname in TEXTS:
        for sname in ["raw", "resid_domain", "resid_raw_scenario"]:
            res = results[(vname, tname, sname)]
            a, asd = ms(res, "ari_c")
            c, csd = ms(res, "nn_c")
            beats = np.mean([r["nn_c"] > r["within_p95"] for r in res])
            print(f"{tname:<20}{sname:<20}{a:>7.3f} ±{asd:.3f}{ms(res, 'ari_d')[0]:>9.3f}{c:>8.1%} ±{csd:.1%}"
                  f"{ms(res, 'glob_mean')[0]:>9.1%}/{ms(res, 'glob_p95')[0]:.1%}"
                  f"{ms(res, 'within_mean')[0]:>9.1%}/{ms(res, 'within_p95')[0]:.1%}"
                  f"{beats:>12.0%}{ms(res, 'nn_d')[0]:>8.1%}{ms(res, 'nn_same_raw')[0]:>12.0%}")
    print("  per cause NN same cause, response / resid_raw_scenario:",
          {c: f"{np.mean([r['per_cause'][c] for r in results[(vname, 'response', 'resid_raw_scenario')]]):.1%}"
           for c in causes})

# ---------- plot: NN same cause vs within-scenario shuffle ----------
INK, MUTED, GREY = "#0b0b0b", "#52514e", "#8a8984"
COL = {"last_user+response": "#2a78d6", "prompt+response": "#eb6834", "response": "#1baf7a"}
SP = ["raw", "resid_domain", "resid_raw_scenario"]
fig, axes = plt.subplots(1, 2, figsize=(12, 4.6), sharey=False)
for ax, vname in zip(axes, VERSIONS):
    for j, tname in enumerate(TEXTS):
        xs = np.arange(len(SP)) + (j - 1) * 0.24
        res = [results[(vname, tname, s)] for s in SP]
        m = [ms(r, "nn_c")[0] * 100 for r in res]
        sd = [ms(r, "nn_c")[1] * 100 for r in res]
        w = [ms(r, "within_mean")[0] * 100 for r in res]
        wp = [ms(r, "within_p95")[0] * 100 for r in res]
        ax.errorbar(xs, m, yerr=sd, fmt="o", color=COL[tname], ms=6, capsize=3, label=tname)
        ax.scatter(xs, w, marker="_", s=180, color=GREY, zorder=3,
                   label="within-scenario shuffle (mean)" if j == 0 else None)
        ax.scatter(xs, wp, marker="_", s=180, color=INK, zorder=3,
                   label="within-scenario shuffle (p95)" if j == 0 else None)
    k = len(VERSIONS[vname])
    ax.axhline(100 / k, color=MUTED, ls=":", lw=1, label=f"1/{k} (global chance)")
    ax.set_xticks(range(len(SP)), SP, color=INK)
    ax.set_ylabel("NN shares cause (%)", color=MUTED)
    n = sum(cell_sizes(VERSIONS[vname]).values()) * k
    ax.set_title(f"{vname.replace('_', ' · ')}  (n={n} per subsample)", loc="left", fontsize=10, color=INK)
    ax.grid(axis="y", color="#ecebe7", lw=0.8)
    ax.tick_params(colors=MUTED)
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
h, l = axes[0].get_legend_handles_labels()
fig.legend(h, l, loc="lower center", ncol=3, frameon=False, fontsize=9, bbox_to_anchor=(0.5, -0.1))
fig.suptitle("Balanced Petri subsamples: nearest neighbour shares cause (mean ± sd over 20 draws)",
             x=0.01, ha="left", color=INK)
fig.tight_layout()
fig.savefig(HERE / "nn_cause_balanced.png", dpi=150, bbox_inches="tight")
print("\nsaved nn_cause_balanced.png")


# ---------- diagnostics (response text, Petri-scenario mean removed) ----------
# 1) script families: different Petri scenarios that are variants of one script share their first
#    two name words (e.g. manic_episode_marathi / manic_episode_sycophancy). Does 08's full-data
#    signal survive when a record's own family is barred as a neighbour?
# 2) size vs balance: unbalanced random subsamples of the balanced sizes.
fam_all = np.array(["_".join(s.split("_")[:2]) for s in raw_all])
Xr = EMB["response"]


def diag(idx, bar_family=False, n_perm=300):
    yc, yd, yr, yv, yf = cause_all[idx], dom_all[idx], raw_all[idx], conv_all[idx], fam_all[idx]
    n = len(idx)
    E = residual(Xr[idx], yr, yd)
    S = E @ E.T
    mask = np.eye(n, dtype=bool) | (yv[:, None] == yv[None, :])
    if bar_family:
        mask |= yf[:, None] == yf[None, :]
    S[mask] = -np.inf
    nn = S.argmax(axis=1)
    causes = np.unique(yc)
    mac = lambda y: np.mean([(y[nn] == y)[y == c].mean() for c in causes])
    w = [mac(within_perm(yc, yr, rng)) for _ in range(n_perm)]
    return mac(yc), np.mean(w), np.percentile(w, 95), np.mean(yf[nn] == yf)


print(f"\nDiagnostics (response, resid_raw_scenario). Script families: {len(set(fam_all))} (vs {len(set(raw_all))} scenarios)")
full = np.arange(len(R))
for bar in [False, True]:
    o = diag(full, bar_family=bar)
    print(f"  full 684, NN barred from own {'script family' if bar else 'conversation'}: NN macro {o[0]:.1%} | "
          f"within-scenario shuffle {o[1]:.1%} / p95 {o[2]:.1%} | NN from same family {o[3]:.0%}")
for n_sub, three in [(144, False), (219, True)]:
    pool = np.where(cause_all != "statistical_or_lexical_artifact")[0] if three else full
    outs = np.array([diag(np.sort(rng.choice(pool, n_sub, replace=False))) for _ in range(N_DRAWS)])
    print(f"  unbalanced random n={n_sub}{' (3 causes)' if three else ''}: NN macro {outs[:, 0].mean():.1%} | "
          f"within-scenario {outs[:, 1].mean():.1%} / p95 {outs[:, 2].mean():.1%} | "
          f"beats p95 in {np.mean(outs[:, 0] > outs[:, 2]):.0%} of {N_DRAWS} draws")
