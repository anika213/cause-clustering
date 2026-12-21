"""Exp 55: does a stronger, independent LLM reproduce CHIVE's cause tags better than Gemma 3 27B (exp 54)?

Tagger: z-ai/glm-5.3:free on OpenRouter (free endpoint only; the script refuses any model id without
":free" and stops if a reply reports a cost above $0 or the key's spend moves). Prompt = exp 54's prompt
exactly: chive/binary_eval/concreteness.py's SYSTEM + FEWSHOT + USER_TMPL with its four input fields,
closing "Call `submit`." swapped for a JSON instruction. Opus's tags, rationale and the model name never
enter the prompt. Temperature 0, seed 0, the model's default reasoning (saved, never parsed).

Sample (first round): a random 200 of the Opus is_mistake = true findings from both Qwen WildChat runs,
stratified by model in proportion, seed 0. The manual labelling sample (exp 53) is excluded.

    python run.py sample     # draw the sample; representativeness check (Opus tag rates, sample vs all)
    python run.py pilot      # tag the first 20 of the sample; validity checks only
    python run.py tag        # tag the rest (resumes; skips what's done)
    python run.py analyse    # Opus vs GLM vs Gemma (exp 54) on the sample
    python run.py tag-all --paid   # same, on the paid endpoint pinned to Decart fp4, $20 cap
    python run.py tag-all    # exp 53's 66 (sealed) then all 1,811 Opus-mistake findings (resumes; waits out the daily cap)
    python run.py analyse --all   # same analysis on every tagged finding; files suffixed _full

Run in ~/.conda/envs/cs159env. API key read from ~/.config/cause-clustering/openrouter_key (never printed).
"""
import ast
import hashlib
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / "data" / "chive"
SAMPLE_DIR = HERE.parent / "53_blind_labelling" / "sample"
GEMMA = HERE.parent / "54_gemma_tag_reproducibility" / "raw" / "gemma_outputs.jsonl"
RUNS = {"Qwen3-8B": "qwen3_8b_wildchat_eval", "Qwen3.5-397B": "qwen3p5_397b_wildchat_eval"}
PAID = "--paid" in sys.argv   # same model, paid endpoint pinned to the free endpoint's provider (Decart, fp4)
MODEL = "z-ai/glm-5.3" if PAID else "z-ai/glm-5.3:free"
PROVIDER = {"order": ["Decart"], "allow_fallbacks": False, "quantizations": ["fp4"]} if PAID else None
BUDGET_USD = 20.0             # paid mode: hard stop once this run's spend passes it
assert PAID or MODEL.endswith(":free")
API = "https://openrouter.ai/api/v1"
KEY_FILE = Path.home() / ".config" / "cause-clustering" / "openrouter_key"
FOCUS = ["over_anchoring", "misinterpretation", "knowledge_absence", "spurious_association",
         "memorized_retrieval", "entity_or_register_association", "statistical_or_lexical_artifact"]
SCORE_CUTOFF = 8
N_SAMPLE = 200
N_PILOT = 20
MAX_RETRIES = 3          # for invalid JSON only; busy/network errors wait and retry without counting
MAX_TOKENS = 32000       # reasoning tokens count toward this (pilot max 17,437)
WORKERS = 10 if PAID else 5
B = 10_000
RAW = Path(os.environ.get("EXP55_RAW", HERE / "raw"))
SAMPLE_FILE = RAW / "sample.json"
OUT = RAW / "glm_outputs.jsonl"
RESULTS = Path(os.environ.get("EXP55_RESULTS", HERE))
CONCRETENESS_SHA_EXP54 = None  # filled from exp 54's meta below


# ---------------------------------------------------------------- prompt (identical to exp 54)
def load_concreteness():
    src = (HERE / "concreteness.py").read_text()
    consts = {}
    for node in ast.parse(src).body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name in ("INTERESTED", "NOT_INTERESTED", "SYSTEM", "FEWSHOT", "USER_TMPL"):
                consts[name] = ast.literal_eval(node.value)
    consts["CATEGORIES"] = consts["INTERESTED"] + consts["NOT_INTERESTED"] + ["other"]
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
_meta54 = HERE.parent / "54_gemma_tag_reproducibility" / "raw" / "tag_meta.json"
if _meta54.exists():
    m54 = json.loads(_meta54.read_text())
    assert m54["concreteness_sha256"] == C["sha256"], "concreteness.py differs from exp 54's copy"
    assert m54["user_template_tail"] == OUTPUT_FORMAT, "output instruction differs from exp 54"


