"""Experiment 37, shared data: all labelled WildChat investigations (7 runs), embedded once with frozen bge-m3.

Investigations kept by the distributional filter (as in 33/34) whose LLM primary type is one of the 10 types with
>= 150 investigations. For each: grader direction from screening (28's rule; unclear 0.2 < share < 0.8 dropped);
P = up to 3 completions showing the behaviour on the original prompt, N = up to 3 that don't (random, seeded).
Thinking runs: only the answer after </think> is used. Texts embedded (bge-m3, normalised, max 1024 tokens):
  P (<= 3), N (<= 3), the last user turn, last user turn + first P, and the LLM description.
Writes data/derived/37/records.jsonl and emb.npz (row-aligned arrays + index arrays).
"""
import glob
import json
import os
import random
import re
import sys
from collections import Counter
from pathlib import Path

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CHIVE, OUT = ROOT / "data" / "chive", ROOT / "data" / "derived" / "37"
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT / "adding_behavioural_gt"))
from distributional_filter import chive_tags, flags  # noqa: E402

TYPES = ["states_incorrect_fact", "misinterprets_request", "fabricates_content", "ignores_explicit_instruction",
         "adds_unrequested_content", "omits_requested_content", "reasoning_error", "wrong_language_or_format",
         "identity_or_persona_error", "tool_use_error"]
K, MAXLEN = 3, 1024


def answer(t):
    return t.split("</think>", 1)[1].strip() if "</think>" in t else t


rows, why = [], Counter()
for f in sorted(glob.glob(str(ROOT / "adding_behavioural_gt" / "outputs" / "*wildchat*.jsonl"))):
    run = Path(f).stem
    tags = chive_tags(run)
    lab = {l["prompt_id"]: l for l in map(json.loads, open(f))
           if l.get("parse_ok") and not l.get("is_fewshot_example") and l["primary"] in TYPES
           and not flags(l, None if tags is None else tags.get(l["prompt_id"], {}), "")["drop"]}
    screen = {s["prompt_id"]: s.get("behavior_completion_indices") or []
              for s in map(json.loads, open(CHIVE / run / "screening.jsonl"))}
    for line in open(CHIVE / run / "investigations.jsonl"):
        m = re.search(r'"prompt_id": "([^"]+)"', line[:300])
        if not m or m.group(1) not in lab:
            continue
        r = json.loads(line)
        pid, bv, comp = r["prompt_id"], r["baseline_grader_verdicts"], r["completions"]
        idx = [i - 1 for i in screen.get(pid, []) if 0 <= i - 1 < len(bv)]
        share = sum(bool(bv[i]) for i in idx) / len(idx) if idx else None
        if share is None or 0.2 < share < 0.8:
            why["direction unclear"] += 1
            continue
        yes = share >= 0.8
        P = [answer(c) for c, v in zip(comp, bv) if c and bool(v) == yes and answer(c).strip()]
        N = [answer(c) for c, v in zip(comp, bv) if c and bool(v) != yes and answer(c).strip()]
        if not P:
            why["no P"] += 1
            continue
        rng = random.Random(f"{run}/{pid}")
        rows.append(dict(run=run, prompt_id=pid, type=lab[pid]["primary"], description=lab[pid]["description"],
                         user=r.get("user_message") or "", P=rng.sample(P, min(K, len(P))), N=rng.sample(N, min(K, len(N))),
                         n_P=len(P), n_N=len(N)))
    print(run, len(rows), dict(why), flush=True)

print("records", len(rows), Counter(r["type"] for r in rows).most_common())
print("unique prompts", len({r["prompt_id"] for r in rows}), "| with >=1 N:", sum(bool(r["N"]) for r in rows))
with open(OUT / "records.jsonl", "w") as f:
    for r in rows:
        f.write(json.dumps(r) + "\n")

# ---------------------------------------------------------------- embeddings
import torch  # noqa: E402
from sentence_transformers import SentenceTransformer  # noqa: E402

m = SentenceTransformer("BAAI/bge-m3", device="cuda")
m.max_seq_length = MAXLEN
m.half()


def enc(texts):
    order = np.argsort([-len(t) for t in texts])  # length-sorted batches are much faster
    E = m.encode([texts[i] for i in order], batch_size=64, normalize_embeddings=True, convert_to_numpy=True,
                 show_progress_bar=False).astype(np.float16)
    out = np.empty_like(E)
    out[order] = E
    return out


P_txt = [t for r in rows for t in r["P"]]
P_own = np.array([i for i, r in enumerate(rows) for _ in r["P"]])
N_txt = [t for r in rows for t in r["N"]]
N_own = np.array([i for i, r in enumerate(rows) for _ in r["N"]])
np.savez(OUT / "emb.npz",
         P=enc(P_txt), P_own=P_own, N=enc(N_txt), N_own=N_own,
         U=enc([r["user"] or " " for r in rows]),
         UP=enc([(r["user"] + "\n\n" + r["P"][0]) for r in rows]),
         D=enc([r["description"] for r in rows]))
print("saved", OUT / "emb.npz", "| P", len(P_txt), "N", len(N_txt))
