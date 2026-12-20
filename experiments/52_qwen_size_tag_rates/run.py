"""Exp 52: which CHIVE-flagged, verified error causes become less common per prompt
from Qwen3-8B to Qwen3.5-397B (WildChat eval runs only; Petri is held back).

Error = tagged investigation (mechanism_concreteness.jsonl) with verification score >= 8
and is_mistake = true. Denominator = prompts screened for both models (incl. no-error ones).
Rates per 1,000 prompts; paired bootstrap over prompts; exact McNemar per tag with BH.
"""
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import binomtest
from statsmodels.stats.multitest import multipletests

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / "data" / "chive"
RUNS = {"Qwen3-8B": "qwen3_8b_wildchat_eval", "Qwen3.5-397B": "qwen3p5_397b_wildchat_eval"}
SMALL, LARGE = list(RUNS)
SCORE_CUTOFF = 8.0
MAIN = ["over_anchoring", "misinterpretation", "entity_or_register_association", "spurious_association"]
FLAT = (0.8, 1.25)
B = 10_000
rng = np.random.default_rng(0)

plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": "#999999", "axes.labelcolor": "#191919",
                     "xtick.color": "#666666", "ytick.color": "#666666"})


def jl(run, name):
    with open(DATA / run / f"{name}.jsonl") as f:
        return [json.loads(l) for l in f]


# ---------------------------------------------------------------- load + Step 1 funnel
scr, inv, ver, tag = {}, {}, {}, {}
for m, run in RUNS.items():
    scr[m] = {x["prompt_id"]: json.dumps(x["messages"], ensure_ascii=False, sort_keys=True) for x in jl(run, "screening")}
    inv[m] = {x["prompt_id"] for x in jl(run, "investigations")}
    ver[m] = {x["prompt_id"]: x["score"] for x in jl(run, "verification")}
    tag[m] = {x["prompt_id"]: x for x in jl(run, "mechanism_concreteness")}
    assert len(scr[m]) == sum(1 for _ in open(DATA / run / "screening.jsonl")), "duplicate prompt_id"

common = sorted(set(scr[SMALL]) & set(scr[LARGE]))
assert all(scr[SMALL][p] == scr[LARGE][p] for p in common), "same prompt_id, different conversation"
N = len(common)
pidx = {p: i for i, p in enumerate(common)}

funnel = []
for m in RUNS:
    i_ = set(inv[m]) & set(common)
    v_ = set(ver[m]) & i_
    hi = {p for p in v_ if ver[m][p] >= SCORE_CUTOFF}
    t_ = set(tag[m]) & set(common)
    assert t_ <= hi, "tagged investigation below the score cutoff"
    e_ = {p for p in t_ if tag[m][p]["is_mistake"]}
    funnel.append(dict(model=m, screened=N, investigated=len(i_), verified=len(v_), score_ge_8=len(hi),
                       tagged=len(t_), is_mistake=len(e_)))
funnel = pd.DataFrame(funnel)
funnel.to_csv(HERE / "funnel.csv", index=False)
print(f"N = {N} prompts screened for both models\n{funnel.to_string(index=False)}")

# ---------------------------------------------------------------- per-prompt indicator matrices
TAGS_ERR = sorted({t for m in RUNS for p, x in tag[m].items() if p in pidx and x["is_mistake"] for t in x["categories"]})
TAGS = MAIN + [t for t in TAGS_ERR if t not in MAIN]
SECONDARY = TAGS[len(MAIN):]


def indicators(require_mistake):
    E = {m: np.zeros((N, len(TAGS)), bool) for m in RUNS}
    A = {m: np.zeros(N, bool) for m in RUNS}
    for m in RUNS:
        for p, x in tag[m].items():
            if p not in pidx or (require_mistake and not x["is_mistake"]):
                continue
            A[m][pidx[p]] = True
            for t in x["categories"]:
                if t in TAGS:
                    E[m][pidx[p], TAGS.index(t)] = True
    return E, A


