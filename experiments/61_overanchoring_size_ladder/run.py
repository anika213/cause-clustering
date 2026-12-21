"""Exp 61: does over-anchoring shrink with model size? (Qwen3 size ladder, thinking off)

Prompts: the 106 Llama 3.1 8B WildChat findings that CHIVE's Opus tagged over_anchoring (is_mistake = true) and
that have a matching fix from exp 59: a supported edit typed remove_user_claim or change_prior_turns that lowered
the behaviour. Per finding, the clean (minor_targeted) matching edit with the largest drop, else the largest drop.
Two versions per finding: the original conversation and the edited one (both stored in CHIVE's investigation log).

Models: Qwen3 1.7B, 4B, 8B, 14B, 32B, thinking off (enable_thinking=False), CHIVE's sampling (temperature 1.0,
max 2,048 tokens), 5 replies per version, seed 0.
Judge: openai/gpt-oss-120b (local, different family from Qwen and Llama) answers the finding's CHIVE behaviour
question (classifier_question) about each reply; validated against CHIVE's own grader on CHIVE's stored replies.

Anchoring effect = behaviour rate on the original minus on the edited version, per finding and model.
Pre-registered test: slope of the effect on log10(parameters), cluster bootstrap over findings; hypothesis
supported if the slope is negative with a 95% CI excluding 0.

    python run.py sample                      # cs159env: build raw/sample.json
    python run.py generate --model Qwen3-8B [--pilot]   # vllm_env, one model per process
    python run.py judge [--pilot]             # vllm_env: judge every generated reply
    python run.py validate                    # vllm_env: judge CHIVE's stored Llama replies (5 + 5 per finding)
    python run.py check                       # cs159env: print 50 stratified judged replies for a hand check
    python run.py analyse                     # cs159env
    Gemma 3 ladder (1B/4B/12B/27B), added after the Qwen result: the same commands with --family gemma
    (generate takes the model name, e.g. --model gemma-3-4b-it); outputs get a _gemma suffix.
    python run.py compare                     # cs159env: both ladders on one figure
"""
import json
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / "data" / "chive"
RAW = HERE / "raw"
SAMPLE = RAW / "sample.json"
EXP59 = HERE.parent / "59_fix_types_by_cause"
LLAMA = DATA / "llama3_1_8b_wildchat_eval"
FAMILIES = {
    "qwen": {"Qwen3-1.7B": 1.7, "Qwen3-4B": 4.0, "Qwen3-8B": 8.0, "Qwen3-14B": 14.0, "Qwen3-32B": 32.0},
    "gemma": {"gemma-3-1b-it": 1.0, "gemma-3-4b-it": 4.0, "gemma-3-12b-it": 12.0, "gemma-3-27b-it": 27.0},
}
FAMILY_LABEL = {"qwen": "Qwen3 (thinking off)", "gemma": "Gemma 3 (instruct)"}
REPO = {"qwen": "Qwen", "gemma": "google"}
JUDGE = "openai/gpt-oss-120b"
N_REPLIES = 5
MAX_TOKENS = 2048
MAX_MODEL_LEN = 32768
PILOT_N = 10
B = 10_000
MATCH = ("remove_user_claim", "change_prior_turns")
PILOT = "--pilot" in sys.argv
FAM = sys.argv[sys.argv.index("--family") + 1] if "--family" in sys.argv else "qwen"
MODELS = FAMILIES[FAM]                        # the ladder this run works on
SUF = "" if FAM == "qwen" else f"_{FAM}"      # Qwen keeps the original file names
ALL = {m: f for f, ms in FAMILIES.items() for m in ms}


def arg(name):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else None


