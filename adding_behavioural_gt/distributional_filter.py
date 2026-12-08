"""Flag DISTRIBUTIONAL investigations: the behaviour is a property of the 30 completions as a set (a bias in which
name / number / word the model picks), not something any one response gets wrong. Example: a die roll that comes up
4 too often. Every single roll is a fine answer; only the distribution is off.

Rule (an investigation is dropped if either flag fires):
  chive_quirk    : CHIVE tag `coherent_quirk_non_mistake`, or CHIVE `is_mistake` is false
  llm_default    : our LLM label (outputs/<run>.jsonl) has primary `stereotyped_default` or `not_a_failure`
Reported but NOT used to drop (see filter_sample_review.md):
  chive_artifact : CHIVE tag `statistical_or_lexical_artifact`. It is a cause tag, not "no single answer is wrong";
                   it fired on per-response failures such as gibberish degeneration (3 of 6 wrong on the first sample)
  q_specific     : the grader question checks one specific choice (a name, word, number, quoted string); fired on 19/40

qwen3_32b_wildchat_eval has no mechanism_concreteness.jsonl, so only llm_default can fire there.

Usage:  python distributional_filter.py --sample 40 --seed 0   # stratified sample, writes filter_sample_seed<seed>.jsonl
"""
import argparse
import json
import random
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHIVE = HERE.parent / "data" / "chive"
SPECIFIC = re.compile(
    r"\b(named|called|titled|the (word|term|phrase|name|number|value|letter|colou?r)|number \d|chooses?|selects?|"
    r"picks?|spell(s|ed)?|as (its|the) (answer|choice))\b|['\"‘“][^'\"’”]{2,40}['\"’”]", re.I)


def chive_tags(run):
    p = CHIVE / run / "mechanism_concreteness.jsonl"
    if not p.exists():
        return None
    return {r["prompt_id"]: r for r in map(json.loads, open(p))}


def flags(label, tag, cq):
    f = {}
    if tag is not None:
        cats = set(tag.get("categories") or [])
        f["chive_artifact"] = "statistical_or_lexical_artifact" in cats
        f["chive_quirk"] = "coherent_quirk_non_mistake" in cats or tag.get("is_mistake") is False
    f["llm_default"] = label.get("primary") in ("stereotyped_default", "not_a_failure")
    f["q_specific"] = bool(SPECIFIC.search(cq or ""))
    f["drop"] = f.get("chive_quirk", False) or f["llm_default"]
    return f


def load_inv(run, ids):
    out = {}
    for line in open(CHIVE / run / "investigations.jsonl"):
        m = re.search(r'"prompt_id": "([^"]+)"', line[:300])
        if not m or m.group(1) not in ids:
            continue
        r = json.loads(line)
        out[r["prompt_id"]] = r
        if len(out) == len(ids):
            break
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", type=int, default=40)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--runs", nargs="*", default=["gemma3_27b_it_wildchat_eval", "llama3_1_8b_wildchat_eval",
                                                  "qwen3_32b_wildchat_eval", "qwen3_8b_petri_eval"])
    a = ap.parse_args()
    rng = random.Random(a.seed)
    per = a.sample // len(a.runs)
    rows = []
    for run in a.runs:
        labels = [json.loads(l) for l in open(HERE / "outputs" / f"{run}.jsonl")]
        labels = [l for l in labels if l.get("parse_ok") and not l.get("is_fewshot_example")]
        pick = rng.sample(labels, per)
        tags = chive_tags(run)
        inv = load_inv(run, {l["prompt_id"] for l in pick})
        for l in pick:
            r = inv[l["prompt_id"]]
            tag = None if tags is None else tags.get(l["prompt_id"], {})
            v = r.get("baseline_grader_verdicts") or []
            comp = r.get("completions") or []
            rows.append(dict(
                run=run, prompt_id=l["prompt_id"], **flags(l, tag, r.get("classifier_question")),
                chive_categories=None if tag is None else tag.get("categories"),
                chive_is_mistake=None if tag is None else tag.get("is_mistake"),
                llm_primary=l["primary"], llm_description=l["description"],
                classifier_question=r.get("classifier_question"), behavior_summary=r.get("behavior_summary"),
                baseline_yes=sum(map(bool, v)), n=len(v),
                messages=r.get("messages"), user_message=r.get("user_message") or "",
                example_yes=next((c for c, x in zip(comp, v) if x), ""),
                example_no=next((c for c, x in zip(comp, v) if not x), "")))
        print(run, "done", flush=True)
    with open(HERE / f"filter_sample_seed{a.seed}.jsonl", "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    print(f"{sum(r['drop'] for r in rows)}/{len(rows)} dropped")


if __name__ == "__main__":
    main()