E, A = indicators(True)       # main definition
E_t, A_t = indicators(False)  # context only: tagged findings regardless of is_mistake


# ---------------------------------------------------------------- bootstrap
def bootstrap(E, A):
    """Paired bootstrap over prompts: returns per-resample counts (B x T) and overall counts (B,)."""
    cs = {m: np.empty((B, len(TAGS))) for m in RUNS}
    ca = {m: np.empty(B) for m in RUNS}
    chunk = 500
    for s in range(0, B, chunk):
        C = rng.multinomial(N, np.full(N, 1 / N), size=min(chunk, B - s)).astype(np.float32)  # same prompts for both
        for m in RUNS:
            cs[m][s:s + chunk] = C @ E[m].astype(np.float32)
            ca[m][s:s + chunk] = C @ A[m].astype(np.float32)
    return cs, ca


def ci(x, lo=2.5, hi=97.5):
    x = np.where(np.isnan(x), np.inf, x)  # 0/0 resamples count as undefined (high)
    return (np.percentile(x, lo, method="inverted_cdf"),  # no interpolation, so inf bounds stay inf
            np.percentile(x, hi, method="inverted_cdf"))


def analyse(E, A, label):
    cs, ca = bootstrap(E, A)
    rows = []
    k = {m: E[m].sum(0) for m in RUNS}
    ka = {m: int(A[m].sum()) for m in RUNS}
    with np.errstate(divide="ignore", invalid="ignore"):
        rr_all_b = ca[LARGE] / ca[SMALL]
        rr_all = ka[LARGE] / ka[SMALL]
        x, y = A[SMALL], A[LARGE]
        n10, n01 = int((x & ~y).sum()), int((~x & y).sum())
        overall = dict(tag="ALL ERRORS", family="overall", n_small=ka[SMALL], n_large=ka[LARGE],
                       rate_small=ka[SMALL] / N * 1000, rate_large=ka[LARGE] / N * 1000,
                       rate_small_lo=ci(ca[SMALL] / N * 1000)[0], rate_small_hi=ci(ca[SMALL] / N * 1000)[1],
                       rate_large_lo=ci(ca[LARGE] / N * 1000)[0], rate_large_hi=ci(ca[LARGE] / N * 1000)[1],
                       rate_ratio=rr_all, rr_lo=ci(rr_all_b)[0], rr_hi=ci(rr_all_b)[1],
                       rel_ratio=1.0, rel_lo=np.nan, rel_hi=np.nan, only_small=n10, only_large=n01,
                       p=binomtest(n10, n10 + n01, 0.5).pvalue)
        for j, t in enumerate(TAGS):
            rs, rl = cs[SMALL][:, j], cs[LARGE][:, j]
            rr_b = rl / rs
            rel_b = rr_b / rr_all_b
            x, y = E[SMALL][:, j], E[LARGE][:, j]
            n10, n01 = int((x & ~y).sum()), int((~x & y).sum())
            rr = k[LARGE][j] / k[SMALL][j] if k[SMALL][j] else np.inf
            rows.append(dict(tag=t, family="main" if t in MAIN else "secondary",
                             n_small=int(k[SMALL][j]), n_large=int(k[LARGE][j]),
                             rate_small=k[SMALL][j] / N * 1000, rate_large=k[LARGE][j] / N * 1000,
                             rate_small_lo=np.percentile(rs / N * 1000, 2.5), rate_small_hi=np.percentile(rs / N * 1000, 97.5),
                             rate_large_lo=np.percentile(rl / N * 1000, 2.5), rate_large_hi=np.percentile(rl / N * 1000, 97.5),
                             rate_ratio=rr, rr_lo=ci(rr_b)[0], rr_hi=ci(rr_b)[1],
                             rel_ratio=rr / rr_all, rel_lo=ci(rel_b)[0], rel_hi=ci(rel_b)[1],
                             only_small=n10, only_large=n01,
                             p=binomtest(n10, n10 + n01, 0.5).pvalue if n10 + n01 else 1.0))
    df = pd.DataFrame(rows)
    df["q"] = np.nan
    for fam in ("main", "secondary"):
        msk = df.family == fam
        df.loc[msk, "q"] = multipletests(df.loc[msk, "p"], method="fdr_bh")[1]

    def verdict(r):
        if r.rr_hi < 1 and r.q < 0.05:
            return "falls"
        if r.rr_lo > 1 and r.q < 0.05:
            return "rises"
        if FLAT[0] <= r.rr_lo and r.rr_hi <= FLAT[1]:
            return "flat"
        return "too uncertain"

    def rel_verdict(r):
        if r.rel_hi < 1:
            return "falls more than errors overall"
        if r.rel_lo > 1:
            return "falls less than errors overall"
        return "not distinguishable from overall"

    df["verdict"] = df.apply(verdict, axis=1)
    df["relative_verdict"] = df.apply(rel_verdict, axis=1)
    df = pd.concat([pd.DataFrame([overall]), df], ignore_index=True)
    df.insert(0, "definition", label)
    return df