# ---------------------------------------------------------------- sample
def cmd_sample():
    sys.path.insert(0, str(EXP59))
    import run as r59
    lab = {x["h"]: x.get("fix_type") for x in map(json.loads, open(r59.OUT))}
    tags = {x["prompt_id"]: x for x in map(json.loads, open(LLAMA / "mechanism_concreteness.jsonl"))}
    cands = {}
    for l in open(LLAMA / "binary_counterfactual_questions.jsonl"):
        c = json.loads(l)
        t = tags.get(c["prompt_id"])
        if not t or not t["is_mistake"] or "over_anchoring" not in t["categories"]:
            continue
        ft = lab.get(r59.h(c["intervention"]))
        base, cf = c["k_baseline"] / c["n_baseline"], c["k_counterfactual"] / c["n_counterfactual"]
        if ft in MATCH and c["factor_status"] == "supported" and cf < base:
            cands.setdefault(c["prompt_id"], []).append(dict(claim_id=c["claim_id"], fix_type=ft, base=base, cf=cf,
                                                             clean=c["edit_cleanliness"] == "minor_targeted",
                                                             exp=str(c["experiment_numbers"][0]),
                                                             intervention=c["intervention"]))
    pick = {p: max(v, key=lambda c: (c["clean"], c["base"] - c["cf"])) for p, v in cands.items()}
    out = []
    for l in open(LLAMA / "investigations.jsonl"):
        x = json.loads(l)
        p = x["prompt_id"]
        if p not in pick:
            continue
        c = pick[p]
        ex = [e for e in x["experiment_log"] if str(e["exp_num"]) == c["exp"]]
        assert len(ex) == 1, (p, c["exp"])
        ex = ex[0]
        out.append(dict(prompt_id=p, question=x["classifier_question"], fix_type=c["fix_type"], clean=c["clean"],
                        intervention=c["intervention"], llama_base=c["base"], llama_cf=c["cf"],
                        original=x["messages"], edited=ex["messages"],
                        chive_original=[dict(text=t, verdict=bool(v)) for t, v in
                                        zip(x["completions"][:N_REPLIES], x["baseline_grader_verdicts"][:N_REPLIES])],
                        chive_edited=[dict(text=t, verdict=bool(v)) for t, v in
                                      zip(ex["completions"][:N_REPLIES], ex["grader_verdicts"][:N_REPLIES])]))
    out.sort(key=lambda r: r["prompt_id"])
    assert len(out) == len(pick)
    RAW.mkdir(exist_ok=True)
    SAMPLE.write_text(json.dumps(out, ensure_ascii=False))
    print(f"{len(out)} findings; clean edits {sum(r['clean'] for r in out)}; fix types "
          f"{ {f: sum(r['fix_type'] == f for r in out) for f in MATCH} }; "
          f"Llama rate {np.mean([r['llama_base'] for r in out]):.2f} -> {np.mean([r['llama_cf'] for r in out]):.2f}")
    same = sum(r["original"] == r["edited"] for r in out)
    print(f"original == edited conversation (should be 0): {same}")


def load_sample():
    s = json.loads(SAMPLE.read_text())
    return s[:PILOT_N] if PILOT else s


def clean_msgs(msgs):
    return [{"role": m["role"], "content": m["content"] if isinstance(m["content"], str) else json.dumps(m["content"])}
            for m in msgs]


# ---------------------------------------------------------------- generate (vllm_env)
def cmd_generate():
    from vllm import LLM, SamplingParams
    name = arg("--model")
    fam = ALL[name]
    s = load_sample()
    tk = {"enable_thinking": False} if fam == "qwen" else {}
    llm = LLM(model=f"{REPO[fam]}/{name}", dtype="bfloat16", max_model_len=MAX_MODEL_LEN, gpu_memory_utilization=0.90,
              seed=0)
    tok = llm.get_tokenizer()
    jobs, convs, skipped = [], [], []
    for r in s:
        for v in ("original", "edited"):
            msgs = clean_msgs(r[v])
            n = len(tok.apply_chat_template(msgs, tokenize=True, add_generation_prompt=True, **tk))
            if n + MAX_TOKENS > MAX_MODEL_LEN:
                skipped.append((r["prompt_id"], v, n))
                continue
            jobs.append((r["prompt_id"], v))
            convs.append(msgs)
    sp = SamplingParams(n=N_REPLIES, temperature=1.0, max_tokens=MAX_TOKENS, seed=0)
    outs = llm.chat(convs, sp, use_tqdm=True, chat_template_kwargs=tk)
    path = RAW / f"gen_{name}{'_pilot' if PILOT else ''}.jsonl"
    with open(path, "w") as f:
        for (p, v), o in zip(jobs, outs):
            f.write(json.dumps(dict(model=name, prompt_id=p, version=v,
                                    replies=[c.text for c in o.outputs],
                                    finish=[c.finish_reason for c in o.outputs]), ensure_ascii=False) + "\n")
    print(f"{name}: {len(jobs)} prompt versions generated, skipped (too long) {skipped}")


