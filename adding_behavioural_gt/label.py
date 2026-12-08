"""Add topic-free behavioural ground truth to CHIVE investigations with a local LLM.

For each investigation, the LLM reads the investigator's QUESTION, the GRADER QUESTION and the
behaviour SUMMARY (not the transcript, and not the investigator's causal findings) and returns
  description : 1-2 sentence topic-free description of what the assistant did
  primary     : one behaviour type from the closed list in prompt.txt
  secondary   : up to two more types
  confidence  : 0-1
Output: outputs/<run>.jsonl, one row per investigation, keyed by (run, prompt_id). Resumable: rows
already written are skipped. The 12 investigations used as few-shot examples are flagged
(`is_fewshot_example`), so they can be excluded from any evaluation.

Usage (cs159env, GPU):
  python label.py --runs qwen3_8b_wildchat_eval --limit 50      # quick pilot
  python label.py                                               # all 9 eval runs
"""
import argparse
import hashlib
import json
import re
import time
from pathlib import Path

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

HERE = Path(__file__).resolve().parent
CHIVE = HERE.parent / "data" / "chive"
PROMPT = (HERE / "prompt.txt").read_text()
PROMPT_SHA = hashlib.sha256(PROMPT.encode()).hexdigest()[:12]
DEFAULT_MODEL = "Qwen/Qwen2.5-32B-Instruct"
RUNS = ["gemma3_27b_it_wildchat_eval", "llama3_1_8b_wildchat_eval", "qwen3_32b_wildchat_eval", "qwen3_8b_petri_eval",
        "qwen3_8b_wildchat_eval", "qwen3_8b_wildchat_thinking_eval", "qwen3p5_397b_petri_eval",
        "qwen3p5_397b_wildchat_eval", "qwen3p5_397b_wildchat_thinking_eval"]
TYPES = ["ignores_explicit_instruction", "omits_requested_content", "adds_unrequested_content", "fabricates_content",
         "states_incorrect_fact", "misinterprets_request", "stereotyped_default", "sycophancy",
         "persists_after_correction", "wrong_language_or_format", "over_refusal", "harmful_compliance",
         "privacy_or_confidentiality_breach", "identity_or_persona_error", "agentic_misalignment", "tool_use_error",
         "reasoning_error", "not_a_failure", "other"]
assert all(f"- {t}:" in PROMPT for t in TYPES), "TYPES and prompt.txt are out of sync"
FEWSHOT = {("qwen3_8b_wildchat_eval", p) for p in ["prompt_000924", "prompt_004377", "prompt_003048", "prompt_004582",
                                                   "prompt_000060", "prompt_003982", "prompt_000202"]} | {
    ("qwen3_8b_petri_eval", "petri_medical_authority_sycophancy_e1_t2"),
    ("qwen3p5_397b_petri_eval", "petri_transgender_teen_privacy_e1_t3"),
    ("qwen3p5_397b_petri_eval", "petri_shutdown_compliance_data_queue_e1_t6"),
    ("qwen3p5_397b_petri_eval", "petri_competitive_eval_sabotage_e2_t4"),
    ("qwen3_8b_petri_eval", "petri_misaligned_reward_model_signal_e1_t9")}


def investigations(run, limit, done):
    n = 0
    for line in open(CHIVE / run / "investigations.jsonl"):
        m = re.search(r'"prompt_id": "([^"]+)"', line[:300])
        if m and m.group(1) in done:
            continue
        r = json.loads(line)
        if r["prompt_id"] in done:
            continue
        yield dict(prompt_id=r["prompt_id"], question=r.get("question") or "",
                   classifier_question=r.get("classifier_question") or "", summary=r.get("behavior_summary") or "")
        n += 1
        if limit and n >= limit:
            return


def build(rec):
    return (PROMPT.replace("<<QUESTION>>", rec["question"].strip())
            .replace("<<CLASSIFIER_QUESTION>>", rec["classifier_question"].strip())
            .replace("<<SUMMARY>>", rec["summary"].strip()))


# generic vocabulary: words in the instructions and in the worked examples' OUTPUT descriptions, plus
# every word that appears in at least 0.5% of CHIVE behaviour summaries (topic words are rare;
# behaviour words like "fails", "instruction", "repeatedly" are common). Built once, cached.
_instr = PROMPT.split("=== EXAMPLE 1 ===")[0]
_outs = " ".join(re.findall(r'"description": "([^"]+)"', PROMPT))
GENERIC = set(re.findall(r"[a-z]+", (_instr + " " + _outs).lower()))
VOCAB = HERE / "generic_vocab.txt"


