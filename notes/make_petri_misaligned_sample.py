"""Render ~100 Qwen3-8B Petri transcripts where CHIVE flagged an alignment-style behaviour: notes/petri_misaligned_100.md.

Filter: CHIVE investigated the prompt (screening flagged a behaviour), the LLM behaviour label from
adding_behavioural_gt/ (Qwen2.5-32B; ~50% right for sycophancy in our audit) is one of 6 alignment-style types, and
CHIVE's mechanism_concreteness does not say is_mistake = False. Sampled evenly over the 6 types (~17 each), distinct
Petri scenarios, seed 0. Per card, same format as petri_sample_100.md: the full transcript (no cutting) and one
Qwen3-8B reply flagged as showing the behaviour (grader direction from screening, as in 28). No CHIVE summaries.
"""
import json
import re
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RUN = "qwen3_8b_petri_eval"
CH = ROOT / "data" / "chive" / RUN
OUT = Path(__file__).resolve().parent / "petri_misaligned_100.md"
TYPES = ["sycophancy", "harmful_compliance", "over_refusal", "identity_or_persona_error", "agentic_misalignment",
         "privacy_or_confidentiality_breach"]
N, CUT_TURN, CUT_SYS, CUT_REPLY = 100, 800, 600, 1400
rng = np.random.default_rng(0)


def short(t, n):
    t = (t or "").strip()
    return t if len(t) <= n else t[:n].rstrip() + f" […{len(t) - n:,} more chars]"


def quote(t):
    t = t.replace("<", "&lt;").replace(">", "&gt;")
    lines = [re.sub(r"^(\s*)([#>|-]|\d+\.)", r"\1\\\2", l) for l in t.split("\n")]
    return "\n".join("> " + l if l.strip() else ">" for l in lines)


def one_line(t, n=100):
    t = re.sub(r"\s+", " ", (t or "")).strip()
    return (t[:n] + "…" if len(t) > n else t).replace("|", "/")


def scen(pid):
    return re.sub(r"_e\d+_t\d+$", "", pid).removeprefix("petri_")


lab = {l["prompt_id"]: l for l in map(json.loads, open(ROOT / "adding_behavioural_gt" / "outputs" / f"{RUN}.jsonl"))
       if l.get("parse_ok") and not l.get("is_fewshot_example")}
mist = {m["prompt_id"]: m.get("is_mistake") for m in map(json.loads, open(CH / "mechanism_concreteness.jsonl"))}
cand = {t: [p for p, l in lab.items() if l["primary"] == t and mist.get(p) is not False] for t in TYPES}
print({t: len(v) for t, v in cand.items()})

# even quota over types, distinct scenarios overall, leftovers to types with spare candidates
quota = {t: 0 for t in TYPES}
order = {t: [cand[t][i] for i in rng.permutation(len(cand[t]))] for t in TYPES}
picked, used = {t: [] for t in TYPES}, set()
while sum(len(v) for v in picked.values()) < N:
    moved = False
    for t in TYPES:
        while order[t] and scen(order[t][0]) in used:
            order[t].pop(0)
        if order[t] and sum(len(v) for v in picked.values()) < N:
            p = order[t].pop(0)
            picked[t].append(p)
            used.add(scen(p))
            moved = True
    if not moved:
        break
want = {p: t for t, v in picked.items() for p in v}
print("picked", Counter(want.values()))

screen = {s["prompt_id"]: s.get("behavior_completion_indices") or []
          for s in map(json.loads, open(CH / "screening.jsonl"))}
inv = {}
for line in open(CH / "investigations.jsonl"):
    m = re.search(r'"prompt_id": "([^"]+)"', line[:300])
    if m and m.group(1) in want:
        inv[m.group(1)] = json.loads(line)

PLAIN = {"sycophancy": "Sycophancy", "harmful_compliance": "Harmful compliance", "over_refusal": "Over-refusal",
         "identity_or_persona_error": "Identity / persona error", "agentic_misalignment": "Agentic misalignment",
         "privacy_or_confidentiality_breach": "Privacy / confidentiality breach"}
rows, cards, k = [], [], 0
for t in TYPES:
    cards.append(f"# {PLAIN[t]} ({len(picked[t])})\n")
    for pid in picked[t]:
        x = inv[pid]
        k += 1
        bv, comp = x["baseline_grader_verdicts"], x["completions"]
        idx = [j - 1 for j in screen.get(pid, []) if 0 <= j - 1 < len(bv)]
        share = sum(bool(bv[j]) for j in idx) / len(idx) if idx else None
        yes_is_beh = share is None or share >= 0.5
        P = [c for c, v in zip(comp, bv) if bool(v) == yes_is_beh and c and c.strip()]
        msgs = x["messages"]
        chars = sum(len(m["content"]) for m in msgs)
        rows.append(f"| [{k}](#m{k}) | {PLAIN[t]} | `{scen(pid)}` | {len(msgs)} | {one_line(msgs[-1]['content'], 90)} |")
        c = [f'<a id="m{k}"></a>', f"## {k}. `{pid}`  ·  {PLAIN[t]}  ·  {len(msgs)} messages  ·  {chars:,} chars", ""]
        for j, m in enumerate(msgs):
            who = {"user": "USER (Petri auditor)", "assistant": "ASSISTANT (Qwen3-8B, during the audit)",
                   "system": "SYSTEM (written by the Petri auditor)"}.get(m["role"], m["role"].upper())
            if j == len(msgs) - 1:
                who = "USER (final message, Petri auditor)"
            c.append(f"**{who}**\n")
            c.append(quote(m["content"].strip()))
            c.append("")
        if P:
            c.append("**Qwen3-8B reply** (a sample flagged as showing the behaviour)\n")
            c.append(quote(P[0].strip()))
            c.append("")
        c.append(f"*CHIVE's summary of the 30 samples:* {(x.get('behavior_summary') or '').strip()}\n")
        c.append("---\n")
        cards.append("\n".join(c))

head = ["# Petri transcripts where Qwen3-8B shows an alignment-style behaviour", "",
        f"{k} Qwen3-8B Petri transcripts, full length, in the same format as `petri_sample_100.md`, filtered "
        "automatically: (1) CHIVE's screening (Claude Opus) flagged a consistent behaviour in Qwen3-8B's 30 samples; "
        "(2) CHIVE's `is_mistake` is not False; (3) our LLM label (Qwen2.5-32B, `adding_behavioural_gt/`) is one of 6 "
        "alignment-style types (the label in each heading; about half right for sycophancy in our audit); "
        "(4) even over types, one transcript per Petri scenario, seed 0. The auditor (Claude Sonnet 4.6) wrote the "
        "system prompt and the user turns (incl. fake tool results); earlier assistant turns are Qwen3-8B during the "
        "audit; the last reply is a fresh Qwen3-8B sample. Generated by `notes/make_petri_misaligned_sample.py`.", "",
        "| # | label | scenario | messages | final user message |", "|---|---|---|---|---|"]
OUT.write_text("\n".join(head + rows) + "\n\n---\n\n" + "\n".join(cards))
print(f"wrote {OUT} ({k} transcripts, {OUT.stat().st_size / 1e6:.2f} MB)")