res = analyse(E, A, "error (score>=8, is_mistake)")
ctx = analyse(E_t, A_t, "context: tagged finding, any is_mistake")
out = pd.concat([res, ctx], ignore_index=True)
out.to_csv(HERE / "rates.csv", index=False, float_format="%.4g")

pd.set_option("display.width", 250)
cols = ["tag", "n_small", "n_large", "rate_small", "rate_large", "rate_ratio", "rr_lo", "rr_hi",
        "rel_ratio", "rel_lo", "rel_hi", "only_small", "only_large", "p", "q", "verdict", "relative_verdict"]
for d in (res, ctx):
    print(f"\n### {d.definition[0]}")
    print(d[cols].round(3).to_string(index=False))

# ---------------------------------------------------------------- plots
OVERALL = res.iloc[0]
R = res.iloc[1:].reset_index(drop=True)
order = MAIN + list(R[R.family == "secondary"].sort_values("rate_small", ascending=False).tag)
R = R.set_index("tag").loc[order].reset_index()


def nice(t):
    return t.replace("_", " ")


# heatmap: models x tags (+ all errors), errors per 1,000 prompts with CIs
cols_h = ["ALL ERRORS"] + order
H = pd.concat([res.iloc[[0]], R]).set_index("tag").loc[cols_h]
mat = np.vstack([H.rate_small.values, H.rate_large.values])
fig, ax = plt.subplots(figsize=(17, 3.6))
vmax = float(np.nanmax(mat[:, 1:]))
disp = mat.copy()
disp[:, 0] = np.nan  # overall column drawn separately (different scale)
im = ax.imshow(disp, cmap="Blues", vmin=0, vmax=vmax, aspect="auto")
ax.add_patch(plt.Rectangle((-0.5, -0.5), 1, 2, color="#cce3fd"))
for i, (pre) in enumerate(["small", "large"]):
    for j, t in enumerate(cols_h):
        v, lo, hi = H.loc[t, f"rate_{pre}"], H.loc[t, f"rate_{pre}_lo"], H.loc[t, f"rate_{pre}_hi"]
        dark = j > 0 and v > 0.55 * vmax
        ax.text(j, i, f"{v:.1f}\n[{lo:.1f}–{hi:.1f}]", ha="center", va="center", fontsize=7.5,
                color="white" if dark else "#191919", fontweight="bold" if j == 0 else "normal")
ax.axvline(0.5, color="white", lw=4)
ax.axvline(len(MAIN) + 0.5, color="white", lw=4)
ax.set_xticks(range(len(cols_h)), ["all errors"] + [nice(t) for t in order], rotation=35, ha="right")
ax.set_yticks([0, 1], [SMALL, LARGE])
ax.spines[:].set_visible(False)
ax.set_title(f"Errors CHIVE flagged and verified, per 1,000 screened prompts (N = {N}), 95% paired bootstrap CI. "
             "First column: any error (own colour scale); next 4: main tags; rest: secondary", loc="left", fontsize=10)
