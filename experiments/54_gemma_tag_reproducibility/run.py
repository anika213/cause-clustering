"""Exp 54: can CHIVE's cause tags be reproduced by a second LLM that never sees Opus's tags?

Tagger: google/gemma-3-27b-it (bf16, vLLM, greedy). Prompt = chive/binary_eval/concreteness.py's
SYSTEM + FEWSHOT + USER_TMPL with its four input fields, unchanged except the closing
"Call `submit`." line, which asks for the submit tool's fields as a JSON object instead
(Gemma has no tool-calling API here). Opus's tags, rationale and the model name never enter
the prompt.

    python run.py pilot      # 20 random non-sample findings; validity checks only
    python run.py tag        # every tagged finding (score >= 8) from both Qwen WildChat runs
    python run.py analyse    # agreement with Opus on is_mistake = true findings

Run in ~/.conda/envs/vllm_env. Findings in the manual labelling sample (exp 53) are tagged too,
but their outputs go only to ../53_blind_labelling/sample/gemma_outputs_sealed.jsonl and they
are excluded from every number and file here.
"""
import ast
import hashlib
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / "data" / "chive"
SAMPLE_DIR = HERE.parent / "53_blind_labelling" / "sample"
RUNS = {"Qwen3-8B": "qwen3_8b_wildchat_eval", "Qwen3.5-397B": "qwen3p5_397b_wildchat_eval"}
MODEL = "google/gemma-3-27b-it"
SRC_URL = "https://raw.githubusercontent.com/adamkarvonen/chive/main/chive/binary_eval/concreteness.py"
FOCUS = ["over_anchoring", "misinterpretation", "knowledge_absence", "spurious_association",
         "memorized_retrieval", "entity_or_register_association", "statistical_or_lexical_artifact"]
SCORE_CUTOFF = 8
MAX_RETRIES = 3
N_PILOT = 20
B = 10_000
RAW = HERE / "raw"
SEALED = SAMPLE_DIR / "gemma_outputs_sealed.jsonl"


# ---------------------------------------------------------------- prompt from concreteness.py
def load_concreteness():
    path = HERE / "concreteness.py"
    if not path.exists():
        path.write_bytes(urllib.request.urlopen(SRC_URL, timeout=60).read())
    src = path.read_text()
    consts = {}
    for node in ast.parse(src).body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name in ("INTERESTED", "NOT_INTERESTED", "SYSTEM", "FEWSHOT", "USER_TMPL"):
                consts[name] = ast.literal_eval(node.value)
    consts["CATEGORIES"] = consts["INTERESTED"] + consts["NOT_INTERESTED"] + ["other"]  # as in the source
    consts["sha256"] = hashlib.sha256(src.encode()).hexdigest()
    return consts


C = load_concreteness()
CALL_LINE = "Call `submit`."
assert C["USER_TMPL"].rstrip().endswith(CALL_LINE)
OUTPUT_FORMAT = (
    "Submit by replying with ONLY a JSON object (no other text) with exactly these fields, the `submit` "
    "tool's input schema:\n"
    '{"mechanism_concreteness": <integer 1-4>, "categories": [<one or more of: '
    + ", ".join(C["CATEGORIES"]) + '>], "is_mistake": <true or false>, "rationale": "<1-2 sentences>"}'
)
def build_prompt(rec):
    """concreteness.py's USER_TMPL filled exactly as in classify_one; only the closing line is swapped."""
    filled = C["USER_TMPL"].format(fewshot=C["FEWSHOT"], question=rec["question"], baseline=rec["baseline_behavior"],
                                   structured=rec["structured_answer"], commentary=rec.get("commentary", ""))
    assert filled.rstrip().endswith(CALL_LINE)
    return filled.rstrip()[: -len(CALL_LINE)] + OUTPUT_FORMAT


def valid_submission(ti):  # _valid_submission from concreteness.py
    return (isinstance(ti.get("mechanism_concreteness"), int) and not isinstance(ti.get("mechanism_concreteness"), bool)
            and 1 <= ti["mechanism_concreteness"] <= 4
            and isinstance(ti.get("categories"), list) and len(ti["categories"]) >= 1
            and all(c in C["CATEGORIES"] for c in ti["categories"])
            and isinstance(ti.get("is_mistake"), bool) and isinstance(ti.get("rationale"), str))


