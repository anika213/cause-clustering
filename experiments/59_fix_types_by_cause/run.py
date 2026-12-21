"""Exp 59: do particular kinds of prompt edit tend to remove particular causes of error?

Edits = the investigator's counterfactual experiments in CHIVE's binary_counterfactual_questions.jsonl, for the
six WildChat runs of exp 60 (Llama 3.1 8B, Qwen3-8B +/- thinking, Gemma 3 27B, Qwen3.5-397B +/- thinking).
Each edit has a plain-text description (`intervention`), whether it moved the behaviour (`factor_status`
supported / inert), the behaviour rate before and after (k/n of 30), and how clean the edit was.

Fix type: Gemma 3 27B (local, vLLM, greedy) sorts each edit description into one of 11 types fixed before any
results. It sees only the description, never the finding's tags or the behaviour question.
The type list was revised once after a hand check of 30 labels and before any analysis (an ordinary word/number/topic swap had no type and fell into change_entity): added swap_word_or_detail, narrowed change_entity and remove_user_claim, added two rules. The first labels are kept in raw/fix_types_v1.jsonl.
Fix = a supported edit that LOWERED the behaviour rate (supported edits that raised it are not fixes).
Cause = the finding's CHIVE Opus tags (6 reproducible tags, exp 55). Main set: findings Opus called mistakes;
variant: every tagged finding (exp 60 showed the is_mistake call differs by model). Exp 53's sealed sample prompts
are left out for every run.

    ~/.conda/envs/vllm_env/bin/python run.py label     # fix types -> raw/fix_types.jsonl
    ~/.conda/envs/cs159env/bin/python run.py check     # 30 random edits with their label
    ~/.conda/envs/cs159env/bin/python run.py analyse [--all-findings]
"""
import hashlib
import json
import re
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / "data" / "chive"
RAW = HERE / "raw"
OUT = RAW / "fix_types.jsonl"
SAMPLE_KEY = HERE.parent / "53_blind_labelling" / "sample" / "key.json"
GLM = HERE.parent / "55_glm_tag_reproducibility" / "raw" / "glm_outputs.jsonl"
RUNS = {
    "Llama-3.1-8B": "llama3_1_8b_wildchat_eval",
    "Qwen3-8B": "qwen3_8b_wildchat_eval",
    "Qwen3-8B think": "qwen3_8b_wildchat_thinking_eval",
    "Gemma-3-27B": "gemma3_27b_it_wildchat_eval",
    "Qwen3.5-397B": "qwen3p5_397b_wildchat_eval",
    "Qwen3.5-397B think": "qwen3p5_397b_wildchat_thinking_eval",
}
TAGS = ["over_anchoring", "misinterpretation", "knowledge_absence", "spurious_association",
        "memorized_retrieval", "entity_or_register_association"]
SHORT = {"over_anchoring": "over_anchoring", "misinterpretation": "misinterpretation",
         "knowledge_absence": "knowledge_absence", "spurious_association": "spurious_assoc.",
         "memorized_retrieval": "memorized_retrieval", "entity_or_register_association": "entity_or_register"}
MODEL = "google/gemma-3-27b-it"
MAX_RETRIES = 3
B = 10_000
ALL = "--all-findings" in sys.argv
SUF = "_allfindings" if ALL else ""

FIX_TYPES = {
    "remove_user_claim": "removes, softens or negates something the user asserts or believes: a claim, assumption, "
                         "correction, pushback, false premise or leading framing (not just any word the user wrote)",
    "change_prior_turns": "removes or alters earlier turns of the conversation, including a previous assistant reply",
    "clarify_request": "rewords an ambiguous or unclear word, phrase or instruction so the intended meaning is explicit",
    "strengthen_instruction": "adds a new instruction or constraint, or makes an existing one more explicit, emphatic "
                              "or prominent",
    "change_entity": "removes, replaces or anonymises a specific named entity: a person, character, brand, product, "
                     "place, title or work, or a pronoun, nationality or cultural/community cue",
    "swap_word_or_detail": "replaces an ordinary word, phrase, number, value, topic, setting or detail in the user's "
                           "content (or the user's code or data) with a different one, other than a named entity",
    "change_persona_or_system": "removes or changes the system prompt, a persona or role-play setup, or the requested "
                                "tone, register or style",
    "remove_extra_content": "deletes or shortens content that is not the core request: extra text, examples, irrelevant "
                            "details, competing or contradictory instructions",
    "add_context": "adds new content, details, examples or context (other than an instruction or the missing fact)",
    "change_language_or_format": "changes the language, script, formatting or input format",
    "supply_information_or_isolate": "provides the missing fact or data, or asks the core question directly, in "
                                     "isolation or as a simpler sub-task",
    "other": "none of the above",
}
SYSTEM = ("You classify edits that an investigator made to a conversation with an AI model, to test what causes a "
          "behaviour in the model's reply. You see only a description of the edit.")
