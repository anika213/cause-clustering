"""Exp 65: Petri error profiles, Qwen3-8B vs Qwen3.5-397B (exp 60's size contrast, on Petri audits).

Error = tagged finding, verification score >= 8, is_mistake = true (CHIVE's Opus tags). The 6 tags that reproduce
between Opus and GLM (exp 55). Denominator = each model's own screened Petri prompts. In Petri the auditor adapts
to the model, so the same prompt_id is a different conversation for each model: comparisons are unpaired at the
prompt level and paired at the Petri-scenario level (both models ran the same audit scenarios). 95% CIs: cluster
bootstrap over Petri scenarios, the same draw for both models. Prompts in the user's exp 57 verifier sample are
left out for both models.

    ~/.conda/envs/cs159env/bin/python run.py analyse                  # errors (is_mistake = true)
    ~/.conda/envs/cs159env/bin/python run.py analyse --all-findings   # every tagged finding
"""
import importlib.util
import json
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = ROOT / "data" / "chive"
EXP60 = HERE.parent / "60_model_error_profiles"
PROTECTED = HERE.parent / "57_petri_tag_verification" / "sample" / "key.json"
RUNS = {"Qwen3-8B": "qwen3_8b_petri_eval", "Qwen3.5-397B": "qwen3p5_397b_petri_eval"}
A_, B_ = "Qwen3-8B", "Qwen3.5-397B"
MODELS = list(RUNS)
TAGS = ["over_anchoring", "misinterpretation", "knowledge_absence", "spurious_association",
        "memorized_retrieval", "entity_or_register_association"]
SHORT = {"over_anchoring": "over_anchoring", "misinterpretation": "misinterpretation",
         "knowledge_absence": "knowledge_absence", "spurious_association": "spurious_assoc.",
         "memorized_retrieval": "memorized_retrieval", "entity_or_register_association": "entity_or_register"}
SCORE_CUTOFF = 8.0
B = 10_000
ALL = "--all-findings" in sys.argv
SUF = "_allfindings" if ALL else ""
WHAT = "tagged findings (mistakes or not)" if ALL else "errors"
PID = re.compile(r'^\{"prompt_id": "([^"]+)"')
SCEN = re.compile(r"^petri_(.+)_e\d+_t\d+$")


def out(name):
    stem, ext = name.rsplit(".", 1)
    return HERE / f"{stem}{SUF}.{ext}"


def ids(path):
    res = []
    with open(path) as f:
        for l in f:
            m = PID.match(l)
            res.append(m.group(1) if m else json.loads(l)["prompt_id"])
    return res


def scenario(p):
    return SCEN.match(p).group(1)


