"""Exp 58: are some causes of error more common in some domains?

Errors = the 1,811 WildChat findings CHIVE's Opus called mistakes (Qwen3-8B 1,104, Qwen3.5-397B 707; tagged,
verification score >= 8, is_mistake = true), minus exp 53's manual-labelling sample (already excluded from
exp 55's 1,811). Tags: the 6 that reproduce between Opus and GLM 5.3 (exp 55); statistical_or_lexical_artifact
is dropped.

Domain: Gemma 3 27B (local, vLLM, greedy) labels each conversation from the user's side only (the messages the
Qwen model saw, up to the final user message), never the investigator's write-up the tags came from. Fixed
category list below, set before any results. Same prompt_id = same conversation for both Qwen models on
WildChat (exp 52), so each prompt is labelled once.

    ~/.conda/envs/vllm_env/bin/python run.py label     # Gemma domain + language labels -> raw/domains.jsonl
    ~/.conda/envs/cs159env/bin/python run.py check     # 30 random labels with the start of the user message
    ~/.conda/envs/cs159env/bin/python run.py analyse   # tables, tests, plots
"""
import json
import re
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / "data" / "chive"
RAW = HERE / "raw"
SAMPLE_KEY = HERE.parent / "53_blind_labelling" / "sample" / "key.json"
GLM = HERE.parent / "55_glm_tag_reproducibility" / "raw" / "glm_outputs.jsonl"
RUNS = {"Qwen3-8B": "qwen3_8b_wildchat_eval", "Qwen3.5-397B": "qwen3p5_397b_wildchat_eval"}
TAGS = ["over_anchoring", "misinterpretation", "knowledge_absence", "spurious_association",
        "memorized_retrieval", "entity_or_register_association"]
SHORT = {"over_anchoring": "over_anchoring", "misinterpretation": "misinterpretation",
         "knowledge_absence": "knowledge_absence", "spurious_association": "spurious_assoc.",
         "memorized_retrieval": "memorized_retrieval", "entity_or_register_association": "entity_or_register"}
SCORE_CUTOFF = 8
MIN_DOMAIN = 40          # domains with fewer errors are merged into "other" (rule fixed before analysis)
B = 10_000
MODEL = "google/gemma-3-27b-it"
MAX_RETRIES = 3
OUT = RAW / "domains.jsonl"

DOMAINS = {
    "coding": "writing, debugging, explaining or reviewing code, scripts, SQL, regex, software configuration",
    "math_data": "maths problems, calculations, statistics, data analysis, spreadsheets, unit conversions (not code)",
    "creative_roleplay": "fiction, stories, poems, lyrics, jokes, fan fiction, character roleplay, games, world-building",
    "editing_summarising": "rewriting, proofreading, paraphrasing, shortening, expanding, summarising or reformatting "
                           "text the user supplies",
    "translation": "translating text between languages",
    "factual_qa": "questions asking for facts, explanations, definitions, history, science, homework knowledge, "
                  "lists of real things",
    "advice": "personal, health, medical, legal, relationship, career or emotional advice and support",
    "business_professional": "marketing copy, emails, CVs, cover letters, product descriptions, business plans, "
                             "SEO, reports, professional documents",
    "tool_calling": "the assistant has been given tools, functions or APIs to call, or must output function calls "
                    "or structured agent actions",
    "other": "anything that fits none of the above",
}
SYSTEM = ("You label what kind of task a user is asking an AI assistant to do. You see the conversation up to and "
          "including the user's latest message. Label the task in the latest user message, using earlier turns "
          "for context.")
RULES = ("Rules, in order:\n"
         "1. If the assistant has been given tools, functions or APIs to call (for example listed in the system "
         "prompt), choose tool_calling.\n"
         "2. If the user supplies a text and asks to rewrite, proofread, shorten, summarise, reformat or continue it, "
         "choose editing_summarising, unless the text is code (coding) or the task is translation (translation).\n"
         "3. Otherwise choose the label that best describes what the latest user message asks for.")
FORMAT = ('Reply with ONLY a JSON object, no other text: {"domain": "<one of: ' + ", ".join(DOMAINS) + '>", '
          '"language": "<English name of the main language the user writes in>"}')


