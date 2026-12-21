"""Exp 60: how do aggregate error profiles change with model family, size, and thinking on/off?

Six WildChat runs that share the same 4,714 prompts (same conversation per prompt_id, checked via
conversation_hash): Llama 3.1 8B, Qwen3-8B, Qwen3-8B thinking, Gemma 3 27B, Qwen3.5-397B, Qwen3.5-397B thinking.
Error = tagged finding, verification score >= 8, is_mistake = true (CHIVE's Opus tags). The 6 tags that reproduce
between Opus and GLM (exp 55); statistical_or_lexical_artifact is dropped. Denominator = prompts screened for all
six runs; prompts in exp 53's sealed sample are left out for every model.

Two measures: share of a model's errors with each tag (profile), and errors with each tag per 1,000 prompts
(rate). Planned contrasts: Llama 8B vs Qwen 8B (family, same size); Qwen 8B -> 397B (size, also generation);
thinking off -> on within Qwen 8B and within Qwen 397B.

    ~/.conda/envs/vllm_env/bin/python run.py label     # exp 58's domain labeller on error prompts it hasn't seen
    ~/.conda/envs/cs159env/bin/python run.py analyse
"""
import json
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / "data" / "chive"
RAW = HERE / "raw"
EXP58 = HERE.parent / "58_domain_tag_patterns"
SAMPLE_KEY = HERE.parent / "53_blind_labelling" / "sample" / "key.json"
RUNS = {
    "Llama-3.1-8B": "llama3_1_8b_wildchat_eval",
    "Qwen3-8B": "qwen3_8b_wildchat_eval",
    "Qwen3-8B think": "qwen3_8b_wildchat_thinking_eval",
    "Gemma-3-27B": "gemma3_27b_it_wildchat_eval",
    "Qwen3.5-397B": "qwen3p5_397b_wildchat_eval",
    "Qwen3.5-397B think": "qwen3p5_397b_wildchat_thinking_eval",
}
MODELS = list(RUNS)
TAGS = ["over_anchoring", "misinterpretation", "knowledge_absence", "spurious_association",
        "memorized_retrieval", "entity_or_register_association"]
SHORT = {"over_anchoring": "over_anchoring", "misinterpretation": "misinterpretation",
         "knowledge_absence": "knowledge_absence", "spurious_association": "spurious_assoc.",
         "memorized_retrieval": "memorized_retrieval", "entity_or_register_association": "entity_or_register"}
CONTRASTS = [("family (8B)", "Qwen3-8B", "Llama-3.1-8B"),
             ("size (Qwen)", "Qwen3-8B", "Qwen3.5-397B"),
             ("thinking (8B)", "Qwen3-8B", "Qwen3-8B think"),
             ("thinking (397B)", "Qwen3.5-397B", "Qwen3.5-397B think")]
SCORE_CUTOFF = 8.0
ALL = "--all-findings" in sys.argv   # robustness: count every tagged finding, ignore Opus's is_mistake call
SUF = "_allfindings" if ALL else ""
WHAT = "tagged findings (mistakes or not)" if ALL else "errors"


def out(name):
    stem, ext = name.rsplit(".", 1)
    return f"{stem}{SUF}.{ext}"
B = 10_000
PID = re.compile(r'^\{"prompt_id": "([^"]+)"')
# exp 58's robust domain x tag cells (Opus tags; listed in its tldr), for the replication check
EXP58_CELLS = [("business_professional", "entity_or_register_association", +1),
               ("creative_roleplay", "knowledge_absence", +1),
               ("factual_qa", "knowledge_absence", +1),
               ("factual_qa", "memorized_retrieval", +1),
               ("coding", "over_anchoring", +1),
               ("factual_qa", "spurious_association", +1),
               ("translation", "over_anchoring", -1),
               ("coding", "entity_or_register_association", -1),
               ("other", "spurious_association", -1)]


def ids(path):
    out = []
    with open(path) as f:
        for l in f:
            m = PID.match(l)
            out.append(m.group(1) if m else json.loads(l)["prompt_id"])
    return out


def sample_prompts():
    return {v["prompt_id"] for v in json.loads(SAMPLE_KEY.read_text()).values()}