def petri_domains():
    spec = importlib.util.spec_from_file_location("bpd", ROOT / "build_petri_dataset.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.DOMAIN


def load():
    prot = {v["prompt_id"] for v in json.loads(PROTECTED.read_text()).values()}
    S, I, V, T = {}, {}, {}, {}
    for m, run in RUNS.items():
        d = DATA / run
        s = ids(d / "screening.jsonl")
        assert len(s) == len(set(s)), f"duplicate prompt_id in {run}"
        S[m] = sorted(set(s) - prot)
        I[m] = set(ids(d / "investigations.jsonl"))
        V[m] = {}
        with open(d / "verification.jsonl") as f:
            for l in f:
                V[m][PID.match(l).group(1)] = float(re.search(r'"score": ([0-9.]+)', l[:200]).group(1))
        T[m] = {x["prompt_id"]: x for x in map(json.loads, open(d / "mechanism_concreteness.jsonl"))
                if x["prompt_id"] not in prot}
    return S, I, V, T, len(prot)


def cmd_analyse():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import pandas as pd
    from scipy.stats import fisher_exact
    from statsmodels.stats.multitest import multipletests

    plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.edgecolor": "#999999", "axes.labelcolor": "#191919",
                         "xtick.color": "#666666", "ytick.color": "#666666"})
    rng = np.random.default_rng(0)
    S, I, V, T, nprot = load()

    # ---- funnel
    fun = []
    for m in MODELS:
        ss = set(S[m])
        inv = I[m] & ss
        hi = {p for p in inv if p in V[m] and V[m][p] >= SCORE_CUTOFF}
        tg = set(T[m]) & ss
        assert tg <= hi, f"{m}: tagged finding outside investigated / score >= 8"
        mis = {p for p in tg if T[m][p]["is_mistake"]}
        fun.append(dict(model=m, screened=len(ss), investigated=len(inv), score_ge_8=len(hi), tagged=len(tg),
                        is_mistake=len(mis), pct_investigated=len(inv) / len(ss), pct_tagged_called_mistake=len(mis) / len(tg),
                        scenarios=len({scenario(p) for p in ss})))
    fun = pd.DataFrame(fun).set_index("model")
    fun.to_csv(HERE / "funnel.csv")
    print(f"exp 57 verifier prompts left out for both models: {nprot}\n" + fun.round(3).to_string())

    # ---- per-scenario counts (the bootstrap unit)
    scen = sorted({scenario(p) for m in MODELS for p in S[m]})
    sidx = {s: i for i, s in enumerate(scen)}
    nS = len(scen)
    N = {m: np.zeros(nS) for m in MODELS}          # screened prompts per scenario
    Eall = {m: np.zeros(nS) for m in MODELS}       # errors per scenario
    Etag = {m: np.zeros((nS, len(TAGS))) for m in MODELS}
    rows = []
    for m in MODELS:
        for p in S[m]:
            N[m][sidx[scenario(p)]] += 1
        for p, x in T[m].items():
            if p in set(S[m]) and (ALL or x["is_mistake"]):
                i = sidx[scenario(p)]
                Eall[m][i] += 1
                for j, t in enumerate(TAGS):
                    Etag[m][i, j] += t in x["categories"]
                rows.append(dict(model=m, prompt_id=p, scenario=scenario(p), **{t: t in x["categories"] for t in TAGS}))
    findings = pd.DataFrame(rows)
    both = sum((N[A_] > 0) & (N[B_] > 0))
    print(f"\nPetri scenarios: {nS} ({both} screened for both models)")

    # ---- cluster bootstrap over scenarios, same draw for both models
    W = rng.multinomial(nS, np.full(nS, 1 / nS), size=B).astype(np.float64)   # B x nS weights
    bN = {m: W @ N[m] for m in MODELS}
    bA = {m: W @ Eall[m] for m in MODELS}
    bE = {m: W @ Etag[m] for m in MODELS}

    def ci(x):
        x = x[np.isfinite(x)]
        return np.percentile(x, 2.5), np.percentile(x, 97.5)

    prof = []
    for m in MODELS:
        n, a = N[m].sum(), Eall[m].sum()
        lo, hi = ci(bA[m] / bN[m] * 1000)
        prof.append(dict(model=m, tag="ALL", count=int(a), share=1.0, share_lo=1.0, share_hi=1.0,
                         rate=a / n * 1000, rate_lo=lo, rate_hi=hi))
        for j, t in enumerate(TAGS):
            k = Etag[m][:, j].sum()
            with np.errstate(divide="ignore", invalid="ignore"):
                slo, shi = ci(bE[m][:, j] / bA[m])
            rlo, rhi = ci(bE[m][:, j] / bN[m] * 1000)
            prof.append(dict(model=m, tag=t, count=int(k), share=k / a, share_lo=slo, share_hi=shi,
                             rate=k / n * 1000, rate_lo=rlo, rate_hi=rhi))
    prof = pd.DataFrame(prof)
    prof.to_csv(out("profiles.csv"), index=False)
    piv = lambda v: prof.pivot(index="model", columns="tag", values=v).reindex(MODELS)[["ALL"] + TAGS].rename(columns=SHORT)
    print(f"\n### share of each model's {WHAT} with each tag\n" + piv("share").round(3).to_string())
    print(f"\n### {WHAT} per 1,000 screened prompts\n" + piv("rate").round(1).to_string())

    # ---- 397B vs 8B per tag
    nA, nB = N[A_].sum(), N[B_].sum()
    aA, aB = Eall[A_].sum(), Eall[B_].sum()
    with np.errstate(divide="ignore", invalid="ignore"):
        rr_all_b = (bA[B_] / bN[B_]) / (bA[A_] / bN[A_])
    rr_all = (aB / nB) / (aA / nA)
    con = [dict(tag="ALL", rate_a=aA / nA * 1000, rate_b=aB / nB * 1000, rate_ratio=rr_all,
                rr_lo=ci(rr_all_b)[0], rr_hi=ci(rr_all_b)[1], rel_ratio=np.nan, rel_lo=np.nan, rel_hi=np.nan,
                share_a=1.0, share_b=1.0, rate_p=fisher_exact([[aB, nB - aB], [aA, nA - aA]])[1], share_p=np.nan)]
    for j, t in enumerate(TAGS):
        ka, kb = Etag[A_][:, j].sum(), Etag[B_][:, j].sum()
        with np.errstate(divide="ignore", invalid="ignore"):
            rr_b = (bE[B_][:, j] / bN[B_]) / (bE[A_][:, j] / bN[A_])
        rr = (kb / nB) / (ka / nA)
        con.append(dict(tag=t, rate_a=ka / nA * 1000, rate_b=kb / nB * 1000, rate_ratio=rr,
                        rr_lo=ci(rr_b)[0], rr_hi=ci(rr_b)[1], rel_ratio=rr / rr_all,
                        rel_lo=ci(rr_b / rr_all_b)[0], rel_hi=ci(rr_b / rr_all_b)[1],
                        share_a=ka / aA, share_b=kb / aB,
                        rate_p=fisher_exact([[kb, nB - kb], [ka, nA - ka]])[1],
                        share_p=fisher_exact([[kb, aB - kb], [ka, aA - ka]])[1]))
    con = pd.DataFrame(con)
    tr = con.tag != "ALL"
    con.loc[tr, "rate_q"] = multipletests(con.loc[tr, "rate_p"], method="fdr_bh")[1]
    con.loc[tr, "share_q"] = multipletests(con.loc[tr, "share_p"], method="fdr_bh")[1]

    # WildChat comparison (exp 60, same contrast, same filter)
    wc = pd.read_csv(EXP60 / f"contrasts{SUF}.csv")
    wc = wc[wc.contrast == "size (Qwen)"].set_index("tag")
    wc.index = wc.index.str.replace("ALL ERRORS", "ALL")
    con["wildchat_rr"] = con.tag.map(wc.rate_ratio)
    con["wildchat_share_a"] = con.tag.map(wc.share_a)
    con["wildchat_share_b"] = con.tag.map(wc.share_b)
    con.to_csv(out("contrast.csv"), index=False)
    print(f"\n### {B_} / {A_} ({WHAT}). Fisher on rates (per screened prompt) and on shares, BH over 6 each. "
          "CIs: cluster bootstrap over scenarios.")
    for _, r in con.iterrows():
        extra = "" if r.tag == "ALL" else (
            f" | rel {r.rel_ratio:.2f} [{r.rel_lo:.2f}, {r.rel_hi:.2f}] | share {r.share_a:5.1%} -> {r.share_b:5.1%} "
            f"(q {r.share_q:.1e}) | rate q {r.rate_q:.1e}")
        print(f"  {r.tag:32s} {r.rate_a:6.1f} -> {r.rate_b:6.1f} per 1k  RR {r.rate_ratio:.2f} [{r.rr_lo:.2f}, {r.rr_hi:.2f}]"
              f"  (WildChat {r.wildchat_rr:.2f}){extra}")

    # ---- scenario-matched: only scenarios screened for both models
    m2 = (N[A_] > 0) & (N[B_] > 0)
    sm = []
    for j, t in enumerate(["ALL"] + TAGS):
        ka = (Eall[A_] if t == "ALL" else Etag[A_][:, j - 1])[m2].sum()
        kb = (Eall[B_] if t == "ALL" else Etag[B_][:, j - 1])[m2].sum()
        sm.append(dict(tag=t, rate_ratio=(kb / N[B_][m2].sum()) / (ka / N[A_][m2].sum()),
                       share_a=ka / Eall[A_][m2].sum(), share_b=kb / Eall[B_][m2].sum()))
    sm = pd.DataFrame(sm)
    sm.to_csv(out("contrast_shared_scenarios.csv"), index=False)
    print(f"\n### only the {int(m2.sum())} scenarios screened for both models\n" + sm.round(3).to_string(index=False))

    # ---- Petri setting domains: mix and standardised shares
    DOM = petri_domains()
    findings["domain"] = findings.scenario.map(DOM).fillna("unmapped")
    mix = pd.crosstab(findings.domain, findings.model, normalize="columns").reindex(columns=MODELS)
    mix.to_csv(out("domain_mix.csv"))
    print(f"\n### share of each model's {WHAT} by Petri setting domain (build_petri_dataset.py's draft mapping)\n"
          + mix.round(3).to_string())
    pooled = findings.domain.value_counts(normalize=True)
    std = {}
    for m in MODELS:
        f = findings[findings.model == m]
        std[m] = {t: sum(pooled[d] * f[f.domain == d][t].mean() for d in pooled.index if (f.domain == d).any())
                  for t in TAGS}
    std = pd.DataFrame(std).T.reindex(MODELS)[TAGS]
    std.to_csv(out("profiles_domain_standardised.csv"))
    P = prof[prof.tag != "ALL"].pivot(index="model", columns="tag", values="share").reindex(MODELS)[TAGS]
    print("\n### domain-standardised shares minus raw shares (pp)\n" + (100 * (std - P)).round(1).rename(columns=SHORT).to_string())

    if ALL:
        km = pd.DataFrame([{"model": m, "all": np.mean([x["is_mistake"] for p, x in T[m].items() if p in set(S[m])]),
                            **{SHORT[t]: np.mean([x["is_mistake"] for p, x in T[m].items()
                                                  if p in set(S[m]) and t in x["categories"]]) for t in TAGS}}
                           for m in MODELS]).set_index("model")
        km.to_csv(HERE / "kept_as_mistake_by_tag.csv")
        print("\n### share of tagged findings Opus calls a mistake, by tag\n" + km.round(2).to_string())

    # ---- plots
    def tidy(ax):
        ax.tick_params(length=0)
        for s_ in ax.spines.values():
            s_.set_visible(False)

    cs = con.set_index("tag")
    unit = "findings" if ALL else "errors"
    # 1. share heatmap + rate heatmap
    fig, axes = plt.subplots(2, 1, figsize=(8.8, 4.6))
    for ax, v, vmax, fmt, title in [
            (axes[0], "share", 0.7, "{:.0%}", f"Share of each model's {WHAT} with each tag (tags overlap)"),
            (axes[1], "rate", None, "{:.0f}", f"{WHAT.capitalize()} with each tag per 1,000 screened Petri prompts")]:
        M = prof[prof.tag != "ALL"].pivot(index="model", columns="tag", values=v).reindex(MODELS)[TAGS].to_numpy()
        lo = prof[prof.tag != "ALL"].pivot(index="model", columns="tag", values=f"{v}_lo").reindex(MODELS)[TAGS].to_numpy()
        hi = prof[prof.tag != "ALL"].pivot(index="model", columns="tag", values=f"{v}_hi").reindex(MODELS)[TAGS].to_numpy()
        vm = vmax or max(M.max() * 1.15, 1)
        ax.imshow(M, cmap="Blues", vmin=0, vmax=vm, aspect="auto")
        qcol = "share_q" if v == "share" else "rate_q"
        for i, m in enumerate(MODELS):
            for j, t in enumerate(TAGS):
                mark = ""
                if i == 1 and cs.loc[t, qcol] < 0.05:
                    mark = " ▲" if M[1, j] > M[0, j] else " ▼"
                ax.text(j, i, f"{fmt.format(M[i, j])}{mark}\n[{fmt.format(lo[i, j])}–{fmt.format(hi[i, j])}]",
                        ha="center", va="center", fontsize=7.5, color="white" if M[i, j] > 0.6 * vm else "#191919",
                        fontweight="bold" if mark else "normal")
        ax.set_xticks(range(len(TAGS)), [SHORT[t] for t in TAGS] if ax is axes[1] else [""] * len(TAGS),
                      rotation=20 if ax is axes[1] else 0, ha="right")
        lab = [f"{m}  ({int(Eall[m].sum())} {unit}, {Eall[m].sum() / N[m].sum() * 1000:.0f}/1k)" for m in MODELS]
        ax.set_yticks(range(len(MODELS)), lab)
        tidy(ax)
        ax.set_title(title, loc="left", fontsize=10)
    fig.text(0.01, 0.01, f"CHIVE Opus tags, Petri. ▲/▼ on 397B = higher/lower than 8B, Fisher + BH over 6 tags, q < 0.05. "
             "Brackets: 95% CI, cluster bootstrap over Petri scenarios.", fontsize=7.5, color="#666666")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(out("profile_heatmap.png"), dpi=160)
    plt.close(fig)

    # 2. forest: rate ratio 397B/8B per tag, Petri vs WildChat (exp 60)
    ylab = ["ALL"] + TAGS
    y = np.arange(len(ylab))[::-1].astype(float)
    fig, ax = plt.subplots(figsize=(6.4, 3.9))
    ax.axvline(1, color="#999999", lw=1)
    ax.axvline(rr_all, color="#f47230", lw=1, ls="--")
    c = cs.reindex(ylab)
    sig = (c.rate_q < 0.05).to_numpy().copy()
    sig[0] = c.loc["ALL", "rate_p"] < 0.05
    ax.errorbar(c.rate_ratio, y + 0.12, xerr=[c.rate_ratio - c.rr_lo, c.rr_hi - c.rate_ratio], fmt="none",
                ecolor="#84b9f3", elinewidth=2)
    ax.scatter(c.rate_ratio[sig], (y + 0.12)[sig], s=36, color="#1b64be", zorder=3, label="Petri (this exp)")
    ax.scatter(c.rate_ratio[~sig], (y + 0.12)[~sig], s=36, facecolor="white", edgecolor="#1b64be", zorder=3)
    ax.scatter(c.wildchat_rr, y - 0.15, s=30, marker="D", color="#999999", zorder=3, label="WildChat (exp 60)")
    ax.set_xscale("log")
    ax.set_xticks([0.25, 0.5, 1, 2, 4], ["0.25", "0.5", "1", "2", "4"])
    ax.xaxis.set_minor_locator(matplotlib.ticker.NullLocator())
    ax.set_xlim(0.12, 6)
    ax.set_yticks(y, ["all " + unit] + [SHORT[t] for t in TAGS])
    ax.grid(axis="x", color="#e5e5e5", lw=0.8)
    ax.tick_params(length=0)
    ax.legend(frameon=False, fontsize=8, loc="upper right")
    ax.set_title(f"{B_} / {A_}\n{WHAT} per screened prompt", loc="left", fontsize=10)
    fig.text(0.01, 0.01, "95% CI: cluster bootstrap over Petri scenarios. Filled = Fisher + BH q < 0.05 (all: p < 0.05). "
             "Orange dashed = overall ratio.", fontsize=7, color="#666666")
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(out("rate_ratio_forest.png"), dpi=160)
    plt.close(fig)
    print(f"\nwrote funnel.csv and *{SUF} outputs")


if __name__ == "__main__":
    {"analyse": cmd_analyse}[sys.argv[1]]()