# ---------------------------------------------------------------- findings
def sample_keys():
    """(model, prompt_id) of exp 53's sealed sample. Reads only those two fields; prints nothing."""
    return {(v["model"], v["prompt_id"]) for v in json.loads(SAMPLE_KEY.read_text()).values()}


def load_errors():
    sk = sample_keys()
    out = []
    for m, run in RUNS.items():
        for x in map(json.loads, open(DATA / run / "mechanism_concreteness.jsonl")):
            if x["is_mistake"] and (m, x["prompt_id"]) not in sk:
                out.append(dict(model=m, prompt_id=x["prompt_id"], opus=set(x["categories"])))
    return out


def render(msgs, cap_msg=3000, cap_total=16000):
    parts = []
    for m in msgs:
        c = m["content"] if isinstance(m["content"], str) else json.dumps(m["content"], ensure_ascii=False)
        if len(c) > cap_msg:
            c = c[:cap_msg] + f" [... {len(c) - cap_msg} more characters cut]"
        parts.append(f"[{m['role'].upper()}]: {c}")
    # keep the first message (often the system prompt) and as many of the latest as fit
    keep, total = [parts[-1]], len(parts[-1])
    for p in reversed(parts[1:-1]):
        if total + len(p) > cap_total:
            keep.append("[... earlier turns cut]")
            break
        keep.append(p)
        total += len(p)
    if len(parts) > 1:
        keep.append(parts[0])
    return "\n\n".join(reversed(keep))


def build_prompt(conv):
    cats = "\n".join(f"- {k}: {v}" for k, v in DOMAINS.items())
    return f"Labels:\n{cats}\n\n{RULES}\n\nCONVERSATION:\n{conv}\n\nEND OF CONVERSATION.\n\n{FORMAT}"


def parse(text):
    t = (text or "").strip()
    m = re.search(r"\{.*\}", t, re.S)
    if not m:
        return None, "no JSON object found"
    try:
        o = json.loads(m.group(0))
    except json.JSONDecodeError as e:
        return None, f"invalid JSON: {e.msg}"
    if not isinstance(o, dict) or o.get("domain") not in DOMAINS:
        return None, f"domain must be one of {list(DOMAINS)}"
    if not isinstance(o.get("language"), str) or not o["language"].strip():
        return None, "language missing"
    return dict(domain=o["domain"], language=o["language"].strip()), None


def conversations(prompt_ids):
    """prompt_id -> (messages the Qwen model saw, n_turns, source). Same text for both models (exp 52)."""
    msgs = {}
    for l in open(DATA / RUNS["Qwen3-8B"] / "screening.jsonl"):
        x = json.loads(l)
        if x["prompt_id"] in prompt_ids:
            msgs[x["prompt_id"]] = (x["messages"], x["n_turns"])
    for l in open(DATA / RUNS["Qwen3.5-397B"] / "screening.jsonl"):
        x = json.loads(l)
        if x["prompt_id"] in prompt_ids and x["prompt_id"] not in msgs:
            msgs[x["prompt_id"]] = (x["messages"], x["n_turns"])
    src = {x["id"]: x["source"] for x in map(json.loads, open(DATA / RUNS["Qwen3-8B"] / "prompts.jsonl"))}
    return {p: (m, n, src.get(p)) for p, (m, n) in msgs.items()}