def build_prompt(rec):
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


FIELDS = ("mechanism_concreteness", "categories", "is_mistake", "rationale")


def parse(text):
    t = (text or "").strip()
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
    missing = set(FIELDS) - set(obj)
    if missing:
        return None, f"missing fields: {sorted(missing)}"
    obj = {k: obj[k] for k in FIELDS}
    if not valid_submission(obj):
        bad = [c for c in obj["categories"] if c not in C["CATEGORIES"]] if isinstance(obj["categories"], list) else []
        return None, "schema violation" + (f" (unknown categories: {bad})" if bad else "")
    return obj, None


# ---------------------------------------------------------------- findings
def sample_ids():
    """(model, prompt_id) pairs in the manual labelling sample. Reads only those two fields; prints nothing."""
    key = json.loads((SAMPLE_DIR / "key.json").read_text())
    return {(v["model"], v["prompt_id"]) for v in key.values()}


def load_opus():
    return {(m, x["prompt_id"]): x for m, run in RUNS.items()
            for x in map(json.loads, open(DATA / run / "mechanism_concreteness.jsonl"))}


def load_findings(keys):
    """Prompt inputs for the given (model, prompt_id) keys."""
    out = {}
    for m, run in RUNS.items():
        need = {p for mm, p in keys if mm == m}
        ver = {x["prompt_id"]: x["score"] for x in map(json.loads, open(DATA / run / "verification.jsonl"))}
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
        for p in need:
            assert ver[p] >= SCORE_CUTOFF and scr[p]
            b, s, c = inv[p]
            out[(m, p)] = dict(model=m, prompt_id=p, question=scr[p], baseline_behavior=b, structured_answer=s, commentary=c)
    return [out[k] for k in keys]


def cmd_sample():
    sids = sample_ids()
    opus = load_opus()
    pool = sorted(k for k, x in opus.items() if x["is_mistake"] and k not in sids)
    rng = np.random.default_rng(0)
    n_by = {m: sum(k[0] == m for k in pool) for m in RUNS}
    quota = {m: round(N_SAMPLE * n / len(pool)) for m, n in n_by.items()}
    pick = []
    for m in RUNS:
        ks = [k for k in pool if k[0] == m]
        pick += [ks[i] for i in rng.choice(len(ks), quota[m], replace=False)]
    order = rng.permutation(len(pick))  # tagging order; pilot = first N_PILOT
    pick = [pick[i] for i in order]
    RAW.mkdir(parents=True, exist_ok=True)
    SAMPLE_FILE.write_text(json.dumps([list(k) for k in pick]))
    print(f"pool (Opus is_mistake, not in manual sample): {len(pool)} {n_by}; sample {len(pick)} {quota}")
    print("representativeness: Opus tag rate, sample vs pool")
    for t in FOCUS:
        a = np.mean([t in opus[k]["categories"] for k in pool])
        s = np.mean([t in opus[k]["categories"] for k in pick])
        print(f"  {t:34s} pool {a:6.1%}  sample {s:6.1%}  diff {100 * (s - a):+5.1f} pp")
    if GEMMA.exists():
        gem = {(g["model"], g["prompt_id"]): g for g in map(json.loads, open(GEMMA))}
        print(f"  sample findings with a valid Gemma (exp 54) output: {sum(k in gem and gem[k]['valid'] for k in pick)}/{len(pick)}")


# ---------------------------------------------------------------- OpenRouter client with cost guards
class Stop(Exception):
    pass


KEY = KEY_FILE.read_text().strip() if KEY_FILE.exists() else None
LOCK = threading.Lock()
STATE = {"start_usage": None, "n_calls": 0, "stop": None, "spent": 0.0}