def load():
    S, I, V, T = {}, {}, {}, {}
    for m, run in RUNS.items():
        d = DATA / run
        s = ids(d / "screening.jsonl")
        assert len(s) == len(set(s)), f"duplicate prompt_id in {run}"
        S[m] = set(s)
        I[m] = set(ids(d / "investigations.jsonl"))
        V[m] = {}
        with open(d / "verification.jsonl") as f:
            for l in f:
                p = PID.match(l).group(1)
                V[m][p] = float(re.search(r'"score": ([0-9.]+)', l[:200]).group(1))
        T[m] = {x["prompt_id"]: x for x in map(json.loads, open(d / "mechanism_concreteness.jsonl"))}
    hashes = {m: {x["id"]: x["conversation_hash"] for x in map(json.loads, open(DATA / run / "prompts.jsonl"))}
              for m, run in RUNS.items()}
    common = set.intersection(*S.values()) - sample_prompts()
    assert all(len({hashes[m][p] for m in MODELS}) == 1 for p in common), "same prompt_id, different conversation"
    return S, I, V, T, sorted(common)


# ---------------------------------------------------------------- label domains (vllm_env)
def cmd_label():
    sys.path.insert(0, str(EXP58))
    import run as r58
    from vllm import LLM, SamplingParams
    S, I, V, T, common = load()
    cs = set(common)
    need = sorted({p for m in MODELS for p, x in T[m].items() if x["is_mistake"] and p in cs})
    have = {x["prompt_id"] for x in map(json.loads, open(r58.OUT))}
    todo_p = [p for p in need if p not in have]
    print(f"error prompts (any model) {len(need)}; labelled in exp 58 {len(need) - len(todo_p)}; to label {len(todo_p)}")
    convs = r58.conversations(set(todo_p))
    assert set(convs) == set(todo_p)
    llm = LLM(model=r58.MODEL, dtype="bfloat16", max_model_len=16384, gpu_memory_utilization=0.90,
              limit_mm_per_prompt={"image": 0}, seed=0)
    sp = SamplingParams(temperature=0.0, max_tokens=128, seed=0)
    chats = {p: [{"role": "system", "content": r58.SYSTEM},
                 {"role": "user", "content": r58.build_prompt(r58.render(convs[p][0]))}] for p in todo_p}
    res = {p: dict(prompt_id=p, n_turns=convs[p][1], source=convs[p][2], attempts=[]) for p in todo_p}
    todo = list(todo_p)
    for attempt in range(1 + r58.MAX_RETRIES):
        if not todo:
            break
        outs = llm.chat([chats[p] for p in todo], sp, use_tqdm=True)
        still = []
        for p, o in zip(todo, outs):
            text = o.outputs[0].text
            obj, err = r58.parse(text)
            res[p]["attempts"].append(dict(output=text, error=err))
            if obj is None:
                still.append(p)
                chats[p] += [{"role": "assistant", "content": text},
                             {"role": "user", "content": f"That reply could not be used ({err}). {r58.FORMAT}"}]
            else:
                res[p].update(obj)
        print(f"attempt {attempt + 1}: {len(todo)} sent, {len(todo) - len(still)} valid", flush=True)
        todo = still
    RAW.mkdir(exist_ok=True)
    with open(RAW / "domains_extra.jsonl", "w") as f:
        for p in todo_p:
            res[p]["valid"] = "domain" in res[p]
            f.write(json.dumps(res[p], ensure_ascii=False) + "\n")
    print(f"still invalid: {len(todo)}")