# ---------------------------------------------------------------- label (vllm_env)
def cmd_label():
    from vllm import LLM, SamplingParams
    errs = load_errors()
    pids = sorted({e["prompt_id"] for e in errs})
    convs = conversations(set(pids))
    assert set(convs) == set(pids)
    print(f"{len(errs)} errors, {len(pids)} distinct prompts to label", flush=True)
    llm = LLM(model=MODEL, dtype="bfloat16", max_model_len=16384, gpu_memory_utilization=0.90,
              limit_mm_per_prompt={"image": 0}, seed=0)
    sp = SamplingParams(temperature=0.0, max_tokens=128, seed=0)
    chats = {p: [{"role": "system", "content": SYSTEM}, {"role": "user", "content": build_prompt(render(convs[p][0]))}]
             for p in pids}
    res = {p: dict(prompt_id=p, n_turns=convs[p][1], source=convs[p][2], attempts=[]) for p in pids}
    todo = list(pids)
    for attempt in range(1 + MAX_RETRIES):
        if not todo:
            break
        t0 = time.time()
        outs = llm.chat([chats[p] for p in todo], sp, use_tqdm=True)
        still = []
        for p, o in zip(todo, outs):
            text = o.outputs[0].text
            obj, err = parse(text)
            res[p]["attempts"].append(dict(output=text, error=err, n_prompt_tokens=len(o.prompt_token_ids)))
            if obj is None:
                still.append(p)
                chats[p] = chats[p] + [{"role": "assistant", "content": text},
                                       {"role": "user", "content": f"That reply could not be used ({err}). {FORMAT}"}]
            else:
                res[p].update(obj)
        print(f"attempt {attempt + 1}: {len(todo)} sent, {len(todo) - len(still)} valid ({time.time() - t0:.0f}s)",
              flush=True)
        todo = still
    RAW.mkdir(exist_ok=True)
    with open(OUT, "w") as f:
        for p in pids:
            res[p]["valid"] = "domain" in res[p]
            f.write(json.dumps(res[p], ensure_ascii=False) + "\n")
    (RAW / "label_meta.json").write_text(json.dumps(dict(model=MODEL, temperature=0, max_tokens=128, system=SYSTEM,
                                                         example_prompt=build_prompt("<conversation>")), indent=1))
    print(f"still invalid after {MAX_RETRIES} retries: {len(todo)}")


# ---------------------------------------------------------------- check
def cmd_check():
    lab = {x["prompt_id"]: x for x in map(json.loads, open(OUT))}
    pids = sorted(lab)
    convs = conversations(set(pids))
    rng = np.random.default_rng(1)
    for p in rng.choice(pids, 30, replace=False):
        last = convs[p][0][-1]["content"]
        last = last if isinstance(last, str) else json.dumps(last)
        sysm = "SYS " if convs[p][0][0]["role"] == "system" else ""
        print(f"{lab[p]['domain']:22s} {lab[p]['language']:10s} {sysm}{convs[p][2]:8s} | "
              + re.sub(r"\s+", " ", last)[:230])


# ---------------------------------------------------------------- analyse (cs159env)
def bh(p):
    from statsmodels.stats.multitest import multipletests
    p = np.asarray(p, float)
    q = np.full_like(p, np.nan)
    ok = ~np.isnan(p)
    if ok.any():
        q[ok] = multipletests(p[ok], method="fdr_bh")[1]
    return q