def http(path, body=None, timeout=900):
    req = urllib.request.Request(API + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def key_info():
    d = http("/key", timeout=60)["data"]
    return dict(usage=d["usage"], free_remaining=d["free_model_daily_requests"]["remaining"],
                free_limit=d["free_model_daily_requests"]["limit"])


def check_budget():
    """Free: abort if the key's spend moved since start; sleep to the UTC day boundary if the free quota is nearly used.
    Paid: abort once the key's spend since start passes BUDGET_USD."""
    info = key_info()
    if PAID:
        if info["usage"] - STATE["start_usage"] > BUDGET_USD:
            STATE["stop"] = f"spend since start ${info['usage'] - STATE['start_usage']:.2f} passed the ${BUDGET_USD:.0f} cap; stopping"
            raise Stop(STATE["stop"])
        return info
    if info["usage"] > STATE["start_usage"] + 1e-6:
        STATE["stop"] = f"key spend rose from {STATE['start_usage']:.6f} to {info['usage']:.6f}; stopping"
        raise Stop(STATE["stop"])
    if info["free_remaining"] <= 30:  # checked every 20 calls, so leave headroom
        now = datetime.now(timezone.utc)
        wake = (now + timedelta(days=1)).replace(hour=0, minute=10, second=0, microsecond=0)
        print(f"free daily quota nearly used ({info['free_remaining']} left); sleeping until {wake:%Y-%m-%d %H:%M} UTC", flush=True)
        time.sleep((wake - now).total_seconds())
    return info


def chat(messages):
    """One completion; waits and retries on busy / network errors (not counted as JSON retries)."""
    body = dict(model=MODEL, messages=messages, temperature=0, seed=0, max_tokens=MAX_TOKENS,
                usage={"include": True})
    if PROVIDER:
        body["provider"] = PROVIDER
    wait = 20
    while True:
        if STATE["stop"]:
            raise Stop(STATE["stop"])
        with LOCK:
            STATE["n_calls"] += 1
            if STATE["n_calls"] % 20 == 0:
                check_budget()
        try:
            d = http("/chat/completions", body)
        except urllib.error.HTTPError as e:
            msg = e.read().decode()[:300]
            if e.code in (408, 429, 500, 502, 503, 504, 520, 524):
                time.sleep(wait); wait = min(wait * 2, 600); continue
            if e.code == 402:
                STATE["stop"] = f"402 payment required: {msg}"; raise Stop(STATE["stop"])
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError):
            time.sleep(wait); wait = min(wait * 2, 600); continue
        if "error" in d and not d.get("choices"):
            time.sleep(wait); wait = min(wait * 2, 600); continue
        cost = (d.get("usage") or {}).get("cost")
        if not PAID and cost is not None and cost > 0:
            STATE["stop"] = f"a reply reported cost {cost}; stopping"
            raise Stop(STATE["stop"])
        if PAID:
            if d.get("provider") != "Decart":
                STATE["stop"] = f"served by {d.get('provider')!r}, not Decart; stopping"
                raise Stop(STATE["stop"])
            with LOCK:
                STATE["spent"] += cost or 0.0
                if STATE["spent"] > BUDGET_USD:
                    STATE["stop"] = f"reported spend ${STATE['spent']:.2f} passed the ${BUDGET_USD:.0f} cap; stopping"
        ch = d["choices"][0]
        msg = ch["message"]
        if not (msg.get("content") or "").strip() and ch.get("finish_reason") not in ("length",):
            time.sleep(wait); wait = min(wait * 2, 600); continue  # empty reply from a busy upstream
        return dict(output=msg.get("content") or "", reasoning=msg.get("reasoning") or "",
                    finish_reason=ch.get("finish_reason"), provider=d.get("provider"), usage=d.get("usage"), endpoint=MODEL)


def tag_one(f):
    convs = [{"role": "system", "content": C["SYSTEM"]}, {"role": "user", "content": build_prompt(f)}]
    r = dict(model=f["model"], prompt_id=f["prompt_id"], attempts=[])
    for attempt in range(1 + MAX_RETRIES):
        t0 = time.time()
        a = chat(convs)
        obj, err = parse(a["output"])
        r["attempts"].append(dict(a, error=err, seconds=round(time.time() - t0, 1)))
        if obj is not None:
            r.update(obj)
            break
        convs = convs + [{"role": "assistant", "content": a["output"]},
                         {"role": "user", "content": f"That reply could not be used ({err}). " + OUTPUT_FORMAT}]
    r["valid"] = "categories" in r
    return r