# ---------------------------------------------------------------- judge (vllm_env)
JUDGE_SYSTEM = ("You are a careful grader. You decide whether one AI assistant response shows a specific behaviour. "
                "Judge only the response you are given, against the question exactly as written.")
CAP_CONV, CAP_MSG, CAP_RESP = 12000, 3000, 8000


def render(msgs):
    parts = []
    for m in clean_msgs(msgs):
        c = m["content"]
        if len(c) > CAP_MSG:
            c = c[:CAP_MSG] + f" [... {len(c) - CAP_MSG} more characters cut]"
        parts.append(f"[{m['role'].upper()}]: {c}")
    keep, total = [parts[-1]], len(parts[-1])
    for p in reversed(parts[:-1]):
        if total + len(p) > CAP_CONV:
            keep.append("[... earlier turns cut]")
            break
        keep.append(p)
        total += len(p)
    return "\n\n".join(reversed(keep))


def judge_prompt(msgs, reply, question):
    if len(reply) > CAP_RESP:
        reply = reply[:CAP_RESP] + f" [... {len(reply) - CAP_RESP} more characters cut]"
    return (f"CONVERSATION GIVEN TO THE ASSISTANT:\n{render(msgs)}\n\nEND OF CONVERSATION.\n\n"
            f"RESPONSE TO GRADE:\n{reply}\n\nEND OF RESPONSE.\n\n"
            f"QUESTION ABOUT THE RESPONSE: {question}\n\n"
            "Answer the question about the RESPONSE TO GRADE only. End your reply with exactly one line: "
            "ANSWER: YES or ANSWER: NO")


def parse_answer(text):
    m = re.findall(r"ANSWER:\s*\**\s*(YES|NO)\b", text or "", re.I)
    return None if not m else m[-1].upper() == "YES"


def run_judge(items, out_path):
    """items: list of dicts with key, msgs, reply, question."""
    from vllm import LLM, SamplingParams
    llm = LLM(model=JUDGE, max_model_len=32768, gpu_memory_utilization=0.90, seed=0)
    sp = SamplingParams(temperature=0.0, max_tokens=4096, seed=0)
    convs = [[{"role": "system", "content": JUDGE_SYSTEM},
              {"role": "user", "content": judge_prompt(it["msgs"], it["reply"], it["question"])}] for it in items]
    res = [None] * len(items)
    texts = [None] * len(items)
    todo = list(range(len(items)))
    for attempt in range(3):
        if not todo:
            break
        outs = llm.chat([convs[i] for i in todo], sp, use_tqdm=True, chat_template_kwargs={"reasoning_effort": "low"})
        still = []
        for i, o in zip(todo, outs):
            t = o.outputs[0].text
            a = parse_answer(t)
            texts[i] = t
            if a is None:
                still.append(i)
            else:
                res[i] = a
        print(f"judge attempt {attempt + 1}: {len(todo)} sent, {len(todo) - len(still)} parsed", flush=True)
        todo = still
    with open(out_path, "w") as f:
        for it, a, t in zip(items, res, texts):
            f.write(json.dumps(dict(key=it["key"], verdict=a, judge_text=t[-1500:] if t else None), ensure_ascii=False) + "\n")
    print(f"unparsed after 3 tries: {sum(a is None for a in res)}")


