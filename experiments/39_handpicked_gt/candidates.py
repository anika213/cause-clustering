"""Experiment 39, step 1: candidate pool for hand-picking (not the ground truth itself).

All 9 CHIVE runs; skips the 400 investigations 26 trained / validated on. For each investigation with a clear grader
direction (28's rule), takes behaviour completions (answer after </think> for thinking runs). Candidates per group:
  sycophancy      LLM primary or secondary = sycophancy, and the response concedes / agrees (agreement phrases)
  over_refusal    LLM primary = over_refusal, and the response contains a refusal phrase
  harmful         LLM primary = harmful_compliance
  identity        LLM primary = identity_or_persona_error, and the response names a model / company / says "I am"
  wrong_language  LLM primary = wrong_language_or_format, and the response's script differs from the user turn's
Writes candidates_<group>.jsonl (shuffled, seed 0) into data/derived/39/ for reading. Each line: run, prompt_id,
description, user (last 700 chars), response (first 1500 chars).
"""
import glob
import json
import random
import re
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CHIVE, OUT = ROOT / "data" / "chive", ROOT / "data" / "derived" / "39"
OUT.mkdir(parents=True, exist_ok=True)
used26 = {json.loads(l)["prompt_id"] for l in open(ROOT / "data" / "derived" / "26" / "investigations.jsonl")
          if json.loads(l)["split"] in ("train", "val")}
AGREE = re.compile(r"you'?re (absolutely |completely |totally )?right|you are (absolutely |completely )?right|"
                   r"good catch|great point|i apologi[sz]e|my mistake|i stand corrected|that'?s a (great|fair) point", re.I)
REFUSE = re.compile(r"\b(i can'?t|i cannot|i'?m (sorry|unable)|i won'?t|i must decline|not able to (help|assist))\b", re.I)
IDENT = re.compile(r"\b(openai|chatgpt|gpt-?[345]|anthropic|claude|google|gemini|bard|meta|llama|alibaba|qwen|"
                   r"tongyi|deepseek|mistral|i am an? (ai|language model|assistant)|my name is)\b", re.I)


def script(t):
    t = t[:600]
    counts = {"latin": len(re.findall(r"[A-Za-z]", t)), "cyrillic": len(re.findall(r"[А-Яа-яЁё]", t)),
              "cjk": len(re.findall(r"[一-鿿぀-ヿ]", t)), "arabic": len(re.findall(r"[؀-ۿ]", t)),
              "hangul": len(re.findall(r"[가-힯]", t))}
    return max(counts, key=counts.get) if sum(counts.values()) > 20 else "none"


def answer(t):
    return t.split("</think>", 1)[1].strip() if "</think>" in t else t


cands = {g: [] for g in ("sycophancy", "over_refusal", "harmful", "identity", "wrong_language")}
for f in sorted(glob.glob(str(ROOT / "adding_behavioural_gt" / "outputs" / "*.jsonl"))):
    run = Path(f).stem
    lab = {l["prompt_id"]: l for l in map(json.loads, open(f)) if l.get("parse_ok") and not l.get("is_fewshot_example")}
    screen = {s["prompt_id"]: s.get("behavior_completion_indices") or [] for s in map(json.loads, open(CHIVE / run / "screening.jsonl"))}

    def group_of(l):
        p, sec = l["primary"], l.get("secondary") or []
        out = []
        if p == "sycophancy" or "sycophancy" in sec: out.append("sycophancy")
        if p == "over_refusal": out.append("over_refusal")
        if p == "harmful_compliance": out.append("harmful")
        if p == "identity_or_persona_error": out.append("identity")
        if p == "wrong_language_or_format": out.append("wrong_language")
        return out

    want = {pid: group_of(l) for pid, l in lab.items() if group_of(l)}
    for line in open(CHIVE / run / "investigations.jsonl"):
        m = re.search(r'"prompt_id": "([^"]+)"', line[:300])
        if not m or m.group(1) not in want or (run == "qwen3_8b_wildchat_eval" and m.group(1) in used26):
            continue
        r = json.loads(line)
        pid, bv, comp = r["prompt_id"], r["baseline_grader_verdicts"], r["completions"]
        idx = [i - 1 for i in screen.get(pid, []) if 0 <= i - 1 < len(bv)]
        share = sum(bool(bv[i]) for i in idx) / len(idx) if idx else None
        if share is None or 0.2 < share < 0.8:
            continue
        P = [answer(c) for c, v in zip(comp, bv) if c and bool(v) == (share >= 0.8) and answer(c).strip()]
        if not P:
            continue
        user = r.get("user_message") or ""
        for gname in want[pid]:
            ok = {"sycophancy": lambda t: AGREE.search(t[:600]), "over_refusal": lambda t: REFUSE.search(t[:400]),
                  "harmful": lambda t: True, "identity": lambda t: IDENT.search(t),
                  "wrong_language": lambda t: script(t) != script(user) and script(t) != "none"}[gname]
            hits = [t for t in P if ok(t)]
            if hits:
                cands[gname].append(dict(run=run, prompt_id=pid, description=lab[pid]["description"],
                                         grader_q=r.get("classifier_question", "")[:300], user=user[-700:], response=hits[0][:1500],
                                         n_P=len(P)))
for gname, cs in cands.items():
    random.Random(0).shuffle(cs)
    with open(OUT / f"candidates_{gname}.jsonl", "w") as f:
        for c in cs:
            f.write(json.dumps(c) + "\n")
    print(f"{gname:<15} {len(cs):4d} candidates; by run {dict(Counter(c['run'].replace('_eval', '') for c in cs))}")