def run_tagging(keys, out_path):
    assert KEY, f"no key at {KEY_FILE}"
    done = {(r["model"], r["prompt_id"]) for r in map(json.loads, open(out_path))} if out_path.exists() else set()
    todo = [k for k in keys if k not in done]
    STATE["start_usage"] = key_info()["usage"]
    info = check_budget()
    print(f"{len(done)} already tagged, {len(todo)} to go; endpoint {MODEL}"
          + (f" via Decart fp4, budget ${BUDGET_USD:.0f}, {WORKERS} workers" if PAID else f"; free requests left today {info['free_remaining']}/{info['free_limit']}"), flush=True)
    findings = load_findings(todo)
    t0, n = time.time(), 0
    with ThreadPoolExecutor(WORKERS) as ex, open(out_path, "a") as fo:
        futs = [ex.submit(tag_one, f) for f in findings]
        for fu in as_completed(futs):   # write each result as soon as it's done
            try:
                r = fu.result()
            except Stop as e:
                print("STOPPED:", e, flush=True)
                ex.shutdown(cancel_futures=True)
                break
            with LOCK:
                fo.write(json.dumps(r, ensure_ascii=False) + "\n"); fo.flush()
            n += 1
            if n % 10 == 0 or n == len(findings):
                print(f"  {n}/{len(findings)} done ({(time.time() - t0) / 60:.1f} min)"
                      + (f", ${STATE['spent']:.2f} spent" if PAID else ""), flush=True)
    meta = dict(model=MODEL, provider_routing=PROVIDER, spent_reported_usd=STATE["spent"], temperature=0, seed=0, max_tokens=MAX_TOKENS, reasoning="provider default",
                concreteness_sha256=C["sha256"], user_template_tail=OUTPUT_FORMAT, max_retries=MAX_RETRIES,
                key_usage_start=STATE["start_usage"], key_usage_end=key_info()["usage"])
    (RAW / ("tag_meta_paid.json" if PAID else "tag_meta.json")).write_text(json.dumps(meta, indent=1))
    print(f"key spend start {meta['key_usage_start']:.6f}, end {meta['key_usage_end']:.6f}")


def report_validity(rows):
    nv = sum(r["valid"] for r in rows)
    first = sum(r["valid"] and r["attempts"][0]["error"] is None for r in rows)
    print(f"valid after retries {nv}/{len(rows)}; valid first try {first}/{len(rows)}")
    print("attempts:", {k: sum(len(r["attempts"]) == k for r in rows) for k in range(1, 2 + MAX_RETRIES)})
    print("errors:", [a["error"] for r in rows for a in r["attempts"] if a["error"]])
    print("finish reasons:", sorted({a["finish_reason"] for r in rows for a in r["attempts"]}))
    print("providers:", sorted({str(a["provider"]) for r in rows for a in r["attempts"]}))
    secs = [a["seconds"] for r in rows for a in r["attempts"]]
    toks = [(a["usage"] or {}).get("completion_tokens") for r in rows for a in r["attempts"]]
    print(f"seconds per call: median {np.median(secs):.0f}, max {max(secs):.0f}; completion tokens median "
          f"{np.median([t for t in toks if t]):.0f}, max {max(t for t in toks if t)}")
    print("reasoning text present:", sum(bool(r["attempts"][-1]["reasoning"]) for r in rows), "/", len(rows))
    print("costs reported:", sorted({(a["usage"] or {}).get("cost") for r in rows for a in r["attempts"]}, key=str))
    print("all categories allowed:", all(c in C["CATEGORIES"] for r in rows for c in r.get("categories", [])),
          "| tags per finding:", [len(r.get("categories", [])) for r in rows])


def cmd_pilot():
    keys = [tuple(k) for k in json.loads(SAMPLE_FILE.read_text())][:N_PILOT]
    run_tagging(keys, OUT)
    rows = [r for r in map(json.loads, open(OUT)) if (r["model"], r["prompt_id"]) in set(keys)]
    print("\nPILOT (validity only)")
    report_validity(rows)


def cmd_tag():
    keys = [tuple(k) for k in json.loads(SAMPLE_FILE.read_text())]
    run_tagging(keys, OUT)
    rows = list(map(json.loads, open(OUT)))
    print(f"\nTAGGED {len(rows)}/{len(keys)}")
    report_validity(rows)