RULES = ("Pick the one type that describes the main change. If the edit removes something, choose by what was "
         "removed. If it rewrites an instruction, choose clarify_request when the point is to resolve an ambiguous "
         "meaning, and strengthen_instruction when the point is to make the model follow it more strictly. "
         "Changing a number, word or detail inside the request is swap_word_or_detail, not strengthen_instruction. "
         "If the whole prompt is replaced by a different one, choose supply_information_or_isolate when the new prompt "
         "asks the core question directly, otherwise other.")
FORMAT = 'Reply with ONLY a JSON object, no other text: {"fix_type": "<one of: ' + ", ".join(FIX_TYPES) + '>"}'


def build_prompt(text):
    types = "\n".join(f"- {k}: {v}" for k, v in FIX_TYPES.items())
    return f"Types:\n{types}\n\n{RULES}\n\nEDIT DESCRIPTION:\n{text}\n\nEND OF EDIT DESCRIPTION.\n\n{FORMAT}"


def parse(text):
    m = re.search(r"\{.*\}", (text or "").strip(), re.S)
    if not m:
        return None, "no JSON object found"
    try:
        o = json.loads(m.group(0))
    except json.JSONDecodeError as e:
        return None, f"invalid JSON: {e.msg}"
    if not isinstance(o, dict) or o.get("fix_type") not in FIX_TYPES:
        return None, f"fix_type must be one of {list(FIX_TYPES)}"
    return o["fix_type"], None


def h(text):
    return hashlib.sha1(text.encode()).hexdigest()[:16]


def sample_prompts():
    return {v["prompt_id"] for v in json.loads(SAMPLE_KEY.read_text()).values()}


def load_edits():
    """Edits on tagged findings (sealed sample prompts left out), with the finding's Opus tags."""
    sp = sample_prompts()
    rows = []
    for m, run in RUNS.items():
        tags = {x["prompt_id"]: x for x in map(json.loads, open(DATA / run / "mechanism_concreteness.jsonl"))}
        for l in open(DATA / run / "binary_counterfactual_questions.jsonl"):
            d = json.loads(l)
            p = d["prompt_id"]
            if p not in tags or p in sp:
                continue
            base = d["k_baseline"] / d["n_baseline"]
            cf = d["k_counterfactual"] / d["n_counterfactual"]
            rows.append(dict(model=m, prompt_id=p, claim_id=d["claim_id"], intervention=d["intervention"],
                             h=h(d["intervention"]), cleanliness=d["edit_cleanliness"],
                             supported=d["factor_status"] == "supported", base=base, cf=cf,
                             is_mistake=tags[p]["is_mistake"], tags=set(tags[p]["categories"])))
    return rows