# ---------------------------------------------------------------- analyse (cs159env)
def cmd_analyse():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import pandas as pd
    from scipy.stats import binomtest, fisher_exact
    from statsmodels.stats.multitest import multipletests

    plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.edgecolor": "#999999", "axes.labelcolor": "#191919",
                         "xtick.color": "#666666", "ytick.color": "#666666"})
    rng = np.random.default_rng(0)
    S, I, V, T, common = load()
    N = len(common)
    pidx = {p: i for i, p in enumerate(common)}
    cs = set(common)

    # ---- funnel
    fun = []
    for m in MODELS:
        inv = I[m] & cs
        hi = {p for p in V[m] if p in inv and V[m][p] >= SCORE_CUTOFF}
        tg = set(T[m]) & cs
        assert tg <= hi, f"{m}: tagged finding below the score cutoff"
        mis = {p for p in tg if T[m][p]["is_mistake"]}
        fun.append(dict(model=m, screened=N, investigated=len(inv), score_ge_8=len(hi), tagged=len(tg),
                        is_mistake=len(mis), pct_tagged_called_mistake=len(mis) / len(tg)))
    fun = pd.DataFrame(fun).set_index("model")
    fun.to_csv(HERE / "funnel.csv")
    print(f"N = {N} prompts screened for all six (exp 53 sample prompts left out)\n" + fun.round(3).to_string())

    # ---- indicators
    E = {m: np.zeros((N, len(TAGS)), bool) for m in MODELS}
    A = {m: np.zeros(N, bool) for m in MODELS}
    for m in MODELS:
        for p, x in T[m].items():
            if p in pidx and (ALL or x["is_mistake"]):
                A[m][pidx[p]] = True
                for j, t in enumerate(TAGS):
                    E[m][pidx[p], j] = t in x["categories"]

    # ---- paired bootstrap over prompts (same resample for all six)
    cE = {m: np.empty((B, len(TAGS)), np.float32) for m in MODELS}
    cA = {m: np.empty(B, np.float32) for m in MODELS}
    for s in range(0, B, 500):
        C = rng.multinomial(N, np.full(N, 1 / N), size=min(500, B - s)).astype(np.float32)
        for m in MODELS:
            cE[m][s:s + 500] = C @ E[m].astype(np.float32)
            cA[m][s:s + 500] = C @ A[m].astype(np.float32)

    def pct(x):
        return np.nanpercentile(x, 2.5), np.nanpercentile(x, 97.5)

    prof = []
    for m in MODELS:
        nA = int(A[m].sum())
        lo, hi = pct(cA[m] / N * 1000)
        prof.append(dict(model=m, tag="ALL ERRORS", errors=nA, share=1.0, share_lo=1.0, share_hi=1.0,
                         rate=nA / N * 1000, rate_lo=lo, rate_hi=hi))
        for j, t in enumerate(TAGS):
            k = int(E[m][:, j].sum())
            slo, shi = pct(cE[m][:, j] / cA[m])
            rlo, rhi = pct(cE[m][:, j] / N * 1000)
            prof.append(dict(model=m, tag=t, errors=k, share=k / nA, share_lo=slo, share_hi=shi,
                             rate=k / N * 1000, rate_lo=rlo, rate_hi=rhi))
    prof = pd.DataFrame(prof)
    prof.to_csv(HERE / out("profiles.csv"), index=False)
    print("\n### share of each model's errors with each tag\n"
          + prof.pivot(index="model", columns="tag", values="share").reindex(MODELS)[["ALL ERRORS"] + TAGS]
          .rename(columns=SHORT).round(3).to_string())
    print("\n### errors per 1,000 prompts\n"
          + prof.pivot(index="model", columns="tag", values="rate").reindex(MODELS)[["ALL ERRORS"] + TAGS]
          .rename(columns=SHORT).round(1).to_string())

    # ---- one-vs-rest on shares (exp 51 style)
    ovr = []
    for m in MODELS:
        for j, t in enumerate(TAGS):
            a, n1 = int(E[m][:, j].sum()), int(A[m].sum())
            c = sum(int(E[o][:, j].sum()) for o in MODELS if o != m)
            n2 = sum(int(A[o].sum()) for o in MODELS if o != m)
            ovr.append(dict(model=m, tag=t, share=a / n1, share_rest=c / n2,
                            p=fisher_exact([[a, n1 - a], [c, n2 - c]])[1]))
    ovr = pd.DataFrame(ovr)
    ovr["q"] = multipletests(ovr.p, method="fdr_bh")[1]
    ovr.to_csv(HERE / out("share_one_vs_rest.csv"), index=False)
    print("\n### shares that differ from the other five models pooled (Fisher, BH q < 0.05 over 36)")
    print(ovr[ovr.q < 0.05].sort_values(["tag", "share"]).round(4).to_string(index=False))

    # ---- planned contrasts
    rows = []
    for name, a_, b_ in CONTRASTS:
        with np.errstate(divide="ignore", invalid="ignore"):
            rr_all_b = cA[b_] / cA[a_]
            x, y = A[a_], A[b_]
            n10, n01 = int((x & ~y).sum()), int((~x & y).sum())
            rr_all = y.sum() / x.sum()
            rows.append(dict(contrast=name, a=a_, b=b_, tag="ALL ERRORS", rate_a=x.sum() / N * 1000,
                             rate_b=y.sum() / N * 1000, rate_ratio=rr_all, rr_lo=pct(rr_all_b)[0], rr_hi=pct(rr_all_b)[1],
                             rel_ratio=1.0, rel_lo=np.nan, rel_hi=np.nan, share_a=1.0, share_b=1.0,
                             mcnemar_p=binomtest(n10, n10 + n01, .5).pvalue, share_p=np.nan))
            for j, t in enumerate(TAGS):
                x, y = E[a_][:, j], E[b_][:, j]
                n10, n01 = int((x & ~y).sum()), int((~x & y).sum())
                rr_b = cE[b_][:, j] / cE[a_][:, j]
                ka, kb, na, nb = int(x.sum()), int(y.sum()), int(A[a_].sum()), int(A[b_].sum())
                rows.append(dict(contrast=name, a=a_, b=b_, tag=t, rate_a=ka / N * 1000, rate_b=kb / N * 1000,
                                 rate_ratio=kb / ka, rr_lo=pct(rr_b)[0], rr_hi=pct(rr_b)[1],
                                 rel_ratio=(kb / ka) / rr_all, rel_lo=pct(rr_b / rr_all_b)[0],
                                 rel_hi=pct(rr_b / rr_all_b)[1], share_a=ka / na, share_b=kb / nb,
                                 mcnemar_p=binomtest(n10, n10 + n01, .5).pvalue,
                                 share_p=fisher_exact([[kb, nb - kb], [ka, na - ka]])[1]))
    con = pd.DataFrame(rows)
    tagrows = con.tag != "ALL ERRORS"
    con.loc[tagrows, "mcnemar_q"] = multipletests(con.loc[tagrows, "mcnemar_p"], method="fdr_bh")[1]
    con.loc[tagrows, "share_q"] = multipletests(con.loc[tagrows, "share_p"], method="fdr_bh")[1]
    con.to_csv(HERE / out("contrasts.csv"), index=False)
    print("\n### planned contrasts (b / a). rate q: McNemar + BH over 24; share q: Fisher on shares + BH over 24")
    for name, a_, b_ in CONTRASTS:
        print(f"\n{name}: {a_} -> {b_}")
        for _, r in con[con.contrast == name].iterrows():
            extra = "" if r.tag == "ALL ERRORS" else (
                f" | rel {r.rel_ratio:.2f} [{r.rel_lo:.2f}, {r.rel_hi:.2f}] | share {r.share_a:5.1%} -> {r.share_b:5.1%} "
                f"(q {r.share_q:.1e}) | rate q {r.mcnemar_q:.1e}")
            print(f"  {r.tag:32s} {r.rate_a:6.1f} -> {r.rate_b:6.1f} per 1k  RR {r.rate_ratio:.2f} "
                  f"[{r.rr_lo:.2f}, {r.rr_hi:.2f}]{extra}")

    # ---- profile distances (mean absolute share difference, pp)
    P = prof[prof.tag != "ALL ERRORS"].pivot(index="model", columns="tag", values="share").reindex(MODELS)[TAGS]
    D = pd.DataFrame([[100 * np.abs(P.loc[a] - P.loc[b]).mean() for b in MODELS] for a in MODELS],
                     index=MODELS, columns=MODELS)
    D.to_csv(HERE / out("profile_distance_pp.csv"))
    print("\n### mean absolute difference between profiles (pp)\n" + D.round(1).to_string())
    small, large = MODELS[:3], MODELS[3:]
    def avg(g1, g2):
        v = [D.loc[a, b] for a in g1 for b in g2 if a != b]
        return np.mean(v)
    print(f"within small {avg(small, small):.1f} pp, within large {avg(large, large):.1f} pp, "
          f"between {avg(small, large):.1f} pp")
    if ALL:
        rows_ = []
        for m in MODELS:
            xs = [x for p, x in T[m].items() if p in pidx]
            rows_.append({"model": m, "all": np.mean([x["is_mistake"] for x in xs]),
                          **{SHORT[t]: np.mean([x["is_mistake"] for x in xs if t in x["categories"]]) for t in TAGS}})
        km = pd.DataFrame(rows_).set_index("model")
        km.to_csv(HERE / "kept_as_mistake_by_tag.csv")
        print("\n### share of tagged findings Opus calls a mistake, by tag\n" + km.round(2).to_string())

    if ALL:
        print('\n(domain checks skipped with --all-findings)')
    else:
        # ---- domains: mix, standardised profiles, exp 58 replication
        lab = {x["prompt_id"]: x for x in map(json.loads, open(EXP58 / "raw" / "domains.jsonl"))}
        extra = RAW / "domains_extra.jsonl"
        if extra.exists():
            lab.update({x["prompt_id"]: x for x in map(json.loads, open(extra))})
        dom = np.array([lab[p]["domain"] if p in lab and lab[p].get("valid") else "" for p in common], dtype=object)
        for m in MODELS:
            assert all(dom[A[m]] != ""), f"{m}: error prompt without a domain label"
        dom[dom == "math_data"] = "other"   # exp 58's merge (< 40 errors there)
        domains = sorted(set(dom[np.any([A[m] for m in MODELS], 0)]) - {""})
        mix = pd.DataFrame({m: pd.Series(dom[A[m]]).value_counts(normalize=True) for m in MODELS}).reindex(domains).fillna(0)
        mix.to_csv(HERE / "domain_mix.csv")
        print("\n### share of each model's errors by domain\n" + mix.round(3).to_string())
        pooled = pd.Series(np.concatenate([dom[A[m]] for m in MODELS])).value_counts(normalize=True).reindex(domains)
        std = {}
        for m in MODELS:
            row = {}
            for j, t in enumerate(TAGS):
                row[t] = sum(pooled[d] * E[m][(dom == d) & A[m], j].mean() for d in domains if ((dom == d) & A[m]).sum())
            std[m] = row
        std = pd.DataFrame(std).T.reindex(MODELS)[TAGS]
        std.to_csv(HERE / "profiles_domain_standardised.csv")
        print("\n### domain-standardised shares (pooled domain mix) minus raw shares (pp)\n"
              + (100 * (std - P)).round(1).rename(columns=SHORT).to_string())

        rep = []
        for m in MODELS:
            for d, t, sgn in EXP58_CELLS:
                j = TAGS.index(t)
                ind, y, a_m = dom == d, E[m][:, j], A[m]
                a, b = int((ind & y & a_m).sum()), int((ind & ~y & a_m).sum())
                c, dd = int((~ind & y & a_m).sum()), int((~ind & ~y & a_m).sum())
                rep.append(dict(model=m, domain=d, tag=t, expected=sgn, n_domain=a + b,
                                share_domain=a / max(a + b, 1), share_rest=c / max(c + dd, 1),
                                odds_ratio=((a + .5) * (dd + .5)) / ((b + .5) * (c + .5)),
                                p=fisher_exact([[a, b], [c, dd]])[1]))
        rep = pd.DataFrame(rep)
        rep["q"] = rep.groupby("model").p.transform(lambda s: multipletests(s, method="fdr_bh")[1])
        rep["same_direction"] = np.sign(np.log(rep.odds_ratio)) == rep.expected
        rep.to_csv(HERE / "exp58_replication.csv", index=False)
        print("\n### exp 58 robust cells, per model (OR; * same direction and BH q < 0.05 within model)")
        print(rep.assign(cell=rep.domain + " / " + rep.tag.map(SHORT),
                         txt=[f"{o:.2f}{'*' if (s and q < .05) else ''}" for o, s, q in zip(rep.odds_ratio, rep.same_direction, rep.q)])
              .pivot(index="cell", columns="model", values="txt")[MODELS].to_string())

    # ---- plots
    def tidy(ax):
        ax.tick_params(length=0)
        for s_ in ax.spines.values():
            s_.set_visible(False)

    # 1. profile heatmap (share of errors) with errors per 1k as a first column
    Ps = P.to_numpy()
    fig, ax = plt.subplots(figsize=(8.6, 3.6))
    ax.imshow(Ps, cmap="Blues", vmin=0, vmax=0.6, aspect="auto")
    sig = ovr.set_index(["model", "tag"])
    for i, m in enumerate(MODELS):
        for j, t in enumerate(TAGS):
            r = sig.loc[(m, t)]
            mark = (" ▲" if r.share > r.share_rest else " ▼") if r.q < 0.05 else ""
            ax.text(j, i, f"{Ps[i, j]:.0%}{mark}", ha="center", va="center", fontsize=8.5,
                    color="white" if Ps[i, j] > 0.38 else "#191919", fontweight="bold" if mark else "normal")
    ax.set_xticks(range(len(TAGS)), [SHORT[t] for t in TAGS], rotation=25, ha="right")
    ax.set_yticks(range(len(MODELS)), [f"{m}  ({int(A[m].sum())} {'findings' if ALL else 'errors'}, {A[m].sum() / N * 1000:.0f}/1k)" for m in MODELS])
    tidy(ax)
    ax.set_title(f"Share of each model's {WHAT} with each tag (CHIVE Opus tags; tags overlap)", loc="left", fontsize=10)
    fig.text(0.01, 0.01, f"▲/▼ = higher/lower than the other five models pooled, Fisher, BH q < 0.05 over 36. "
             f"N = {N} prompts shared by all six.", fontsize=7.5, color="#666666")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(HERE / out("profile_heatmap.png"), dpi=160)
    plt.close(fig)

    # 2. contrast forest plot: rate ratios per tag, one panel per contrast
    fig, axes = plt.subplots(1, 4, figsize=(12, 3.8), sharey=True)
    ylab = ["ALL ERRORS"] + TAGS
    for ax, (name, a_, b_) in zip(axes, CONTRASTS):
        c = con[con.contrast == name].set_index("tag").reindex(ylab)
        y = np.arange(len(ylab))[::-1]
        ax.axvline(1, color="#999999", lw=1)
        ax.axvline(c.loc["ALL ERRORS", "rate_ratio"], color="#f47230", lw=1, ls="--")
        ax.errorbar(c.rate_ratio, y, xerr=[c.rate_ratio - c.rr_lo, c.rr_hi - c.rate_ratio], fmt="none",
                    ecolor="#84b9f3", elinewidth=2)
        sigm = (c.mcnemar_q < 0.05).to_numpy().copy()
        sigm[0] = c.loc["ALL ERRORS", "mcnemar_p"] < 0.05
        ax.scatter(c.rate_ratio[sigm], y[sigm], s=36, color="#1b64be", zorder=3)
        ax.scatter(c.rate_ratio[~sigm], y[~sigm], s=36, facecolor="white", edgecolor="#1b64be", zorder=3)
        ax.set_xscale("log")
        ax.set_xticks([0.25, 0.5, 1, 2], ["0.25", "0.5", "1", "2"])
        ax.xaxis.set_minor_locator(matplotlib.ticker.NullLocator())
        ax.set_xlim(0.18, 2.6)
        ax.set_title(f"{name}\n{b_} / {a_}", fontsize=9, loc="left")
        ax.grid(axis="x", color="#e5e5e5", lw=0.8)
        ax.tick_params(length=0)
    axes[0].set_yticks(np.arange(len(ylab))[::-1], ["all errors"] + [SHORT[t] for t in TAGS])
    fig.text(0.01, 0.01, f"Rate ratio of {WHAT} per 1,000 shared prompts, paired bootstrap 95% CI. Filled = McNemar "
             "BH q < 0.05 (all errors: p < 0.05). Orange dashed line = the overall error rate ratio.",
             fontsize=7.5, color="#666666")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(HERE / out("contrast_rate_ratios.png"), dpi=160)
    plt.close(fig)

    # 3. profile distances
    fig, ax = plt.subplots(figsize=(6.2, 4.6))
    ax.imshow(D.to_numpy(), cmap="Blues", vmin=0, vmax=max(8, D.to_numpy().max()), aspect="auto")
    for i in range(len(MODELS)):
        for j in range(len(MODELS)):
            v = D.iloc[i, j]
            ax.text(j, i, "" if i == j else f"{v:.1f}", ha="center", va="center", fontsize=8.5,
                    color="white" if v > 0.6 * max(8, D.to_numpy().max()) else "#191919")
    ax.set_xticks(range(len(MODELS)), MODELS, rotation=30, ha="right")
    ax.set_yticks(range(len(MODELS)), MODELS)
    tidy(ax)
    ax.set_title(f"How different two models' profiles are ({WHAT})\n(mean absolute difference in tag share, pp)",
                 loc="left", fontsize=10)
    fig.tight_layout()
    fig.savefig(HERE / out("profile_distance.png"), dpi=160)
    plt.close(fig)
    print(f"\nwrote outputs with suffix '{SUF}' (domain files only without --all-findings): funnel.csv, profiles.csv, share_one_vs_rest.csv, contrasts.csv, profile_distance_pp.csv, "
          "domain_mix.csv, profiles_domain_standardised.csv, exp58_replication.csv and 3 PNGs")


if __name__ == "__main__":
    {"label": cmd_label, "analyse": cmd_analyse}[sys.argv[1]]()