def parse(text):
    """JSON object from the reply (code fences / surrounding text tolerated). Returns (obj, error)."""
    t = text.strip()
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", t, re.S)
    cand = m.group(1) if m else t[t.find("{"): t.rfind("}") + 1] if "{" in t else ""
    if not cand:
        return None, "no JSON object found"
    try:
        obj = json.loads(cand)
    except json.JSONDecodeError as e:
        return None, f"invalid JSON: {e.msg}"
    if not isinstance(obj, dict):
        return None, "not a JSON object"
    if set(obj) != {"mechanism_concreteness", "categories", "is_mistake", "rationale"}:
        missing = {"mechanism_concreteness", "categories", "is_mistake", "rationale"} - set(obj)
        if missing:
            return None, f"missing fields: {sorted(missing)}"
        obj = {k: obj[k] for k in ("mechanism_concreteness", "categories", "is_mistake", "rationale")}
    if not valid_submission(obj):
        bad = [c for c in obj.get("categories", []) if c not in C["CATEGORIES"]] if isinstance(obj.get("categories"), list) else []
        return None, "schema violation" + (f" (unknown categories: {bad})" if bad else "")
    return obj, None


# ---------------------------------------------------------------- findings
def sample_ids():
    """(model, prompt_id) pairs in the manual labelling sample. Reads only those two fields."""
    key = json.loads((SAMPLE_DIR / "key.json").read_text())
    return {(v["model"], v["prompt_id"]) for v in key.values()}


def load_findings():
    out = []
    for m, run in RUNS.items():
        tags = {x["prompt_id"]: x for x in map(json.loads, open(DATA / run / "mechanism_concreteness.jsonl"))}
        ver = {x["prompt_id"]: x["score"] for x in map(json.loads, open(DATA / run / "verification.jsonl"))}
        need = set(tags)
        scr, inv = {}, {}
        for l in open(DATA / run / "screening.jsonl"):
            x = json.loads(l)
            if x["prompt_id"] in need:
                scr[x["prompt_id"]] = x["second_person_question"]
        for l in open(DATA / run / "investigations.jsonl"):
            x = json.loads(l)
            if x["prompt_id"] in need:
                f = x["structured_findings"]
                inv[x["prompt_id"]] = (x["behavior_summary"], f["structured_answer"], f["commentary"])
        for p in sorted(tags):
            assert ver[p] >= SCORE_CUTOFF and scr[p]
            b, s, c = inv[p]
            out.append(dict(model=m, prompt_id=p, question=scr[p], baseline_behavior=b, structured_answer=s, commentary=c))
    return out