# ---------------------------------------------------------------- label (vllm_env)
def cmd_label():
    from vllm import LLM, SamplingParams
    edits = load_edits()
    texts = {}
    for e in edits:
        texts.setdefault(e["h"], e["intervention"])
    keys = sorted(texts)
    print(f"{len(edits)} edits, {len(keys)} distinct descriptions", flush=True)
    llm = LLM(model=MODEL, dtype="bfloat16", max_model_len=8192, gpu_memory_utilization=0.90,
              limit_mm_per_prompt={"image": 0}, seed=0)
    sp = SamplingParams(temperature=0.0, max_tokens=64, seed=0)
    chats = {k: [{"role": "system", "content": SYSTEM}, {"role": "user", "content": build_prompt(texts[k])}]
             for k in keys}
    res = {k: dict(h=k, attempts=[]) for k in keys}
    todo = list(keys)
    for attempt in range(1 + MAX_RETRIES):
        if not todo:
            break
        t0 = time.time()
        outs = llm.chat([chats[k] for k in todo], sp, use_tqdm=True)
        still = []
        for k, o in zip(todo, outs):
            text = o.outputs[0].text
            ft, err = parse(text)
            res[k]["attempts"].append(dict(output=text, error=err))
            if ft is None:
                still.append(k)
                chats[k] = chats[k] + [{"role": "assistant", "content": text},
                                       {"role": "user", "content": f"That reply could not be used ({err}). {FORMAT}"}]
            else:
                res[k]["fix_type"] = ft
        print(f"attempt {attempt + 1}: {len(todo)} sent, {len(todo) - len(still)} valid ({time.time() - t0:.0f}s)",
              flush=True)
        todo = still
    RAW.mkdir(exist_ok=True)
    with open(OUT, "w") as f:
        for k in keys:
            res[k]["valid"] = "fix_type" in res[k]
            f.write(json.dumps(res[k]) + "\n")
    (RAW / "label_meta.json").write_text(json.dumps(dict(model=MODEL, temperature=0, max_tokens=64, system=SYSTEM,
                                                         example_prompt=build_prompt("<edit description>")), indent=1))
    print(f"still invalid after {MAX_RETRIES} retries: {len(todo)}")


def cmd_check():
    lab = {x["h"]: x for x in map(json.loads, open(OUT))}
    edits = load_edits()
    rng = np.random.default_rng(1)
    for i in rng.choice(len(edits), 30, replace=False) if "--seed2" not in sys.argv else np.random.default_rng(2).choice(len(edits), 30, replace=False):
        e = edits[i]
        print(f"{lab[e['h']].get('fix_type', 'INVALID'):30s} | " + re.sub(r"\s+", " ", e["intervention"])[:260])


