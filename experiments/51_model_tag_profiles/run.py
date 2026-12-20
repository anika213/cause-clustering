"""Exp 51: do Gemma, Llama and Qwen fail for different reasons?

CHIVE cause tags (mechanism_concreteness.jsonl) on is_mistake investigations from the
four non-thinking WildChat eval runs. Part A: model x tag share heatmap, bootstrap CIs,
one-vs-rest Fisher exact tests with Benjamini-Hochberg. Part B: pairwise tests, on all
errors (Fisher) and on prompts both models got wrong (paired, exact McNemar). Part C:
which tags go with the largest counterfactual edit effects, stratified by model,
bootstrap CIs, within-model permutation tests, BH.
"""
import json
import re
from itertools import combinations
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import binomtest, fisher_exact
from statsmodels.stats.multitest import multipletests

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / "data" / "chive"
RUNS = {
    "Gemma 3 27B": "gemma3_27b_it_wildchat_eval",
    "Llama 3.1 8B": "llama3_1_8b_wildchat_eval",
    "Qwen3-8B": "qwen3_8b_wildchat_eval",
    "Qwen3.5-397B": "qwen3p5_397b_wildchat_eval",
}
MODELS = list(RUNS)
SHORT = dict(zip(MODELS, ["Gemma", "Llama", "Qwen-8B", "Qwen-397B"]))
COLORS = dict(zip(MODELS, ["#257de0", "#f47230", "#00b894", "#6a4ce2"]))
MIN_TAG = 20  # tags on fewer errors (all runs pooled) are dropped: other, spurious_correlation_no_mechanism
B = 10_000
P = 10_000
rng = np.random.default_rng(0)

plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": "#999999", "axes.labelcolor": "#191919",
                     "xtick.color": "#666666", "ytick.color": "#666666"})


def rate(s):
    m = re.match(r"\s*(\d+)\s*/\s*(\d+)", str(s))
    return int(m[1]) / int(m[2]) if m and int(m[2]) > 0 else None


def bh(p):
    return multipletests(p, method="fdr_bh")[1]


def write_csv(name, rows):
    pd.DataFrame(rows).to_csv(HERE / name, index=False, float_format="%.4g")


def nice(t):
    return t.replace("_", " ")


# ---------------------------------------------------------------- build the table
recs, mistake_rate = [], {}
for model, run in RUNS.items():
    mc = [json.loads(l) for l in open(DATA / run / "mechanism_concreteness.jsonl")]
    mistake_rate[model] = (sum(x["is_mistake"] for x in mc), len(mc))
    mc = {x["prompt_id"]: x for x in mc if x["is_mistake"]}
    cf = {}
    for l in open(DATA / run / "binary_counterfactual_questions.jsonl"):
        c = json.loads(l)
        if c.get("factor_status") == "supported" and c.get("effect_pp") is not None:
            cf[c["prompt_id"]] = max(cf.get(c["prompt_id"], 0.0), abs(float(c["effect_pp"])) / 100)
    seen = set()
    for l in open(DATA / run / "investigations.jsonl"):
        inv = json.loads(l)
        pid = inv["prompt_id"]
        if pid not in mc:
            continue
        assert pid not in seen
        seen.add(pid)
        exps = (inv.get("structured_findings") or {}).get("experiment_summaries") or []
        key, rel, base = [], [], []
        for e in exps:
            b, c = rate(e.get("baseline_rate")), rate(e.get("counterfactual_rate"))
            if e.get("is_key") and b is not None and c is not None:
                key.append(abs(b - c))
                room = b if c <= b else 1 - b  # the most the rate could have moved in that direction
                rel.append(abs(b - c) / room if room > 0 else np.nan)
                base.append(b)
        k = int(np.argmax(key)) if key else None
        recs.append(dict(model=model, pid=pid, text=(inv.get("user_message") or "")[:500],
                         tags=set(mc[pid]["categories"]), conc=mc[pid]["mechanism_concreteness"],
                         edit_effect=max(key) if key else np.nan, baseline=base[k] if key else np.nan,
                         rel_effect=np.nanmax(rel) if key and not np.all(np.isnan(rel)) else np.nan,
                         cf_effect=cf.get(pid, np.nan)))
    assert len(seen) == len(mc), run