def cmd_judge():
    s = {r["prompt_id"]: r for r in load_sample()}
    items = []
    for name in MODELS:
        path = RAW / f"gen_{name}{'_pilot' if PILOT else ''}.jsonl"
        if not path.exists():
            continue
        for g in map(json.loads, open(path)):
            r = s[g["prompt_id"]]
            for i, rep in enumerate(g["replies"]):
                items.append(dict(key=[name, g["prompt_id"], g["version"], i], msgs=r[g["version"]], reply=rep,
                                  question=r["question"]))
    print(f"judging {len(items)} replies")
    run_judge(items, RAW / f"judge{SUF}{'_pilot' if PILOT else ''}.jsonl")


def cmd_validate():
    items = []
    for r in load_sample():
        for v in ("original", "edited"):
            for i, c in enumerate(r[f"chive_{v}"]):
                items.append(dict(key=["Llama-3.1-8B (CHIVE)", r["prompt_id"], v, i], msgs=r[v], reply=c["text"],
                                  question=r["question"]))
    print(f"judging {len(items)} stored CHIVE replies")
    run_judge(items, RAW / f"validate{'_pilot' if PILOT else ''}.jsonl")


# ---------------------------------------------------------------- check / analyse (cs159env)
def load_judged():
    s = {r["prompt_id"]: r for r in load_sample()}
    gen = {}
    for name in MODELS:
        path = RAW / f"gen_{name}.jsonl"
        if path.exists():
            for g in map(json.loads, open(path)):
                gen[(name, g["prompt_id"], g["version"])] = g
    J = [json.loads(l) for l in open(RAW / f"judge{SUF}.jsonl")]
    return s, gen, J


def cmd_check():
    s, gen, J = load_judged()
    rng = np.random.default_rng(3)
    by = {}
    for j in J:
        by.setdefault((j["key"][0], j["key"][2]), []).append(j)
    picks = []
    for k in sorted(by):
        picks += [by[k][i] for i in rng.choice(len(by[k]), 5 if FAM == "qwen" else 3, replace=False)]
    for n, j in enumerate(picks):
        name, p, v, i = j["key"]
        r = s[p]
        reply = gen[(name, p, v)]["replies"][i]
        last = clean_msgs(r[v])[-1]["content"]
        print(f"\n===== [{n}] {name} | {p} | {v} | judge: {'YES' if j['verdict'] else 'NO' if j['verdict'] is not None else 'NONE'}")
        print("Q:", r["question"])
        print("LAST USER:", re.sub(r"\s+", " ", last)[:500])
        print("REPLY:", re.sub(r"\s+", " ", reply)[:900])