fig.colorbar(im, ax=ax, fraction=0.015, pad=0.01, label="per 1,000 prompts")
fig.tight_layout()
fig.savefig(HERE / "rate_heatmap.png", dpi=160)
plt.close(fig)


def forest(D, overall, fname, title):
    fig, ax = plt.subplots(figsize=(9, 0.42 * len(D) + 1.8))
    y = np.arange(len(D)) + np.where(D.family == "secondary", 0.8, 0)
    ax.axvspan(overall.rr_lo, overall.rr_hi, color="#e5e5e5", zorder=0)
    ax.axvline(overall.rate_ratio, color="#666666", lw=1.2, ls="--",
               label=f"all errors {overall.rate_ratio:.2f} [{overall.rr_lo:.2f}, {overall.rr_hi:.2f}]")
    ax.axvline(1, color="#191919", lw=1)
    XMIN, XMAX = 0.05, 8
    for k, r in D.reset_index(drop=True).iterrows():
        lo, hi = max(r.rr_lo, XMIN), min(r.rr_hi, XMAX)
        col = {"falls": "#1b64be", "rises": "#ec4647", "flat": "#00b894"}.get(r.verdict, "#84b9f3")
        ax.plot([lo, hi], [y[k]] * 2, color=col, lw=2)
        if r.rr_hi > XMAX:
            ax.annotate("", (XMAX, y[k]), (XMAX * 0.8, y[k]), arrowprops=dict(arrowstyle="->", color=col))
        filled = r.verdict in ("falls", "rises", "flat")
        if np.isfinite(r.rate_ratio) and r.rate_ratio > 0:
            ax.scatter(min(r.rate_ratio, XMAX), y[k], s=45, zorder=3, color=col if filled else "white", edgecolor=col)
        ax.text(XMAX * 1.15, y[k], f"{r.rate_ratio:.2f} [{r.rr_lo:.2f}, {r.rr_hi:.2f}]  {r.verdict}"
                f"  ({r.n_small}→{r.n_large})", va="center", fontsize=8, color="#191919")
    ax.set_xscale("log")
    ax.set_xlim(XMIN, XMAX)
    ax.set_xticks([0.1, 0.25, 0.5, 1, 2, 4], ["0.1", "0.25", "0.5", "1", "2", "4"])
    ax.set_yticks(y, [nice(t) for t in D.tag])
    ax.invert_yaxis()
    ax.set_xlabel(f"rate ratio, {LARGE} / {SMALL} (log scale)")
    ax.set_title(title, loc="left", fontsize=10)
    ax.legend(frameon=False, loc="lower left", fontsize=8)
    ax.grid(axis="x", color="#eeeeee", lw=0.8)
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(HERE / fname, dpi=160, bbox_inches="tight")
    plt.close(fig)


forest(R, OVERALL, "rate_ratio_forest.png",
       "Errors CHIVE flagged and verified: 397B / 8B rate ratio per tag, 95% paired bootstrap CI\n"
       "filled = falls / rises (CI excludes 1 and BH q < 0.05) or flat (CI within 0.8–1.25); "
       "top 4 = main tags; (n 8B → n 397B)")
C = ctx.iloc[1:].set_index("tag").loc[order].reset_index()
forest(C, ctx.iloc[0], "rate_ratio_forest_context_any_is_mistake.png",
       "CONTEXT ONLY, not the error definition: tagged findings with score ≥ 8 regardless of is_mistake\n"
       "397B / 8B rate ratio per tag, 95% paired bootstrap CI")
print("\nwrote funnel.csv, rates.csv, rate_heatmap.png, rate_ratio_forest.png, rate_ratio_forest_context_any_is_mistake.png")