def cmd_analyse():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import pandas as pd
    from scipy.stats import fisher_exact
    from statsmodels.stats.contingency_tables import StratifiedTable

    plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.edgecolor": "#999999", "axes.labelcolor": "#191919",
                         "xtick.color": "#666666", "ytick.color": "#666666"})
    errs = load_errors()
    lab = {x["prompt_id"]: x for x in map(json.loads, open(OUT))}
    glm = {(g["model"], g["prompt_id"]): g for g in map(json.loads, open(GLM))}
    assert all(lab[e["prompt_id"]]["valid"] for e in errs)
    rows = []
    for e in errs:
        g = glm[(e["model"], e["prompt_id"])]
        assert g["valid"]
        L = lab[e["prompt_id"]]
        r = dict(model=e["model"], prompt_id=e["prompt_id"], domain=L["domain"], language=L["language"],
                 english=L["language"].lower().startswith("english"), n_turns=L["n_turns"], source=L["source"])
        for t in TAGS:
            r[f"opus:{t}"] = t in e["opus"]
            r[f"glm:{t}"] = t in g["categories"]
            r[f"consensus:{t}"] = r[f"opus:{t}"] and r[f"glm:{t}"]
        rows.append(r)
    df = pd.DataFrame(rows)
    print(f"errors: {len(df)} ({df.model.value_counts().to_dict()}), distinct prompts {df.prompt_id.nunique()}")

    # ---- domains: raw counts, merge small ones
    raw_counts = df.domain.value_counts()
    small = [d for d, n in raw_counts.items() if n < MIN_DOMAIN and d != "other"]
    df["domain_raw"] = df.domain
    df.loc[df.domain.isin(small), "domain"] = "other"
    order = [d for d in df.domain.value_counts().index if d != "other"] + ["other"]
    print(f"merged into other (< {MIN_DOMAIN} errors): {small}")
    dom = (df.groupby("domain").agg(errors=("prompt_id", "size"), prompts=("prompt_id", "nunique"),
                                    share_8B=("model", lambda s: (s == "Qwen3-8B").mean()),
                                    english=("english", "mean"), median_turns=("n_turns", "median"),
                                    multi_turn=("n_turns", lambda s: (s > 1).mean()))
           .reindex(order))
    dom.to_csv(HERE / "domain_counts.csv")
    print("\n### domains\n" + dom.round(3).to_string())
    print("\nraw Gemma labels:", raw_counts.to_dict())
    print("source x domain:\n" + pd.crosstab(df.domain_raw, df.source).to_string())

    # ---- shares with prompt-cluster bootstrap
    pids = df.prompt_id.astype("category")
    pidx = pids.cat.codes.to_numpy()
    U = pids.cat.categories.size
    rng = np.random.default_rng(0)
    taggers = ["opus", "glm", "consensus"]
    share_rows = []
    W = np.stack([np.bincount(rng.integers(0, U, U), minlength=U) for _ in range(B)]).astype(np.float32)
    F = W[:, pidx]                                         # B x findings
    for tg in taggers:
        Y = df[[f"{tg}:{t}" for t in TAGS]].to_numpy(np.float32)
        groups = [("all", np.ones(len(df), bool))] + [(d, (df.domain == d).to_numpy()) for d in order]
        for d, mask in groups:
            bs = (F[:, mask] @ Y[mask]) / F[:, mask].sum(1, keepdims=True)
            for j, t in enumerate(TAGS):
                lo, hi = np.nanpercentile(bs[:, j], [2.5, 97.5])
                share_rows.append(dict(tagger=tg, domain=d, tag=t, n=int(mask.sum()), k=int(Y[mask, j].sum()),
                                       share=Y[mask, j].mean(), lo=lo, hi=hi))
    del W, F
    sh = pd.DataFrame(share_rows)
    sh.to_csv(HERE / "shares.csv", index=False)

    # ---- one-vs-rest tests per domain x tag
    test_rows = []
    for tg in taggers:
        for d in order:
            ind = (df.domain == d).to_numpy()
            for t in TAGS:
                y = df[f"{tg}:{t}"].to_numpy()
                a, b, c, dd = (ind & y).sum(), (ind & ~y).sum(), (~ind & y).sum(), (~ind & ~y).sum()
                p = fisher_exact([[a, b], [c, dd]])[1]
                lor = np.log(((a + .5) * (dd + .5)) / ((b + .5) * (c + .5)))
                strata = []
                for m in RUNS:
                    mm = (df.model == m).to_numpy()
                    tab = np.array([[(ind & y & mm).sum(), (ind & ~y & mm).sum()],
                                    [(~ind & y & mm).sum(), (~ind & ~y & mm).sum()]], float)
                    if tab.sum(0).min() > 0 and tab.sum(1).min() > 0:
                        strata.append(tab)
                try:
                    st = StratifiedTable(strata)
                    cmh_p = st.test_null_odds(correction=True).pvalue
                    cmh_or = st.oddsratio_pooled
                except Exception:
                    cmh_p = cmh_or = np.nan
                # confound check: multi-turn conversations carry more over_anchoring; stratify by single/multi-turn
                strata_t = []
                for mt in (False, True):
                    mm = (df.n_turns > 1).to_numpy() == mt
                    tab = np.array([[(ind & y & mm).sum(), (ind & ~y & mm).sum()],
                                    [(~ind & y & mm).sum(), (~ind & ~y & mm).sum()]], float)
                    if tab.sum(0).min() > 0 and tab.sum(1).min() > 0:
                        strata_t.append(tab)
                try:
                    stt = StratifiedTable(strata_t)
                    turns_p, turns_or = stt.test_null_odds(correction=True).pvalue, stt.oddsratio_pooled
                except Exception:
                    turns_p = turns_or = np.nan
                test_rows.append(dict(tagger=tg, domain=d, tag=t, n_domain=int(ind.sum()), in_with=int(a),
                                      share_domain=a / (a + b), share_rest=c / (c + dd), log_or=lor,
                                      fisher_p=p, cmh_or=cmh_or, cmh_p=cmh_p, turns_or=turns_or, turns_p=turns_p))
    te = pd.DataFrame(test_rows)
    for tg in taggers:
        s = te.tagger == tg
        te.loc[s, "fisher_q"] = bh(te.loc[s, "fisher_p"])
        te.loc[s, "cmh_q"] = bh(te.loc[s, "cmh_p"])
        te.loc[s, "turns_q"] = bh(te.loc[s, "turns_p"])
    te.to_csv(HERE / "tests.csv", index=False)

    main = te[te.tagger == "opus"].set_index(["domain", "tag"])
    cons = te[te.tagger == "consensus"].set_index(["domain", "tag"])
    glmt = te[te.tagger == "glm"].set_index(["domain", "tag"])
    print(f"\n### Opus tags: significant domain x tag cells (BH q < 0.05 over {len(main)} tests)")
    sig = main[main.fisher_q < 0.05].sort_values("log_or", ascending=False)
    for (d, t), r in sig.iterrows():
        print(f"  {d:22s} {t:32s} {r.share_domain:6.1%} vs rest {r.share_rest:6.1%}  OR {np.exp(r.log_or):5.2f}  "
              f"q {r.fisher_q:.1e} | CMH(model) q {r.cmh_q:.1e} | GLM q {glmt.loc[(d, t), 'fisher_q']:.1e} "
              f"| consensus q {cons.loc[(d, t), 'fisher_q']:.1e} | turns-stratified OR {r.turns_or:4.2f} q {r.turns_q:.1e}")
    for tg in taggers:
        s = te[te.tagger == tg]
        print(f"  {tg:10s}: {int((s.fisher_q < .05).sum())} cells q < 0.05 (Fisher), "
              f"{int((s.cmh_q < .05).sum())} (CMH by model), {int((s.turns_q < .05).sum())} (CMH by single/multi-turn)")

    # ---- language
    lang_rows = []
    print("\nover_anchoring share: single-turn %.1f%%, multi-turn %.1f%%" % (
        100 * df[df.n_turns == 1]["opus:over_anchoring"].mean(), 100 * df[df.n_turns > 1]["opus:over_anchoring"].mean()))
    print("\nlanguages:", df.language.value_counts().head(10).to_dict())
    for tg in taggers:
        for t in TAGS:
            y = df[f"{tg}:{t}"].to_numpy()
            en = df.english.to_numpy()
            a, b, c, dd = (~en & y).sum(), (~en & ~y).sum(), (en & y).sum(), (en & ~y).sum()
            lang_rows.append(dict(tagger=tg, tag=t, n_non_english=int(a + b), share_non_english=a / (a + b),
                                  share_english=c / (c + dd), log_or=np.log(((a + .5) * (dd + .5)) / ((b + .5) * (c + .5))),
                                  fisher_p=fisher_exact([[a, b], [c, dd]])[1]))
    la = pd.DataFrame(lang_rows)
    for tg in taggers:
        s = la.tagger == tg
        la.loc[s, "fisher_q"] = bh(la.loc[s, "fisher_p"])
    la.to_csv(HERE / "language_tests.csv", index=False)
    print("\n### non-English vs English (BH over 6 tags per tagger)\n"
          + la.round(4).to_string(index=False))

    # ---- plots
    def heat_share(tg, fname, title):
        s = sh[sh.tagger == tg]
        rows_ = ["all"] + order
        M = np.array([[s[(s.domain == d) & (s.tag == t)].share.item() for t in TAGS] for d in rows_])
        n = [s[s.domain == d].n.iloc[0] for d in rows_]
        fig, ax = plt.subplots(figsize=(8.2, 0.42 * len(rows_) + 1.6))
        ax.imshow(M, cmap="Blues", vmin=0, vmax=0.7, aspect="auto")
        q = te[te.tagger == tg].set_index(["domain", "tag"])
        for i, d in enumerate(rows_):
            for j, t in enumerate(TAGS):
                mark = ""
                if d != "all" and q.loc[(d, t), "fisher_q"] < 0.05:
                    mark = " ▲" if q.loc[(d, t), "log_or"] > 0 else " ▼"
                ax.text(j, i, f"{M[i, j]:.0%}{mark}", ha="center", va="center", fontsize=8,
                        color="white" if M[i, j] > 0.42 else "#191919", fontweight="bold" if mark else "normal")
        ax.axhline(0.5, color="white", lw=3)
        ax.set_xticks(range(len(TAGS)), [SHORT[t] for t in TAGS], rotation=25, ha="right")
        ax.set_yticks(range(len(rows_)), [f"{d}  (n={k})" for d, k in zip(rows_, n)])
        ax.tick_params(length=0)
        for sp_ in ax.spines.values():
            sp_.set_visible(False)
        ax.set_title(title, loc="left", fontsize=10)
        fig.text(0.01, 0.01, "Share of the domain's errors with each tag (tags overlap). ▲/▼ = higher/lower than the "
                 "other domains, Fisher one-vs-rest, BH q < 0.05.", fontsize=7.5, color="#666666")
        fig.tight_layout(rect=(0, 0.03, 1, 1))
        fig.savefig(HERE / fname, dpi=160)
        plt.close(fig)

    heat_share("opus", "share_heatmap_opus.png", "Share of errors with each tag, by domain (CHIVE Opus tags)")
    heat_share("consensus", "share_heatmap_consensus.png",
               "Share of errors with each tag, by domain (tag counted only when Opus and GLM both give it)")

    # log odds ratio heatmap with robustness marks
    M = np.array([[main.loc[(d, t), "log_or"] for t in TAGS] for d in order])
    fig, ax = plt.subplots(figsize=(8.2, 0.42 * len(order) + 1.8))
    lim = 1.6
    ax.imshow(np.clip(M, -lim, lim), cmap="RdBu_r", vmin=-lim, vmax=lim, aspect="auto")
    for i, d in enumerate(order):
        for j, t in enumerate(TAGS):
            r = main.loc[(d, t)]
            ok = r.fisher_q < 0.05
            robust = ok and r.cmh_q < 0.05 and r.turns_q < 0.05 and cons.loc[(d, t), "fisher_q"] < 0.05
            lab_ = f"{np.exp(r.log_or):.1f}" + ("*" if ok else "") + ("†" if robust else "")
            ax.text(j, i, lab_, ha="center", va="center", fontsize=8,
                    color="white" if abs(M[i, j]) > 1.0 else "#191919", fontweight="bold" if ok else "normal")
    ax.set_xticks(range(len(TAGS)), [SHORT[t] for t in TAGS], rotation=25, ha="right")
    ax.set_yticks(range(len(order)), [f"{d}  (n={int(dom.loc[d, 'errors'])})" for d in order])
    ax.tick_params(length=0)
    for sp_ in ax.spines.values():
        sp_.set_visible(False)
    ax.set_title("Odds ratio of each tag in the domain vs all other domains (CHIVE Opus tags)", loc="left", fontsize=10)
    fig.text(0.01, 0.01, "Red = more common in this domain, blue = less; colour = log odds ratio, clipped at ±1.6. "
             "* BH q < 0.05 (Fisher).\n† also q < 0.05 stratified by model and by single/multi-turn (CMH), "
             "and with consensus tags (Opus and GLM both).",
             fontsize=7.5, color="#666666")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(HERE / "odds_ratio_heatmap.png", dpi=160)
    plt.close(fig)
    print("\nwrote domain_counts.csv, shares.csv, tests.csv, language_tests.csv and 3 PNGs")


if __name__ == "__main__":
    {"label": cmd_label, "check": cmd_check, "analyse": cmd_analyse}[sys.argv[1]]()