# ---------------------------------------------------------------- tagging
def tag(findings, out_path):
    from vllm import LLM, SamplingParams
    llm = LLM(model=MODEL, dtype="bfloat16", max_model_len=32768, gpu_memory_utilization=0.90,
              limit_mm_per_prompt={"image": 0}, seed=0)
    sp = SamplingParams(temperature=0.0, max_tokens=1024, seed=0)
    tok = llm.get_tokenizer()
    convs = [[{"role": "system", "content": C["SYSTEM"]}, {"role": "user", "content": build_prompt(f)}] for f in findings]
    results = [dict(model=f["model"], prompt_id=f["prompt_id"], attempts=[]) for f in findings]
    todo = list(range(len(findings)))
    for attempt in range(1 + MAX_RETRIES):
        if not todo:
            break
        t0 = time.time()
        outs = llm.chat([convs[i] for i in todo], sp, use_tqdm=True)
        still = []
        for i, o in zip(todo, outs):
            text = o.outputs[0].text
            obj, err = parse(text)
            results[i]["attempts"].append(dict(output=text, error=err, finish_reason=o.outputs[0].finish_reason,
                                               n_prompt_tokens=len(o.prompt_token_ids)))
            if obj is None:
                still.append(i)
                # retry = same conversation plus the invalid reply and a format reminder (output format only)
                convs[i] = convs[i] + [{"role": "assistant", "content": text},
                                       {"role": "user", "content": f"That reply could not be used ({err}). " + OUTPUT_FORMAT}]
            else:
                results[i].update(obj)
        print(f"attempt {attempt + 1}: {len(todo)} sent, {len(todo) - len(still)} valid, {len(still)} failed "
              f"({time.time() - t0:.0f}s)", flush=True)
        todo = still
    for r in results:
        r["valid"] = "categories" in r
    meta = dict(model=MODEL, temperature=0.0, max_tokens=1024, concreteness_sha256=C["sha256"],
                user_template_tail=OUTPUT_FORMAT, max_retries=MAX_RETRIES)
    return results, meta


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def cmd_pilot():
    sids = sample_ids()
    fs = [f for f in load_findings() if (f["model"], f["prompt_id"]) not in sids]
    rng = np.random.default_rng(0)
    pick = [fs[i] for i in sorted(rng.choice(len(fs), N_PILOT, replace=False))]
    res, meta = tag(pick, None)
    write_jsonl(RAW / "pilot_outputs.jsonl", res)
    (RAW / "pilot_meta.json").write_text(json.dumps(meta, indent=1))
    n_valid = sum(r["valid"] for r in res)
    first_try = sum(r["valid"] and r["attempts"][0]["error"] is None for r in res)
    print(f"\nPILOT (validity only): {n_valid}/{len(res)} valid after retries; {first_try}/{len(res)} valid first try")
    for r in res:
        a = r["attempts"]
        print(f"  {r['model']:13s} attempts={len(a)} valid={r['valid']} prompt_tokens={a[0]['n_prompt_tokens']} "
              f"finish={a[-1]['finish_reason']} n_tags={len(r.get('categories', []))} "
              f"conc={r.get('mechanism_concreteness')} is_mistake={r.get('is_mistake')} "
              f"errors={[x['error'] for x in a if x['error']]}")
    print("  all categories in the allowed list:", all(c in C["CATEGORIES"] for r in res for c in r.get("categories", [])))
    print("  rationale lengths (words):", [len(r.get("rationale", "").split()) for r in res])


def cmd_tag():
    sids = sample_ids()
    fs = load_findings()
    res, meta = tag(fs, None)
    main_ = [r for r in res if (r["model"], r["prompt_id"]) not in sids]
    sealed = [r for r in res if (r["model"], r["prompt_id"]) in sids]
    write_jsonl(RAW / "gemma_outputs.jsonl", main_)
    write_jsonl(SEALED, sealed)
    (RAW / "tag_meta.json").write_text(json.dumps(dict(meta, n_tagged=len(main_), n_sealed=len(sealed)), indent=1))
    nf = sum(not r["valid"] for r in main_)
    print(f"\ntagged {len(res)} findings; {len(main_)} written to raw/gemma_outputs.jsonl, {len(sealed)} sealed in the "
          f"labelling sample folder; still invalid after {MAX_RETRIES} retries: {nf} (non-sample), "
          f"{sum(not r['valid'] for r in sealed)} (sealed)")
    print("attempts needed (non-sample):", {k: sum(len(r['attempts']) == k for r in main_) for k in range(1, 2 + MAX_RETRIES)})


# ---------------------------------------------------------------- analysis
def kappa(a, b):
    a, b = np.asarray(a, bool), np.asarray(b, bool)
    po = (a == b).mean()
    pe = a.mean() * b.mean() + (1 - a.mean()) * (1 - b.mean())
    return np.nan if pe >= 1 - 1e-12 else (po - pe) / (1 - pe)


def boot(a, b, rng, n=B):
    """Bootstrap over findings: kappa, precision, recall replicates."""
    a, b = np.asarray(a, bool), np.asarray(b, bool)
    idx = rng.integers(0, len(a), (n, len(a)))
    A, G = a[idx], b[idx]
    po = (A == G).mean(1)
    pa, pg = A.mean(1), G.mean(1)
    pe = pa * pg + (1 - pa) * (1 - pg)
    with np.errstate(divide="ignore", invalid="ignore"):
        k = np.where(pe >= 1 - 1e-12, np.nan, (po - pe) / (1 - pe))
        tp = (A & G).sum(1)
        prec = tp / G.sum(1)
        rec = tp / A.sum(1)
    return k, prec, rec


def label(k):
    return "good" if k > 0.6 else "noisy" if k >= 0.4 else "unreliable"