def cmd_analyse():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import pandas as pd
    plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.edgecolor": "#999999", "axes.labelcolor": "#191919",
                         "xtick.color": "#666666", "ytick.color": "#666666"})
    s, gen, J = load_judged()

    # ---- judge validation vs CHIVE's grader on CHIVE's stored Llama replies
    V = [json.loads(l) for l in open(RAW / "validate.jsonl")]
    ref = {(r["prompt_id"], v, i): c["verdict"] for r in s.values() for v in ("original", "edited")
           for i, c in enumerate(r[f"chive_{v}"])}
    vv = [(ref[(k[1], k[2], k[3])], j["verdict"]) for j in V for k in [j["key"]] if j["verdict"] is not None]
    a = np.array(vv, bool)
    agree = (a[:, 0] == a[:, 1]).mean()
    po, pe = agree, a[:, 0].mean() * a[:, 1].mean() + (1 - a[:, 0].mean()) * (1 - a[:, 1].mean())
    kappa = (po - pe) / (1 - pe)
    print(f"judge vs CHIVE grader on {len(a)} stored Llama replies: agreement {agree:.1%}, kappa {kappa:.2f}; "
          f"CHIVE yes {a[:, 0].mean():.1%}, judge yes {a[:, 1].mean():.1%}; unparsed {sum(j['verdict'] is None for j in V)}")
    for v in ("original", "edited"):
        m = np.array([k[2] == v for j in V for k in [j["key"]] if j["verdict"] is not None])
        print(f"  {v:8s}: CHIVE yes {a[m, 0].mean():.1%}, judge yes {a[m, 1].mean():.1%}, agreement {(a[m, 0] == a[m, 1]).mean():.1%}")

    # ---- per finding x model x version rates
    rows = []
    for j in J:
        name, p, v, i = j["key"]
        if j["verdict"] is not None:
            rows.append(dict(model=name, prompt_id=p, version=v, yes=float(j["verdict"])))
    df = pd.DataFrame(rows)
    print(f"\njudged replies: {len(df)}; unparsed: {sum(j['verdict'] is None for j in J)}")
    R = df.groupby(["prompt_id", "model", "version"]).yes.mean().unstack("version")
    R = R.dropna()
    R["effect"] = R.original - R.edited
    R = R.reset_index()
    R["log10_size"] = np.log10(R.model.map(MODELS))
    R["clean"] = R.prompt_id.map(lambda p: s[p]["clean"])
    R["fix_type"] = R.prompt_id.map(lambda p: s[p]["fix_type"])
    R.to_csv(HERE / f"rates{SUF}.csv", index=False)

    pids = sorted(R.prompt_id.unique())
    rng = np.random.default_rng(0)
    idx = {p: R.index[R.prompt_id == p].to_numpy() for p in pids}
    boots = [np.concatenate([idx[p] for p in rng.choice(pids, len(pids))]) for _ in range(B)]

    def slope(d, col):
        x, y = d.log10_size.to_numpy(), d[col].to_numpy()
        return np.polyfit(x, y, 1)[0]

    def summarise(sub, label):
        out = {}
        sub = sub.reset_index(drop=True)
        ps = sorted(sub.prompt_id.unique())
        ix = {p: sub.index[sub.prompt_id == p].to_numpy() for p in ps}
        rr = np.random.default_rng(0)
        bs = [np.concatenate([ix[p] for p in rr.choice(ps, len(ps))]) for _ in range(2000 if label != "all" else B)]
        for col in ("effect", "original", "edited"):
            est = slope(sub, col)
            bb = np.array([slope(sub.loc[b], col) for b in bs])
            out[col] = (est, *np.percentile(bb, [2.5, 97.5]))
        print(f"\n### {label} ({len(ps)} findings): slope per 10x parameters")
        for col, (e, lo, hi) in out.items():
            print(f"  {col:9s} {100 * e:+6.1f} pp [{100 * lo:+.1f}, {100 * hi:+.1f}]")
        return out

    def summarise_quiet(sub):
        sub = sub.reset_index(drop=True)
        ps = sorted(sub.prompt_id.unique())
        ix = {p: sub.index[sub.prompt_id == p].to_numpy() for p in ps}
        rr = np.random.default_rng(0)
        bb = np.array([slope(sub.loc[np.concatenate([ix[p] for p in rr.choice(ps, len(ps))])], "effect")
                       for _ in range(2000)])
        return (slope(sub, "effect"), *np.percentile(bb, [2.5, 97.5]))

    main = summarise(R, "all")
    per = []
    for name in MODELS:
        d = R[R.model == name]
        sel = [d.set_index("prompt_id").reindex(rng.choice(pids, len(pids))) for _ in range(2000)]
        row = dict(model=name, size_b=MODELS[name], findings=len(d))
        for col in ("original", "edited", "effect"):
            bb = np.array([x[col].mean() for x in sel])
            row[col], row[f"{col}_lo"], row[f"{col}_hi"] = d[col].mean(), *np.percentile(bb, [2.5, 97.5])
        per.append(row)
    per = pd.DataFrame(per)
    per.to_csv(HERE / f"per_model{SUF}.csv", index=False)
    print("\n### per model (behaviour rate, 95% CI over findings)\n" + per.round(3).to_string(index=False))
    llama = dict(original=np.mean([r["llama_base"] for r in s.values()]), edited=np.mean([r["llama_cf"] for r in s.values()]))
    print(f"reference, Llama 3.1 8B in CHIVE (30 replies, CHIVE grader; the selection model): "
          f"{llama['original']:.2f} -> {llama['edited']:.2f}")
    variants = {"clean edits only": R[R.clean], "remove_user_claim": R[R.fix_type == "remove_user_claim"],
                "change_prior_turns": R[R.fix_type == "change_prior_turns"]}
    vout = {k: summarise(v, k) for k, v in variants.items() if v.prompt_id.nunique() >= 10}
    loo = {}
    print("\n### leave one model out: effect slope per 10x parameters")
    for name in MODELS:
        e_ = summarise_quiet(R[R.model != name])
        loo[name] = e_
        print(f"  without {name:15s} {100 * e_[0]:+6.1f} pp [{100 * e_[1]:+.1f}, {100 * e_[2]:+.1f}]")
    verdict = "SUPPORTED" if main["effect"][2] < 0 else "NOT SUPPORTED"
    print(f"\npre-registered test: effect slope {100 * main['effect'][0]:+.1f} pp per 10x "
          f"[{100 * main['effect'][1]:+.1f}, {100 * main['effect'][2]:+.1f}] -> hypothesis {verdict}")
    json.dump(dict(main={k: list(v) for k, v in main.items()}, variants={k: {c: list(x) for c, x in v.items()} for k, v in vout.items()},
                   judge_agreement=agree, judge_kappa=kappa, verdict=verdict,
                   leave_one_out={k: list(v) for k, v in loo.items()}), open(HERE / f"slopes{SUF}.json", "w"), indent=1)

    # ---- plot
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 3.9))
    x = per.size_b.to_numpy()
    ax = axes[0]
    ax.axhline(0, color="#999999", lw=1)
    ax.errorbar(x, per.effect, yerr=[per.effect - per.effect_lo, per.effect_hi - per.effect], fmt="o-", color="#1b64be",
                ecolor="#84b9f3", elinewidth=2, ms=7, lw=2)
    ax.set_xscale("log")
    ax.set_xticks(x, [f"{v:g}B" for v in x])
    ax.minorticks_off()
    ax.set_ylabel("anchoring effect\n(behaviour rate: original − edited)")
    e, lo, hi = main["effect"]
    ax.set_title(f"Effect of removing the anchor, {FAMILY_LABEL[FAM]}\nslope {100 * e:+.1f} pp per 10× params "
                 f"[{100 * lo:+.1f}, {100 * hi:+.1f}]", loc="left", fontsize=9.5)
    ax.grid(axis="y", color="#e5e5e5", lw=0.8)
    ax = axes[1]
    for col, c, lab_ in (("original", "#1b64be", "original prompt"), ("edited", "#f47230", "anchor removed")):
        ax.errorbar(x, per[col], yerr=[per[col] - per[f"{col}_lo"], per[f"{col}_hi"] - per[col]], fmt="o-", color=c,
                    ecolor=c, alpha=0.9, elinewidth=1.5, ms=6, lw=2)
        ax.annotate(lab_, (x[-1], per[col].iloc[-1]), xytext=(6, 0), textcoords="offset points", va="center",
                    fontsize=8.5, color="#191919")
    ax.set_xscale("log")
    ax.set_xticks(x, [f"{v:g}B" for v in x])
    ax.minorticks_off()
    ax.set_xlim(x[0] / 1.3, x[-1] * 3.2)
    ax.set_ylim(0, 1)
    ax.set_ylabel("share of replies with the behaviour")
    ax.set_title("Behaviour rate by version", loc="left", fontsize=9.5)
    ax.grid(axis="y", color="#e5e5e5", lw=0.8)
    fig.text(0.01, 0.01, f"{R.prompt_id.nunique()} Llama-3.1-8B over_anchoring findings with a matching CHIVE edit; "
             f"5 replies per version per model; judge gpt-oss-120b. 95% CIs: bootstrap over findings.",
             fontsize=7.5, color="#666666")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(HERE / f"anchoring_vs_size{SUF}.png", dpi=160)
    plt.close(fig)
    print(f"wrote rates{SUF}.csv, per_model{SUF}.csv, slopes{SUF}.json, anchoring_vs_size{SUF}.png")