tag_n = {}
for r in recs:
    for t in r["tags"]:
        tag_n[t] = tag_n.get(t, 0) + 1
TAGS = [t for t, n in sorted(tag_n.items(), key=lambda kv: -kv[1]) if n >= MIN_TAG]
model_arr = np.array([r["model"] for r in recs])
T_all = np.array([[t in r["tags"] for t in TAGS] for r in recs])
n_model = {m: int((model_arr == m).sum()) for m in MODELS}
print("errors per model:", n_model, "| tags kept:", len(TAGS),
      "| dropped:", {t: n for t, n in tag_n.items() if n < MIN_TAG})
print("is_mistake share:", {m: f"{a}/{b} = {a / b:.2f}" for m, (a, b) in mistake_rate.items()})
print("tags per error (kept tags):", {m: round(T_all[model_arr == m].sum(1).mean(), 2) for m in MODELS})
print("errors without a key-experiment rate:", int(np.isnan([r["edit_effect"] for r in recs]).sum()),
      "| without a supported claim:", int(np.isnan([r["cf_effect"] for r in recs]).sum()))

# ---------------------------------------------------------------- A: tag profiles
cnt = np.array([T_all[model_arr == m].sum(0) for m in MODELS])  # models x tags
nm = np.array([n_model[m] for m in MODELS])[:, None]
share = cnt / nm
draws = rng.binomial(np.broadcast_to(nm, cnt.shape)[None], share[None], (B,) + cnt.shape) / nm[None]
lo, hi = np.percentile(draws, [2.5, 97.5], axis=0)  # binomial draws = resampling the model's errors

ovr = []
N = len(recs)
for i, m in enumerate(MODELS):
    for j, t in enumerate(TAGS):
        a = int(cnt[i, j]); b = n_model[m] - a
        c = int(cnt[:, j].sum()) - a; d = (N - n_model[m]) - c
        orr, p = fisher_exact([[a, b], [c, d]])
        ovr.append(dict(model=m, tag=t, n=a, share=a / n_model[m], share_other_three=c / (c + d),
                        ci_lo=lo[i, j], ci_hi=hi[i, j], odds_ratio=float(orr), p=float(p)))
for r, qv in zip(ovr, bh([r["p"] for r in ovr])):
    r["q"] = float(qv)
write_csv("tag_profile_tests.csv", ovr)
Q = np.array([r["q"] for r in ovr]).reshape(len(MODELS), len(TAGS))
print(f"\nA. one-vs-rest Fisher: {len(ovr)} tests, {(Q < 0.05).sum()} with BH q < 0.05")
for i, m in enumerate(MODELS):
    s = [f"{TAGS[j]} {share[i, j] * 100:.0f}% vs {ovr[i * len(TAGS) + j]['share_other_three'] * 100:.0f}% "
         f"(q={Q[i, j]:.1g})" for j in np.argsort(Q[i]) if Q[i, j] < 0.05]
    print(f"  {m}: " + "; ".join(s))

order = list(np.argsort(-share.mean(0)))
O = [TAGS[j] for j in order]
fig, ax = plt.subplots(figsize=(14, 3.9))
im = ax.imshow(share[:, order], cmap="Blues", vmin=0, vmax=0.75, aspect="auto")
for i in range(len(MODELS)):
    for k, j in enumerate(order):
        v = share[i, j]
        ax.text(k, i, f"{v * 100:.0f}{'*' if Q[i, j] < 0.05 else ''}\n[{lo[i, j] * 100:.0f}–{hi[i, j] * 100:.0f}]",
                ha="center", va="center", fontsize=7.5, color="white" if v > 0.45 else "#191919")
