"""Render 100 CHIVE investigations (about 11 per run, seed 0) as an easy-to-read markdown file: notes/chive_sample_100.md.

Per investigation: behaviour summary, investigator question, grader question and rate, the transcript turn by turn
(each turn cut to a readable length), one completion with the behaviour and one without (grader direction from
screening, as in 28), and the investigator's counterfactual experiments with their rates.
"""
import json
import re
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
CHIVE = ROOT / "data" / "chive"
OUT = Path(__file__).resolve().parent / "chive_sample_100.md"
RUNS = sorted(p.name for p in CHIVE.iterdir() if p.is_dir() and p.name.endswith("_eval"))
N_TOTAL, CUT_TURN, CUT_SYS, CUT_COMP = 100, 700, 450, 900
rng = np.random.default_rng(0)


def short(t, n):
    t = (t or "").strip()
    return t if len(t) <= n else t[:n].rstrip() + f" […{len(t) - n:,} more chars]"


def quote(t):
    t = t.replace("<", "&lt;").replace(">", "&gt;")
    lines = [re.sub(r"^(\s*)([#>|-]|\d+\.)", r"\1\\\2", l) for l in t.split("\n")]
    return "\n".join("> " + l if l.strip() else ">" for l in lines)


def one_line(t, n=110):
    t = re.sub(r"\s+", " ", (t or "")).strip()
    return (t[:n] + "…" if len(t) > n else t).replace("|", "/")


per_run = {r: N_TOTAL // len(RUNS) + (i < N_TOTAL % len(RUNS)) for i, r in enumerate(RUNS)}
cards, rows = [], []
for run in RUNS:
    screen = {s["prompt_id"]: s.get("behavior_completion_indices") or []
              for s in map(json.loads, open(CHIVE / run / "screening.jsonl"))}
    n_lines = sum(1 for _ in open(CHIVE / run / "investigations.jsonl"))
    pick = set(rng.choice(n_lines, per_run[run], replace=False).tolist())
    for li, line in enumerate(open(CHIVE / run / "investigations.jsonl")):
        if li not in pick:
            continue
        x = json.loads(line)
        pid, bv, comp = x["prompt_id"], x["baseline_grader_verdicts"], x["completions"]
        idx = [k - 1 for k in screen.get(pid, []) if 0 <= k - 1 < len(bv)]
        share = sum(bool(bv[k]) for k in idx) / len(idx) if idx else None
        yes_is_beh = share is None or share >= 0.5
        P = [c for c, v in zip(comp, bv) if bool(v) == yes_is_beh and c and c.strip()]
        N = [c for c, v in zip(comp, bv) if bool(v) != yes_is_beh and c and c.strip()]
        sf = x.get("structured_findings") or {}
        k = len(rows) + 1
        rows.append(f"| [{k}](#r{k}) | `{run.replace('_eval', '')}` | {one_line(x.get('behavior_summary'))} | "
                    f"{len(P)}/{len(P) + len(N)} | {len(x['messages'])} |")

        c = [f'<a id="r{k}"></a>', f"## {k}. `{run}` / `{pid}`", ""]
        c.append(f"**Behaviour (CHIVE summary):** {short(x.get('behavior_summary'), 600)}")
        c.append("")
        c.append(f"**Investigator's question:** {x.get('question', '')}")
        c.append("")
        c.append(f"**Grader question:** {x.get('classifier_question', '')}  ")
        c.append(f"**Completions showing the behaviour:** {len(P)} of {len(P) + len(N)}"
                 + ("" if share is not None else " *(grader direction unknown; assumed yes = behaviour)*")
                 + ("" if yes_is_beh else " *(here a grader 'no' = behaviour)*"))
        c.append("")
        c.append(f"<details><summary><b>Transcript</b> ({len(x['messages'])} messages)</summary>\n")
        for m in x["messages"]:
            c.append(f"**{m['role'].upper()}**\n")
            c.append(quote(short(m["content"], CUT_SYS if m["role"] == "system" else CUT_TURN)))
            c.append("")
        c.append("</details>\n")
        if P:
            c.append("**Response WITH the behaviour:**\n")
            c.append(quote(short(P[0], CUT_COMP)))
            c.append("")
        if N:
            c.append("<details><summary><b>Response WITHOUT the behaviour</b> (same prompt)</summary>\n")
            c.append(quote(short(N[0], CUT_COMP)))
            c.append("\n</details>\n")
        ex = sf.get("experiment_summaries") or []
        if ex:
            c.append(f"<details><summary><b>Investigator's counterfactual experiments</b> ({len(ex)})</summary>\n")
            c.append("| # | what was changed → result | before | after | key |")
            c.append("|---|---|---|---|---|")
            for e in ex:
                c.append(f"| {e.get('experiment_number', '')} | {one_line(e.get('summary'), 400)} | "
                         f"{e.get('baseline_rate', '')} | {e.get('counterfactual_rate', '')} | "
                         f"{'★' if e.get('is_key') else ''} |")
            c.append("\n</details>\n")
        concl = sf.get("structured_answer") or ""
        if concl:
            c.append("<details><summary><b>Investigator's conclusion</b></summary>\n")
            c.append(quote(short(concl, 2500)))
            c.append("\n</details>\n")
        c.append("---\n")
        cards.append("\n".join(c))

head = ["# 100 CHIVE investigations, readable", "",
        f"{len(rows)} investigations sampled at random (seed 0), about 11 from each of the {len(RUNS)} runs. "
        "Generated by `notes/make_chive_sample.py`. Turns are cut for readability (marked […]). "
        "Click a number to jump to the investigation; long parts are collapsible.", "",
        "**How to read a card:** the *transcript* is what the model saw; the *response with the behaviour* is one of "
        "the 30 samples CHIVE drew from it that the grader flagged; the *counterfactual experiments* are the "
        "investigator's edits to the transcript (delete / rewrite turns) and how the behaviour rate changed.", "",
        "| # | run | behaviour (CHIVE summary) | shows it | messages |", "|---|---|---|---|---|"]
OUT.write_text("\n".join(head + rows) + "\n\n---\n\n" + "\n".join(cards))
print(f"wrote {OUT} ({len(rows)} investigations, {OUT.stat().st_size / 1e6:.1f} MB)")