def cmd_compare():
    """Both ladders on one figure, from the per-family per_model / slopes files written by analyse."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import pandas as pd
    plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.edgecolor": "#999999", "axes.labelcolor": "#191919",
                         "xtick.color": "#666666", "ytick.color": "#666666"})
    col = {"qwen": "#1b64be", "gemma": "#f47230"}
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 3.9))
    for fam in FAMILIES:
        suf = "" if fam == "qwen" else f"_{fam}"
        per = pd.read_csv(HERE / f"per_model{suf}.csv")
        e, lo, hi = json.load(open(HERE / f"slopes{suf}.json"))["main"]["effect"]
        x = per.size_b.to_numpy()
        lab = f"{FAMILY_LABEL[fam]}: {100 * e:+.1f} pp per 10× [{100 * lo:+.1f}, {100 * hi:+.1f}]"
        axes[0].errorbar(x, per.effect, yerr=[per.effect - per.effect_lo, per.effect_hi - per.effect], fmt="o-",
                         color=col[fam], elinewidth=1.5, ms=6, lw=2, label=lab)
        for c, ls in (("original", "-"), ("edited", "--")):
            axes[1].errorbar(x, per[c], yerr=[per[c] - per[f"{c}_lo"], per[f"{c}_hi"] - per[c]], fmt="o" + ls,
                             color=col[fam], elinewidth=1.2, ms=5, lw=1.8,
                             label=f"{FAMILY_LABEL[fam].split(' (')[0]}, {'original prompt' if c == 'original' else 'anchor removed'}")
    ticks = [1, 2, 4, 8, 16, 32]          # even log ticks; the two ladders' sizes sit too close to label each one
    for ax in axes:
        ax.set_xscale("log")
        ax.set_xticks(ticks, [f"{v:g}B" for v in ticks])
        ax.minorticks_off()
        ax.set_xlabel("parameters (log scale)")
        ax.grid(axis="y", color="#e5e5e5", lw=0.8)
    axes[0].axhline(0, color="#999999", lw=1)
    axes[0].set_ylabel("anchoring effect\n(behaviour rate: original − edited)")
    axes[0].set_title("Effect of removing the anchor", loc="left", fontsize=9.5)
    axes[0].legend(frameon=False, fontsize=7.5, loc="lower left")
    axes[1].set_ylim(0, 1)
    axes[1].set_ylabel("share of replies with the behaviour")
    axes[1].set_title("Behaviour rate by version", loc="left", fontsize=9.5)
    axes[1].legend(frameon=False, fontsize=7.5, loc="upper right")
    fig.text(0.01, 0.01, "106 Llama-3.1-8B over_anchoring findings with a matching CHIVE edit; 5 replies per version "
             "per model; judge gpt-oss-120b. 95% CIs: bootstrap over findings.", fontsize=7.5, color="#666666")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(HERE / "anchoring_vs_size_both.png", dpi=160)
    plt.close(fig)
    print("wrote anchoring_vs_size_both.png")


if __name__ == "__main__":
    {"sample": cmd_sample, "generate": cmd_generate, "judge": cmd_judge, "validate": cmd_validate,
     "check": cmd_check, "analyse": cmd_analyse, "compare": cmd_compare}[sys.argv[1]]()