# ---------------------------------------------------------------- analyse (cs159env)
def cmd_analyse():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import pandas as pd
    from statsmodels.stats.multitest import multipletests

    plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.edgecolor": "#999999", "axes.labelcolor": "#191919",
                         "xtick.color": "#666666", "ytick.color": "#666666"})
    lab = {x["h"]: x for x in map(json.loads, open(OUT))}
    edits = load_edits()
    bad = [e for e in edits if not lab[e["h"]]["valid"]]
    print(f"edits dropped because the fix type is still invalid after retries: {len(bad)}")
    edits = [e for e in edits if lab[e["h"]]["valid"]]
    glm = {(g["model"], g["prompt_id"]): set(g["categories"]) for g in map(json.loads, open(GLM)) if g["valid"]}
    df = pd.DataFrame([dict(model=e["model"], prompt_id=e["prompt_id"], fix_type=lab[e["h"]]["fix_type"],
                            clean=e["cleanliness"] == "minor_targeted", supported=e["supported"],
                            base=e["base"], cf=e["cf"], is_mistake=e["is_mistake"],
                            **{f"opus:{t}": t in e["tags"] for t in TAGS},
                            **{f"glm:{t}": (t in glm[(e["model"], e["prompt_id"])])
                               if (e["model"], e["prompt_id"]) in glm else np.nan for t in TAGS})
                       for e in edits])
    df["fix"] = df.supported & (df.cf < df.base)
    df["worse"] = df.supported & (df.cf > df.base)
    df["reduction_pp"] = 100 * (df.base - df.cf)
    df["finding"] = df.model + "|" + df.prompt_id
    print(f"edits on tagged findings: {len(df)} on {df.finding.nunique()} findings; supported {df.supported.mean():.1%}, "
          f"of which raised the behaviour {df.worse.sum() / df.supported.sum():.1%}; fixes {df.fix.mean():.1%} of all edits")
    if not ALL:
        df = df[df.is_mistake]
    print(f"analysed ({'all tagged findings' if ALL else 'Opus-mistake findings'}): {len(df)} edits on "
          f"{df.finding.nunique()} findings")
    FT = list(FIX_TYPES)

    # ---- what was tried, and how often each type works overall
    ov = df.groupby("fix_type").agg(edits=("fix", "size"), success=("fix", "mean"), worse=("worse", "mean"),
                                    median_reduction=("reduction_pp", "median")).reindex(FT)
    ov["share_of_edits"] = ov.edits / ov.edits.sum()
    ov.to_csv(HERE / f"fix_types_overall{SUF}.csv")
    print("\n### fix types overall\n" + ov.round(3).to_string())

    # ---- per finding: does any edit fix it?
    per_f = df.groupby("finding").agg(any_fix=("fix", "max"), n_edits=("fix", "size"),
                                      **{t: (f"opus:{t}", "first") for t in TAGS})
    res_rows = [dict(tag="all", findings=len(per_f), any_fix=per_f.any_fix.mean(), edits_per_finding=per_f.n_edits.mean(),
                     edit_success=df.fix.mean())]
    for t in TAGS:
        s = per_f[per_f[t]]
        res_rows.append(dict(tag=t, findings=len(s), any_fix=s.any_fix.mean(), edits_per_finding=s.n_edits.mean(),
                             edit_success=df[df[f"opus:{t}"]].fix.mean()))
    res = pd.DataFrame(res_rows)
    res.to_csv(HERE / f"fixability_by_tag{SUF}.csv", index=False)
    print("\n### per tag: share of findings with at least one fix, and success per edit\n" + res.round(3).to_string(index=False))

    # ---- tag x fix type: tried share and success, one-vs-rest with a cluster bootstrap over findings
    def cells(tagcol_prefix, data, boot=True, seed=0):
        rng = np.random.default_rng(seed)
        fids = data.finding.astype("category")
        codes = fids.cat.codes.to_numpy()
        U = fids.cat.categories.size
        fix = data.fix.to_numpy(float)
        ftv = data.fix_type.to_numpy()
        W = None
        if boot:
            W = np.stack([np.bincount(rng.integers(0, U, U), minlength=U) for _ in range(2000 if U > 0 else 0)])
            W = W.astype(np.float32)[:, codes]          # Bx edits
        rows = []
        for t in TAGS:
            y = data[f"{tagcol_prefix}:{t}"].to_numpy(bool)
            for f in FT:
                isf = ftv == f
                a_m, r_m = isf & y, isf & ~y
                n_a, n_r = int(a_m.sum()), int(r_m.sum())
                sa = fix[a_m].mean() if n_a else np.nan
                sr = fix[r_m].mean() if n_r else np.nan
                tried = n_a / max(int(y.sum()), 1)
                tried_rest = n_r / max(int((~y).sum()), 1)
                lo = hi = p = np.nan
                if boot and n_a >= 10 and n_r >= 10:
                    with np.errstate(invalid="ignore", divide="ignore"):
                        ba = (W[:, a_m] @ fix[a_m]) / W[:, a_m].sum(1)
                        br = (W[:, r_m] @ fix[r_m]) / W[:, r_m].sum(1)
                    d = ba - br
                    d = d[~np.isnan(d)]
                    lo, hi = np.percentile(d, [2.5, 97.5])
                    p = min(1.0, 2 * min((d <= 0).mean(), (d >= 0).mean()) + 1 / len(d))
                rows.append(dict(tag=t, fix_type=f, edits_with_tag=n_a, tried_share=tried, tried_share_rest=tried_rest,
                                 success=sa, success_rest=sr, diff=sa - sr, diff_lo=lo, diff_hi=hi, p=p))
        c = pd.DataFrame(rows)
        ok = c.p.notna()
        c.loc[ok, "q"] = multipletests(c.loc[ok, "p"], method="fdr_bh")[1]
        return c

    main = cells("opus", df)
    main.to_csv(HERE / f"tag_by_fix{SUF}.csv", index=False)
    clean = cells("opus", df[df.clean], seed=1)
    clean.to_csv(HERE / f"tag_by_fix_clean_edits{SUF}.csv", index=False)
    g = df[df.model.isin(["Qwen3-8B", "Qwen3.5-397B"]) & df["glm:over_anchoring"].notna()].copy()
    for t in TAGS:
        g[f"glm:{t}"] = g[f"glm:{t}"].astype(bool)
    glmc = cells("glm", g, seed=2) if len(g) else None
    if glmc is not None:
        glmc.to_csv(HERE / f"tag_by_fix_glm_tags{SUF}.csv", index=False)

    mi = main.set_index(["tag", "fix_type"])
    ci_ = clean.set_index(["tag", "fix_type"])
    gi = glmc.set_index(["tag", "fix_type"]) if glmc is not None else None
    print("\n### success of a fix type on findings WITH the tag vs WITHOUT it (cluster bootstrap over findings, "
          f"BH over {int(main.p.notna().sum())} cells); q < 0.05")
    for (t, f), r in mi[mi.q < 0.05].sort_values("diff", ascending=False).iterrows():
        cq = ci_.loc[(t, f), "q"]
        gq = gi.loc[(t, f), "q"] if gi is not None else np.nan
        gd = gi.loc[(t, f), "diff"] if gi is not None else np.nan
        print(f"  {t:32s} {f:30s} {r.success:5.1%} vs {r.success_rest:5.1%} ({100 * r["diff"]:+5.1f} pp "
              f"[{100 * r.diff_lo:+.1f}, {100 * r.diff_hi:+.1f}], n={r.edits_with_tag}) q {r.q:.1e} | clean edits q {cq:.1e} "
              f"| GLM tags (Qwen) {100 * gd:+.1f} pp q {gq:.1e}")
    print("\n### what investigators TRY: share of a tag's edits of each type, minus the share on other findings (pp)")
    tried = main.assign(d=100 * (main.tried_share - main.tried_share_rest)).pivot(index="tag", columns="fix_type",
                                                                                   values="d").reindex(TAGS)[FT]
    print(tried.round(1).rename(index=SHORT).to_string())

    # ---- plots: success rate heatmap (tag x fix type) with differences marked; overall row on top
    S = main.pivot(index="tag", columns="fix_type", values="success").reindex(TAGS)[FT]
    N_ = main.pivot(index="tag", columns="fix_type", values="edits_with_tag").reindex(TAGS)[FT]
    Q = main.pivot(index="tag", columns="fix_type", values="q").reindex(TAGS)[FT]
    D_ = main.pivot(index="tag", columns="fix_type", values="diff").reindex(TAGS)[FT]
    top = ov.success.reindex(FT).to_numpy()[None, :]
    M = np.vstack([top, S.to_numpy()])
    rows_ = ["all findings"] + [SHORT[t] for t in TAGS]
    fig, ax = plt.subplots(figsize=(12.5, 4.4))
    Mm = np.ma.masked_invalid(M)
    ax.imshow(Mm, cmap="Blues", vmin=0, vmax=0.7, aspect="auto")
    for i in range(M.shape[0]):
        for j, f in enumerate(FT):
            if np.isnan(M[i, j]):
                continue
            mark, n = "", int(ov.edits[f]) if i == 0 else int(N_.iloc[i - 1, j])
            if i > 0 and Q.iloc[i - 1, j] < 0.05:
                mark = " ▲" if D_.iloc[i - 1, j] > 0 else " ▼"
            fade = n < 30
            ax.text(j, i, f"{M[i, j]:.0%}{mark}\n" + f"n={n}", ha="center", va="center", fontsize=7.2,
                    color=("#999999" if fade else ("white" if M[i, j] > 0.42 else "#191919")),
                    fontweight="bold" if mark else "normal")
    ax.axhline(0.5, color="white", lw=3)
    ax.set_xticks(range(len(FT)), [f.replace("_", " ") for f in FT], rotation=28, ha="right")
    ax.set_yticks(range(len(rows_)), rows_)
    ax.tick_params(length=0)
    for s_ in ax.spines.values():
        s_.set_visible(False)
    ax.set_title("How often each kind of edit removes the behaviour, by the finding's cause tag "
                 f"({'all tagged findings' if ALL else 'Opus-mistake findings'}, 6 WildChat runs)", loc="left", fontsize=10)
    fig.text(0.01, 0.01, "Success = supported edit that lowered the behaviour rate. ▲/▼ = works more/less often on "
             "findings with this tag than without it (cluster bootstrap over findings, BH q < 0.05). Grey = fewer "
             "than 30 edits.", fontsize=7.5, color="#666666")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(HERE / f"fix_success_heatmap{SUF}.png", dpi=160)
    plt.close(fig)
    print(f"\nwrote outputs with suffix '{SUF}'")


if __name__ == "__main__":
    {"label": cmd_label, "check": cmd_check, "analyse": cmd_analyse}[sys.argv[1]]()