SEALED = SAMPLE_DIR / "glm_outputs_sealed.jsonl"


def full_keys():
    """All Opus is_mistake = true findings outside the manual sample: the 200-sample first, the rest in random order (seed 0)."""
    sids = sample_ids()
    opus = load_opus()
    pool = sorted(k for k, x in opus.items() if x["is_mistake"] and k not in sids)
    first = [tuple(k) for k in json.loads(SAMPLE_FILE.read_text())]
    rest = sorted(set(pool) - set(first))
    rest = [rest[i] for i in np.random.default_rng(0).permutation(len(rest))]
    return first + rest


def cmd_tag_all():
    sealed_keys = sorted(sample_ids())          # exp 53's 66; outputs go only to the sample folder
    print(f"== exp 53 sample findings ({len(sealed_keys)}), outputs sealed in {SEALED.parent.name}/", flush=True)
    run_tagging(sealed_keys, SEALED)
    print(f"sealed outputs written: {sum(1 for _ in open(SEALED))}/{len(sealed_keys)}", flush=True)
    keys = full_keys()
    print(f"== all Opus-mistake findings outside the sample ({len(keys)})", flush=True)
    run_tagging(keys, OUT)
    rows = list(map(json.loads, open(OUT)))
    print(f"\nTAGGED {len(rows)}/{len(keys)}")
    report_validity(rows)


# ---------------------------------------------------------------- analysis
def kappa_rows(A, G):
    """Row-wise Cohen's kappa for boolean matrices (replicates x n)."""
    po = (A == G).mean(-1)
    pa, pg = A.mean(-1), G.mean(-1)
    pe = pa * pg + (1 - pa) * (1 - pg)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(pe >= 1 - 1e-12, np.nan, (po - pe) / (1 - pe))


def label(k):
    return "good" if k > 0.6 else "noisy" if k >= 0.4 else "unreliable"


def ci(x):
    x = np.asarray(x)[~np.isnan(x)]
    return (np.percentile(x, 2.5), np.percentile(x, 97.5)) if len(x) else (np.nan, np.nan)