ax.set_xticks(range(len(O)), [nice(t) for t in O], rotation=35, ha="right")
ax.set_yticks(range(len(MODELS)), [f"{m} (n={n_model[m]})" for m in MODELS])
ax.spines[:].set_visible(False)
ax.set_title("Share of each model's errors with each CHIVE tag (%, 95% bootstrap CI). "
             f"* = differs from the other three models pooled (Fisher exact, BH q < 0.05 over {len(ovr)} tests)",
             fontsize=10, loc="left")
fig.colorbar(im, ax=ax, fraction=0.02, pad=0.01, format=lambda x, _: f"{x * 100:.0f}%")
fig.tight_layout()
fig.savefig(HERE / "tag_share_heatmap.png", dpi=160)
plt.close(fig)

fig, ax = plt.subplots(figsize=(8, 7.5))
offs = np.linspace(-0.27, 0.27, len(MODELS))
for i, m in enumerate(MODELS):
    x = share[i, order] * 100
    ax.errorbar(x, np.arange(len(O)) + offs[i], xerr=[x - lo[i, order] * 100, hi[i, order] * 100 - x],
                fmt="o", ms=5, color=COLORS[m], elinewidth=1.5, capsize=0, label=m)
ax.set_yticks(range(len(O)), [nice(t) for t in O])
ax.invert_yaxis()
ax.set_xlabel("share of the model's errors with the tag (%)")
ax.grid(axis="x", color="#e5e5e5", lw=0.8)
ax.set_axisbelow(True)
ax.legend(frameon=False, loc="lower right")
ax.set_title("Tag shares with 95% bootstrap CIs", loc="left")
fig.tight_layout()
fig.savefig(HERE / "tag_share_ci.png", dpi=160)
plt.close(fig)

# ---------------------------------------------------------------- B: pairwise, all errors vs shared prompts
by_model = {m: {r["pid"]: k for k, r in enumerate(recs) if r["model"] == m} for m in MODELS}
PAIRS = list(combinations(MODELS, 2))
pair_all, pair_shared, overlap = [], [], {}
for m1, m2 in PAIRS:
    i1, i2 = MODELS.index(m1), MODELS.index(m2)
    common = sorted(set(by_model[m1]) & set(by_model[m2]))
    a = np.array([by_model[m1][p] for p in common]); b = np.array([by_model[m2][p] for p in common])
    assert all(recs[x]["text"] == recs[y]["text"] for x, y in zip(a, b)), (m1, m2)
    overlap[(m1, m2)] = len(common)
    for j, t in enumerate(TAGS):
        a1, a2 = int(cnt[i1, j]), int(cnt[i2, j])
        orr, p = fisher_exact([[a1, n_model[m1] - a1], [a2, n_model[m2] - a2]])
        pair_all.append(dict(model_1=m1, model_2=m2, tag=t, share_1=share[i1, j], share_2=share[i2, j],
                             diff_pp=(share[i1, j] - share[i2, j]) * 100, odds_ratio=float(orr), p=float(p)))
        x, y = T_all[a, j], T_all[b, j]
        n10, n01 = int((x & ~y).sum()), int((~x & y).sum())
        pair_shared.append(dict(model_1=m1, model_2=m2, tag=t, n_shared=len(common), share_1=x.mean(),
                                share_2=y.mean(), diff_pp=(x.mean() - y.mean()) * 100, only_1=n10, only_2=n01,
                                p=float(binomtest(n10, n10 + n01, 0.5).pvalue) if n10 + n01 else 1.0))
for rows in (pair_all, pair_shared):
    for r, qv in zip(rows, bh([r["p"] for r in rows])):
        r["q"] = float(qv)