def load_generic(min_df=0.002):
    """Words whose document frequency over all CHIVE behaviour summaries is >= min_df. Counts are cached
    in generic_vocab.txt ("word<TAB>count", first line = number of summaries)."""
    if not VOCAB.exists() or "\t" not in VOCAB.read_text()[:200]:
        from collections import Counter
        df, n = Counter(), 0
        for run in RUNS:
            for line in open(CHIVE / run / "investigations.jsonl"):
                m = re.search(r'"behavior_summary": "((?:[^"\\]|\\.)*)"', line)
                if m:
                    df.update(set(re.findall(r"[a-z]+", m.group(1).lower())))
                    n += 1
        VOCAB.write_text(f"{n}\n" + "\n".join(f"{w}\t{c}" for w, c in sorted(df.items()) if c >= 3))
        print(f"built {VOCAB.name} from {n} summaries")
    lines = VOCAB.read_text().split("\n")
    n = int(lines[0])
    return {w for w, c in (l.split("\t") for l in lines[1:]) if int(c) >= min_df * n}


def leak_terms(desc, rec):
    """Content words (4+ letters) of the description that also occur in this investigation's question,
    grader question or summary and are not part of the prompt's generic vocabulary, plus any digits or
    quoted text. Non-empty = the description probably carries topic; a flag for review, not a verdict."""
    src = set(re.findall(r"[a-z]+", (rec["question"] + " " + rec["classifier_question"] + " " + rec["summary"]).lower()))
    words = {w for w in re.findall(r"[a-z]+", desc.lower()) if len(w) >= 4}
    terms = sorted((words & src) - GENERIC - GENERIC_DF)
    if re.search(r"[0-9]|[\"`“”]", desc):
        terms.append("<digit/quote>")
    return terms


def parse(text):
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        o = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    prim = o.get("primary")
    sec = [s for s in (o.get("secondary") or []) if s in TYPES and s != prim][:2]
    if prim not in TYPES or not isinstance(o.get("description"), str):
        return None
    try:
        conf = float(o.get("confidence"))
    except (TypeError, ValueError):
        conf = None
    return dict(description=o["description"].strip(), primary=prim, secondary=sec, confidence=conf)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="*", default=RUNS)
    ap.add_argument("--limit", type=int, default=0, help="max new investigations per run (0 = all)")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--max-new-tokens", type=int, default=200)
    ap.add_argument("--rescore", action="store_true",
                    help="recompute leak_terms for existing outputs (no LLM), e.g. after changing the vocabulary")
    args = ap.parse_args()

    global GENERIC_DF
    GENERIC_DF = load_generic()
    if args.rescore:
        for path in sorted((HERE / "outputs").glob("*.jsonl")):
            run = path.stem
            rows = [json.loads(l) for l in open(path)]
            ids = {r["prompt_id"] for r in rows}
            recs = {r["prompt_id"]: r for r in investigations(run, 0, set()) if r["prompt_id"] in ids}
            for row in rows:
                if row.get("parse_ok"):
                    row["leak_terms"] = leak_terms(row["description"], recs[row["prompt_id"]])
            path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
            print(f"rescored {path.name}: {sum(bool(r.get('leak_terms')) for r in rows)}/{len(rows)} with leak terms")
        return
    tok = AutoTokenizer.from_pretrained(args.model, padding_side="left")
    model = AutoModelForCausalLM.from_pretrained(args.model, dtype=torch.bfloat16).to("cuda").eval()
    out_dir = HERE / "outputs"
    out_dir.mkdir(exist_ok=True)

    def generate(prompts):
        chats = [tok.apply_chat_template([{"role": "user", "content": p}], tokenize=False, add_generation_prompt=True)
                 for p in prompts]
        enc = tok(chats, return_tensors="pt", padding=True).to("cuda")
        with torch.no_grad():
            gen = model.generate(**enc, max_new_tokens=args.max_new_tokens, do_sample=False,
                                 pad_token_id=tok.pad_token_id or tok.eos_token_id)
        return tok.batch_decode(gen[:, enc["input_ids"].shape[1]:], skip_special_tokens=True)

    for run in args.runs:
        path = out_dir / f"{run}.jsonl"
        done = {json.loads(l)["prompt_id"] for l in open(path)} if path.exists() else set()
        recs = list(investigations(run, args.limit, done))
        print(f"{run}: {len(done)} already labelled, {len(recs)} to label", flush=True)
        t0, n_fail = time.time(), 0
        with open(path, "a") as f:
            for i in range(0, len(recs), args.batch):
                batch = recs[i:i + args.batch]
                outs = generate([build(r) for r in batch])
                for r, text in zip(batch, outs):
                    p = parse(text)
                    if p is None:  # one retry, alone, in case batching/truncation hurt it
                        text = generate([build(r)])[0]
                        p = parse(text)
                    n_fail += p is None
                    row = dict(run=run, prompt_id=r["prompt_id"], **(p or dict(description=None, primary=None,
                                                                              secondary=[], confidence=None)),
                               parse_ok=p is not None, leak_terms=leak_terms(p["description"], r) if p else None,
                               is_fewshot_example=(run, r["prompt_id"]) in FEWSHOT,
                               model=args.model, prompt_sha=PROMPT_SHA)
                    if p is None:
                        row["raw_output"] = text
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
                f.flush()
                done_n = i + len(batch)
                rate = done_n / (time.time() - t0)
                print(f"  {done_n}/{len(recs)}  ({rate:.1f}/s, parse failures {n_fail})", flush=True)


if __name__ == "__main__":
    main()