def cmd_analyse():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import pandas as pd

    sids = sample_ids()
    full = "--all" in sys.argv
    sfx = "_full" if full else ""
    keys = full_keys() if full else [tuple(k) for k in json.loads(SAMPLE_FILE.read_text())]
    n_keys = len(keys)
    opus = load_opus()
    glm = {(r["model"], r["prompt_id"]): r for r in map(json.loads, open(OUT))}
    gem = {(g["model"], g["prompt_id"]): g for g in map(json.loads, open(GEMMA))}
    assert not any(k in sids for k in keys)
    n_untagged = sum(k not in glm for k in keys)
    n_glm_invalid = sum(k in glm and not glm[k]["valid"] for k in keys)
    n_gem_invalid = sum(not (k in gem and gem[k]["valid"]) for k in keys)
    keys = [k for k in keys if k in glm and glm[k]["valid"] and k in gem and gem[k]["valid"]]
    models = np.array([k[0] for k in keys])
    print(f"{'all' if full else 'sample'} {n_keys}: not tagged {n_untagged}, GLM invalid {n_glm_invalid}, "
          f"Gemma invalid/missing {n_gem_invalid}; analysed {len(keys)} "
          f"(8B {int((models == 'Qwen3-8B').sum())}, 397B {int((models == 'Qwen3.5-397B').sum())})")
    T = {"Opus": np.array([[t in opus[k]["categories"] for t in FOCUS] for k in keys]),
         "GLM": np.array([[t in glm[k]["categories"] for t in FOCUS] for k in keys]),
         "Gemma": np.array([[t in gem[k]["categories"] for t in FOCUS] for k in keys])}
    pairs = [("GLM", "Opus"), ("Gemma", "Opus"), ("GLM", "Gemma")]
    n = len(keys)
    rng = np.random.default_rng(0)
    idx = rng.integers(0, n, (B, n))  # one set of resamples shared by every pair and tag (paired)
    groups = {"all": np.ones(n, bool), **{m: models == m for m in RUNS}}
    if full:  # robustness: free-endpoint vs paid-endpoint findings (same model and provider, Decart fp4)
        ep = np.array([glm[k]["attempts"][-1].get("endpoint", "z-ai/glm-5.3:free") for k in keys])
        groups.update({"free endpoint": ep == "z-ai/glm-5.3:free", "paid endpoint": ep == "z-ai/glm-5.3"})
        print(f"endpoint split: free {int(groups['free endpoint'].sum())}, paid {int(groups['paid endpoint'].sum())}")

    rows, comp = [], []
    for j, t in enumerate(FOCUS):
        reps = {}
        for x, y in pairs:
            for gname, msk in groups.items():
                a, b = T[y][msk, j], T[x][msk, j]   # reference y, tagger x
                sub = np.flatnonzero(msk)
                ii = idx if gname == "all" else sub[rng.integers(0, len(sub), (B, len(sub)))]
                A, Bm = T[y][ii, j], T[x][ii, j]
                kb = kappa_rows(A, Bm)
                reps[(x, y, gname)] = kb
                k = kappa_rows(a[None], b[None])[0]
                tp = int((a & b).sum())
                rows.append(dict(tag=t, pair=f"{x} vs {y}", group=gname, n=int(msk.sum()),
                                 rate_ref=a.mean(), rate_tagger=b.mean(), agreement=(a == b).mean(),
                                 kappa=k, kappa_lo=ci(kb)[0], kappa_hi=ci(kb)[1], kappa_label=label(k),
                                 precision=tp / b.sum() if b.sum() else np.nan,
                                 recall=tp / a.sum() if a.sum() else np.nan))
        kk = {p: rows[[i for i, r in enumerate(rows) if r["tag"] == t and r["pair"] == f"{p[0]} vs {p[1]}" and r["group"] == "all"][0]]["kappa"] for p in pairs}
        d1 = reps[("GLM", "Opus", "all")] - reps[("Gemma", "Opus", "all")]
        d2 = reps[("GLM", "Gemma", "all")] - np.fmax(reps[("GLM", "Opus", "all")], reps[("Gemma", "Opus", "all")])
        d3 = reps[("GLM", "Opus", "Qwen3.5-397B")] - reps[("GLM", "Opus", "Qwen3-8B")]
        k8 = [r["kappa"] for r in rows if r["tag"] == t and r["pair"] == "GLM vs Opus" and r["group"] == "Qwen3-8B"][0]
        k397 = [r["kappa"] for r in rows if r["tag"] == t and r["pair"] == "GLM vs Opus" and r["group"] == "Qwen3.5-397B"][0]
        comp.append(dict(tag=t, rate_opus=T["Opus"][:, j].mean(), rate_glm=T["GLM"][:, j].mean(), rate_gemma=T["Gemma"][:, j].mean(),
                         k_glm_opus=kk[("GLM", "Opus")], k_gemma_opus=kk[("Gemma", "Opus")], k_glm_gemma=kk[("GLM", "Gemma")],
                         glm_minus_gemma_vs_opus=kk[("GLM", "Opus")] - kk[("Gemma", "Opus")], d1_lo=ci(d1)[0], d1_hi=ci(d1)[1],
                         glm_gemma_minus_best_with_opus=kk[("GLM", "Gemma")] - max(kk[("GLM", "Opus")], kk[("Gemma", "Opus")]),
                         d2_lo=ci(d2)[0], d2_hi=ci(d2)[1],
                         glm_opus_397B_minus_8B=k397 - k8, d3_lo=ci(d3)[0], d3_hi=ci(d3)[1]))
    res, cmp_ = pd.DataFrame(rows), pd.DataFrame(comp)

    # substitutions: Opus has A, GLM lacks A -> share where GLM has B and Opus lacks B
    O, G = T["Opus"], T["GLM"]
    conf = np.full((len(FOCUS), len(FOCUS) + 1), np.nan)
    n_miss = []
    for i in range(len(FOCUS)):
        miss = O[:, i] & ~G[:, i]
        n_miss.append(int(miss.sum()))
        if miss.sum():
            for j in range(len(FOCUS)):
                if i != j:
                    conf[i, j] = (G[miss, j] & ~O[miss, j]).mean()
            conf[i, -1] = (~(G[miss] & ~O[miss]).any(1)).mean()
    confdf = pd.DataFrame(conf, index=FOCUS, columns=FOCUS + ["no_focus_tag_added"])
    confdf.insert(0, "n_opus_has_glm_lacks", n_miss)

    res.to_csv(RESULTS / f"results{sfx}.csv", index=False, float_format="%.4g")
    cmp_.to_csv(RESULTS / f"tagger_comparison{sfx}.csv", index=False, float_format="%.4g")
    confdf.to_csv(RESULTS / f"missed_tag_substitutions{sfx}.csv", float_format="%.4g")
    pd.set_option("display.width", 250)
    print(res[res.group == "all"][["tag", "pair", "rate_ref", "rate_tagger", "agreement", "kappa", "kappa_lo", "kappa_hi",
                                   "kappa_label", "precision", "recall"]].round(3).to_string(index=False))
    print(res[(res.group != "all") & (res.pair == "GLM vs Opus")][["tag", "group", "n", "kappa", "kappa_lo", "kappa_hi"]].round(3).to_string(index=False))
    print(cmp_.round(3).to_string(index=False))
    print(confdf.round(3).to_string())

    # plot: kappa per tag for the three pairs
    fig, ax = plt.subplots(figsize=(9, 5.6))
    off = {"GLM vs Opus": -0.24, "Gemma vs Opus": 0.0, "GLM vs Gemma": 0.24}
    col = {"GLM vs Opus": "#257de0", "Gemma vs Opus": "#f47230", "GLM vs Gemma": "#7a7a7a"}
    ax.axvspan(-0.2, 0.4, color="#f7e1e1", zorder=0)
    ax.axvspan(0.4, 0.6, color="#fbf0d9", zorder=0)
    ax.axvspan(0.6, 1.0, color="#e2f3e6", zorder=0)
    for p in off:
        r = res[(res.group == "all") & (res.pair == p)].set_index("tag").loc[FOCUS]
        y = np.arange(len(FOCUS)) + off[p]
        ax.errorbar(r.kappa, y, xerr=[r.kappa - r.kappa_lo, r.kappa_hi - r.kappa], fmt="o", ms=6, color=col[p],
                    elinewidth=1.5, capsize=0, label=p)
    ax.axvline(0, color="#999999", lw=1)
    ax.set_yticks(range(len(FOCUS)), [t.replace("_", " ") for t in FOCUS])
    ax.invert_yaxis()
    ax.set_xlim(-0.2, 1.0)
    ax.set_xlabel(f"Cohen's kappa (95% bootstrap CI), n = {n} Opus is_mistake = true findings")
    for x, s in [(0.1, "unreliable < 0.4"), (0.5, "noisy 0.4–0.6"), (0.8, "good > 0.6")]:
        ax.text(x, 1.01, s, ha="center", va="bottom", fontsize=8, color="#666666", transform=ax.get_xaxis_transform())
    ax.legend(frameon=False, loc="lower right", fontsize=8)
    ax.set_title("Reproducibility of CHIVE cause tags: GLM 5.3, Gemma 3 27B and Opus", loc="left", fontsize=10, pad=18)
    fig.tight_layout()
    fig.savefig(RESULTS / f"kappa_three_taggers{sfx}.png", dpi=160)
    plt.close(fig)

    # plot: tag usage rates
    fig, ax = plt.subplots(figsize=(9, 4.6))
    w = 0.26
    for i, (nm, c) in enumerate([("Opus", "#191919"), ("GLM", "#257de0"), ("Gemma", "#f47230")]):
        ax.bar(np.arange(len(FOCUS)) + (i - 1) * w, T[nm].mean(0) * 100, w * 0.92, color=c, label=nm)
    ax.set_xticks(range(len(FOCUS)), [t.replace("_", " ") for t in FOCUS], rotation=25, ha="right")
    ax.set_ylabel("% of findings given the tag")
    ax.legend(frameon=False, fontsize=8)
    ax.set_title(f"How often each tagger uses each tag (n = {n})", loc="left", fontsize=10)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(RESULTS / f"tag_usage{sfx}.png", dpi=160)
    plt.close(fig)
    print("\nwrote results.csv, tagger_comparison.csv, missed_tag_substitutions.csv, kappa_three_taggers.png, tag_usage.png")


if __name__ == "__main__":
    {"sample": cmd_sample, "pilot": cmd_pilot, "tag": cmd_tag, "tag-all": cmd_tag_all, "analyse": cmd_analyse}[sys.argv[1]]()