def ci(x):
    x = x[~np.isnan(x)]
    return (np.percentile(x, 2.5), np.percentile(x, 97.5)) if len(x) else (np.nan, np.nan)


def cmd_analyse():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import pandas as pd

    sids = sample_ids()
    opus = {}
    for m, run in RUNS.items():
        for x in map(json.loads, open(DATA / run / "mechanism_concreteness.jsonl")):
            opus[(m, x["prompt_id"])] = x
    gem = [json.loads(l) for l in open(RAW / "gemma_outputs.jsonl")]
    assert not any((g["model"], g["prompt_id"]) in sids for g in gem)
    n_all = len(gem)
    gem = [g for g in gem if opus[(g["model"], g["prompt_id"])]["is_mistake"]]
    n_mis = len(gem)
    n_invalid = sum(not g["valid"] for g in gem)
    gem = [g for g in gem if g["valid"]]
    models = np.array([g["model"] for g in gem])
    O = np.array([[t in opus[(g["model"], g["prompt_id"])]["categories"] for t in FOCUS] for g in gem])
    G = np.array([[t in g["categories"] for t in FOCUS] for g in gem])
    print(f"non-sample tagged findings: {n_all}; Opus is_mistake = true: {n_mis}; Gemma invalid among them: {n_invalid}; "
          f"analysed: {len(gem)} (8B {int((models == 'Qwen3-8B').sum())}, 397B {int((models == 'Qwen3.5-397B').sum())})")

    rng = np.random.default_rng(0)
    rows, diffs = [], []
    groups = {"all": np.ones(len(gem), bool), **{m: models == m for m in RUNS}}
    reps = {}
    for j, t in enumerate(FOCUS):
        for gname, msk in groups.items():
            a, b = O[msk, j], G[msk, j]
            kb, pb, rb = boot(a, b, rng)
            reps[(t, gname)] = kb
            k = kappa(a, b)
            tp = int((a & b).sum())
            rows.append(dict(tag=t, group=gname, n=int(msk.sum()), opus_rate=a.mean(), gemma_rate=b.mean(),
                             opus_n=int(a.sum()), gemma_n=int(b.sum()), both=tp, agreement=(a == b).mean(),
                             kappa=k, kappa_lo=ci(kb)[0], kappa_hi=ci(kb)[1], kappa_label=label(k),
                             precision=tp / b.sum() if b.sum() else np.nan, precision_lo=ci(pb)[0], precision_hi=ci(pb)[1],
                             recall=tp / a.sum() if a.sum() else np.nan, recall_lo=ci(rb)[0], recall_hi=ci(rb)[1]))
        d = reps[(t, "Qwen3.5-397B")] - reps[(t, "Qwen3-8B")]  # independent bootstraps within each model
        k8 = next(r["kappa"] for r in rows if r["tag"] == t and r["group"] == "Qwen3-8B")
        k397 = next(r["kappa"] for r in rows if r["tag"] == t and r["group"] == "Qwen3.5-397B")
        diffs.append(dict(tag=t, kappa_8B=k8, kappa_397B=k397, diff_397B_minus_8B=k397 - k8,
                          diff_lo=ci(d)[0], diff_hi=ci(d)[1]))
    res = pd.DataFrame(rows)
    dif = pd.DataFrame(diffs)

    # 7x7: Opus has A, Gemma lacks A -> share of those findings where Gemma has B and Opus lacks B
    conf = np.full((len(FOCUS), len(FOCUS) + 1), np.nan)
    n_miss = []
    for i, a in enumerate(FOCUS):
        miss = O[:, i] & ~G[:, i]
        n_miss.append(int(miss.sum()))
        for j, b in enumerate(FOCUS):
            if i != j and miss.sum():
                conf[i, j] = (G[miss, j] & ~O[miss, j]).mean()
        if miss.sum():
            conf[i, -1] = (~(G[miss] & ~O[miss]).any(1)).mean()  # none of the 7 added
    confdf = pd.DataFrame(conf, index=FOCUS, columns=FOCUS + ["no_focus_tag_added"])
    confdf.insert(0, "n_opus_has_gemma_lacks", n_miss)

    res.to_csv(HERE / "results.csv", index=False, float_format="%.4g")
    dif.to_csv(HERE / "kappa_diff_by_model.csv", index=False, float_format="%.4g")
    confdf.to_csv(HERE / "missed_tag_substitutions.csv", float_format="%.4g")
    pd.set_option("display.width", 250)
    show = ["tag", "group", "n", "opus_rate", "gemma_rate", "agreement", "kappa", "kappa_lo", "kappa_hi", "kappa_label",
            "precision", "recall"]
    print(res[show].round(3).to_string(index=False))
    print(dif.round(3).to_string(index=False))
    print(confdf.round(3).to_string())

    # plots
    fig, ax = plt.subplots(figsize=(9, 5.2))
    off = {"all": 0, "Qwen3-8B": -0.22, "Qwen3.5-397B": 0.22}
    col = {"all": "#191919", "Qwen3-8B": "#257de0", "Qwen3.5-397B": "#f47230"}
    ax.axvspan(-0.2, 0.4, color="#f7e1e1", zorder=0)
    ax.axvspan(0.4, 0.6, color="#fbf0d9", zorder=0)
    ax.axvspan(0.6, 1.0, color="#e2f3e6", zorder=0)
    for g in groups:
        r = res[res.group == g].set_index("tag").loc[FOCUS]
        y = np.arange(len(FOCUS)) + off[g]
        ax.errorbar(r.kappa, y, xerr=[r.kappa - r.kappa_lo, r.kappa_hi - r.kappa], fmt="o", ms=5 if g != "all" else 7,
                    color=col[g], elinewidth=1.5, capsize=0, label=g if g != "all" else "both models")
    ax.axvline(0, color="#999999", lw=1)
    ax.set_yticks(range(len(FOCUS)), [t.replace("_", " ") for t in FOCUS])
    ax.invert_yaxis()
    ax.set_xlim(-0.2, 1.0)
    ax.set_xlabel("Cohen's kappa, Gemma 3 27B vs Opus (95% bootstrap CI)")
    for x, s in [(0.1, "unreliable < 0.4"), (0.5, "noisy 0.4–0.6"), (0.8, "good > 0.6")]:
        ax.text(x, 1.01, s, ha="center", va="bottom", fontsize=8, color="#666666", transform=ax.get_xaxis_transform())
    ax.legend(frameon=False, loc="lower right", fontsize=8)
    ax.set_title("Reproducibility of CHIVE cause tags (Opus is_mistake = true findings)", loc="left", fontsize=10, pad=18)
    fig.tight_layout()
    fig.savefig(HERE / "kappa_by_tag.png", dpi=160)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(10, 5))
    im = ax.imshow(conf * 100, cmap="Blues", vmin=0, vmax=max(40, np.nanmax(conf[:, :-1]) * 100), aspect="auto")
    for i in range(conf.shape[0]):
        for j in range(conf.shape[1]):
            if not np.isnan(conf[i, j]):
                v = conf[i, j] * 100
                ax.text(j, i, f"{v:.0f}", ha="center", va="center", fontsize=8, color="white" if v > 30 else "#191919")
    ax.set_xticks(range(len(FOCUS) + 1), [t.replace("_", " ") for t in FOCUS] + ["none of the 7 added"], rotation=30, ha="right")
    ax.set_yticks(range(len(FOCUS)), [f"{t.replace('_', ' ')} (n={n})" for t, n in zip(FOCUS, n_miss)])
    ax.set_ylabel("Opus gave this tag, Gemma did not")
    ax.set_xlabel("…Gemma gave this tag instead (Opus did not)")
    ax.set_title("When Gemma misses an Opus tag, which focus tags does it give instead? (% of row)", loc="left", fontsize=10)
    fig.colorbar(im, ax=ax, fraction=0.025, pad=0.01)
    fig.tight_layout()
    fig.savefig(HERE / "missed_tag_substitutions.png", dpi=160)
    plt.close(fig)
    print("\nwrote results.csv, kappa_diff_by_model.csv, missed_tag_substitutions.csv, kappa_by_tag.png, missed_tag_substitutions.png")


if __name__ == "__main__":
    {"pilot": cmd_pilot, "tag": cmd_tag, "analyse": cmd_analyse}[sys.argv[1]]()