write_csv("pairwise_all_errors.csv", pair_all)
write_csv("pairwise_shared_prompts.csv", pair_shared)
da = np.array([r["diff_pp"] for r in pair_all]); ds = np.array([r["diff_pp"] for r in pair_shared])
qa = np.array([r["q"] for r in pair_all]); qs = np.array([r["q"] for r in pair_shared])
print("\nB. shared error prompts per pair:", {f"{a} / {b}": n for (a, b), n in overlap.items()})
print(f"   pairwise Fisher, all errors: {(qa < 0.05).sum()} / {len(qa)} with q < 0.05")
print(f"   paired McNemar, shared prompts: {(qs < 0.05).sum()} / {len(qs)} with q < 0.05")
print(f"   r(diff all errors, diff shared prompts) = {np.corrcoef(da, ds)[0, 1]:.2f}; "
      f"mean |diff| all {np.abs(da).mean():.1f} pp vs shared {np.abs(ds).mean():.1f} pp")
for r in sorted(pair_shared, key=lambda r: r["p"])[:12]:
    ra = next(x for x in pair_all if (x["model_1"], x["model_2"], x["tag"]) == (r["model_1"], r["model_2"], r["tag"]))
    print(f"   {r['model_1']} vs {r['model_2']} {r['tag']}: shared {r['diff_pp']:+.1f} pp (q={r['q']:.2g}, "
          f"{r['only_1']} vs {r['only_2']} discordant); all errors {ra['diff_pp']:+.1f} pp (q={ra['q']:.2g})")

fig, axes = plt.subplots(1, 2, figsize=(14.5, 6.4), sharey=True)
for ax, (d, qq, ttl, shared) in zip(axes, [(da, qa, "All errors (Fisher exact)", False),
                                           (ds, qs, "Prompts both models got wrong (exact McNemar)", True)]):
    mat = d.reshape(len(PAIRS), len(TAGS)).T[order]
    qm = qq.reshape(len(PAIRS), len(TAGS)).T[order]
    im = ax.imshow(mat, cmap="RdBu_r", vmin=-30, vmax=30, aspect="auto")
    for i in range(mat.shape[0]):
        for j in range(mat.shape[1]):
            ax.text(j, i, f"{mat[i, j]:+.0f}{'*' if qm[i, j] < 0.05 else ''}", ha="center", va="center",
                    fontsize=8, color="white" if abs(mat[i, j]) > 20 else "#191919")
    labels = [f"{SHORT[a]}\nvs {SHORT[b]}" + (f"\n(n={overlap[(a, b)]})" if shared else "") for a, b in PAIRS]
    ax.set_xticks(range(len(PAIRS)), labels, fontsize=7.5)
    ax.set_yticks(range(len(O)), [nice(t) for t in O])
    ax.spines[:].set_visible(False)
    ax.set_title(ttl, loc="left", fontsize=10)
fig.colorbar(im, ax=axes, fraction=0.015, pad=0.01, label="first model − second model (pp)")
fig.suptitle(f"Pairwise tag-share differences (pp); * = BH q < 0.05 over the {len(qa)} tests in each panel",
             x=0.01, ha="left", fontsize=11)
fig.savefig(HERE / "pairwise_diff_heatmap.png", dpi=160, bbox_inches="tight")
plt.close(fig)


# ---------------------------------------------------------------- C: tags vs edit effect
def strat_diff(T, e, groups):
    """Per-model (with tag − without) mean effect, and a pooled value weighted n1*n0/(n1+n0)."""
    per, num, den = {}, 0.0, 0.0
    for g, idx in groups.items():
        Tg, eg = T[idx], e[idx]
        n1 = Tg.sum(0); n0 = len(idx) - n1
        s1 = eg @ Tg
        ok = (n1 > 0) & (n0 > 0)
        d = np.where(ok, s1 / np.maximum(n1, 1) - (eg.sum() - s1) / np.maximum(n0, 1), np.nan)
        w = np.where(ok, n1 * n0 / np.maximum(n1 + n0, 1), 0)
        per[g] = d
        num = num + np.nan_to_num(d) * w
        den = den + w
    return per, num / den


def effect_analysis(key, label, fname):
    keep = np.array([not np.isnan(r[key]) for r in recs])
    T = T_all[keep].astype(float)
    e = np.array([r[key] for r in recs])[keep]
    mods = model_arr[keep]
    conc = np.array([r["conc"] for r in recs])[keep]
    groups = {m: np.flatnonzero(mods == m) for m in MODELS}
    per, pooled = strat_diff(T, e, groups)
    boot, boot_per = np.empty((B, len(TAGS))), {m: np.empty((B, len(TAGS))) for m in MODELS}
    for b in range(B):
        pb, boot[b] = strat_diff(T, e, {m: rng.choice(idx, len(idx)) for m, idx in groups.items()})
        for m in MODELS:
            boot_per[m][b] = pb[m]
    perm, perm_per = np.empty((P, len(TAGS))), {m: np.empty((P, len(TAGS))) for m in MODELS}
    for b in range(P):
        Tp = T.copy()
        for idx in groups.values():
            Tp[idx] = T[rng.permutation(idx)]
        pp, perm[b] = strat_diff(Tp, e, groups)
        for m in MODELS:
            perm_per[m][b] = pp[m]

    def pval(obs, null):
        return (1 + (np.abs(null) >= np.abs(obs) - 1e-12).sum(0)) / (len(null) + 1)

    pv = pval(pooled, perm)
    res = [dict(tag=t, n=int(T[:, k].sum()), mean_with=float(e[T[:, k] == 1].mean()),
                mean_without=float(e[T[:, k] == 0].mean()), pooled_diff=float(pooled[k]),
                ci_lo=float(np.nanpercentile(boot[:, k], 2.5)), ci_hi=float(np.nanpercentile(boot[:, k], 97.5)),
                p=float(pv[k])) for k, t in enumerate(TAGS)]
    for r, qv in zip(res, bh(pv)):
        r["q"] = float(qv)
    res.sort(key=lambda r: -r["pooled_diff"])
    pm = []
    for m in MODELS:
        pvm = pval(per[m], perm_per[m])
        for k, t in enumerate(TAGS):
            if not np.isnan(per[m][k]):
                pm.append(dict(model=m, tag=t, n_with=int(T[groups[m], k].sum()), diff=float(per[m][k]),
                               ci_lo=float(np.nanpercentile(boot_per[m][:, k], 2.5)),
                               ci_hi=float(np.nanpercentile(boot_per[m][:, k], 97.5)), p=float(pvm[k])))
    for r, qv in zip(pm, bh([r["p"] for r in pm])):
        r["q"] = float(qv)
    write_csv(f"{fname}_by_tag.csv", res)
    write_csv(f"{fname}_by_model_tag.csv", pm)

    print(f"\nC. {label}: n = {keep.sum()}")
    for m in MODELS:
        em = e[groups[m]]
        print(f"   {m}: mean {em.mean():.3f}, median {np.median(em):.3f}, share ≥ 0.9: {(em >= 0.9).mean():.2f}")
    print("   by concreteness:", {int(c): (round(float(e[conc == c].mean()), 3), int((conc == c).sum()))
                                   for c in np.unique(conc)})
    for r in res:
        print(f"   {r['tag']:34s} n={r['n']:4d} with {r['mean_with']:.3f} without {r['mean_without']:.3f} "
              f"diff {r['pooled_diff'] * 100:+5.1f} pp [{r['ci_lo'] * 100:+.1f}, {r['ci_hi'] * 100:+.1f}] q={r['q']:.2g}")
    print(f"   per-model cells with q < 0.05: {sum(r['q'] < 0.05 for r in pm)} / {len(pm)}")
    for r in sorted(pm, key=lambda r: r["p"]):
        if r["q"] < 0.05:
            print(f"     {r['model']} {r['tag']}: {r['diff'] * 100:+.1f} pp (n={r['n_with']}, q={r['q']:.2g})")

    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(14.5, 6.6), gridspec_kw=dict(width_ratios=[1, 1.05]))
    y = np.arange(len(res))
    dd = np.array([r["pooled_diff"] for r in res]) * 100
    cl = np.array([r["ci_lo"] for r in res]) * 100; ch = np.array([r["ci_hi"] for r in res]) * 100
    sig = np.array([r["q"] < 0.05 for r in res])
    ax.axvline(0, color="#999999", lw=1)
    ax.errorbar(dd, y, xerr=[dd - cl, ch - dd], fmt="none", ecolor="#84b9f3", elinewidth=2)
    ax.scatter(dd[sig], y[sig], s=40, color="#1b64be", zorder=3, label="BH q < 0.05")
    ax.scatter(dd[~sig], y[~sig], s=40, facecolor="white", edgecolor="#1b64be", zorder=3, label="not significant")
    ax.set_yticks(y, [f"{nice(r['tag'])} (n={r['n']})" for r in res])
    ax.invert_yaxis()
    ax.set_xlabel(f"{label}: with tag − without (pp), within model, pooled")
    ax.grid(axis="x", color="#e5e5e5", lw=0.8)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, loc="lower right")
    ax.set_title("Which tags go with larger edit effects (95% bootstrap CI)", loc="left", fontsize=10)
    lut = {(r["model"], r["tag"]): r for r in pm}
    mat = np.array([[lut[(m, r["tag"])]["diff"] * 100 if (m, r["tag"]) in lut else np.nan for m in MODELS]
                    for r in res])
    qm = np.array([[lut[(m, r["tag"])]["q"] if (m, r["tag"]) in lut else 1 for m in MODELS] for r in res])
    im = ax2.imshow(mat, cmap="RdBu_r", vmin=-25, vmax=25, aspect="auto")
    for i in range(mat.shape[0]):
        for j in range(mat.shape[1]):
            if not np.isnan(mat[i, j]):
                ax2.text(j, i, f"{mat[i, j]:+.0f}{'*' if qm[i, j] < 0.05 else ''}", ha="center", va="center",
                         fontsize=8, color="white" if abs(mat[i, j]) > 17 else "#191919")
    ax2.set_xticks(range(len(MODELS)), MODELS)
    ax2.set_yticks(range(len(res)), [nice(r["tag"]) for r in res])
    ax2.spines[:].set_visible(False)
    ax2.set_title("Same, per model (pp; * = BH q < 0.05 over all cells)", loc="left", fontsize=10)
    fig.colorbar(im, ax=ax2, fraction=0.03, pad=0.01)
    fig.tight_layout()
    fig.savefig(HERE / f"{fname}.png", dpi=160)
    plt.close(fig)
    return {r["tag"]: r["pooled_diff"] for r in res}


eff = effect_analysis("edit_effect", "max key-experiment effect", "edit_effect")
cfe = effect_analysis("cf_effect", "max supported-claim effect", "cf_effect")
rel = effect_analysis("rel_effect", "max key effect / room to move", "rel_effect")
bl = effect_analysis("baseline", "baseline rate of the largest key experiment", "baseline_rate")
print(f"r across tags, absolute vs relative effect: {np.corrcoef([eff[t] for t in TAGS], [rel[t] for t in TAGS])[0, 1]:.2f}; "
      f"absolute effect vs baseline-rate difference: {np.corrcoef([eff[t] for t in TAGS], [bl[t] for t in TAGS])[0, 1]:.2f}")
print(f"\nagreement of the two effect measures across tags: r = "
      f"{np.corrcoef([eff[t] for t in TAGS], [cfe[t] for t in TAGS])[0, 1]:.2f}")
both = np.array([(r["edit_effect"], r["cf_effect"]) for r in recs if not np.isnan(r["cf_effect"])])
print(f"corr(edit_effect, cf_effect) over {len(both)} records: {np.corrcoef(both.T)[0, 1]:.2f}")
