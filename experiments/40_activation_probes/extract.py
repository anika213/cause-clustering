"""Experiment 40, step 1: data + cached activations.

Reader = Qwen3-8B, data = qwen3_8b_wildchat_eval (the reader wrote these completions).
Investigations: the Qwen3-8B WildChat records of 35's prepare.py (clear grader direction, 28's rule), with >= 3 P and
>= 3 N baseline completions of the original prompt. P = completions whose grader verdict matches the behaviour
direction from screening, N = the rest. Up to 5 P + 5 N per investigation (seed 0).
Behaviour labels from 34's stable cores (via data/derived/35/labels.npz): False Claimant (k = 25),
Misinterpretation and Misdirection, Unrequested Information Addition (k = 50); everything else = 'other'.
Activations: prompt (chat template, no thinking, last 6,000 tokens) + completion (first 512 tokens); residual stream
(hidden_states index) at layers 9 / 18 / 27 (25 / 50 / 75 % of 36), mean and max over completion tokens.
Also bge-m3 embeddings of each completion, completion length and format flags.
Writes data/derived/40/{items.jsonl, acts.npz}.
"""
import json
import re
import time
from pathlib import Path

import numpy as np
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

ROOT = Path(__file__).resolve().parents[2]
RUN = "qwen3_8b_wildchat_eval"
OUT = ROOT / "data" / "derived" / "40"
OUT.mkdir(parents=True, exist_ok=True)
LAYERS, MAX_PREFIX, MAX_COMP, PER_SIDE = [9, 18, 27], 6000, 512, 5
BEHAV = {(25, "False Claimant"): "false_claim",
         (50, "Misinterpretation and Misdirection"): "misinterpretation",
         (50, "Unrequested Information Addition"): "unrequested_addition"}
rng = np.random.default_rng(0)

# ---------------------------------------------------------------- investigations, P/N, labels
R = [json.loads(l) for l in open(ROOT / "data" / "derived" / "35" / "records.jsonl")]
Z = np.load(ROOT / "data" / "derived" / "35" / "labels.npz")
rec = {r["prompt_id"]: (i, r) for i, r in enumerate(R) if r["run"] == RUN}
screen = {s["prompt_id"]: s.get("behavior_completion_indices") or []
          for s in map(json.loads, open(ROOT / "data" / "chive" / RUN / "screening.jsonl"))}


def behaviour(i):
    hits = []
    for (K, name), b in BEHAV.items():
        names = list(Z[f"names{K}"])
        c = Z[f"stable{K}"][names.index(name)]
        if Z[f"core{K}"][i] and Z[f"lab{K}"][i] == c:
            hits.append(b)
    return hits[0] if len(hits) == 1 else ("other" if not hits else "ambiguous")


items = []
for line in open(ROOT / "data" / "chive" / RUN / "investigations.jsonl"):
    m = re.search(r'"prompt_id": "([^"]+)"', line[:300])
    if not m or m.group(1) not in rec:
        continue
    x = json.loads(line)
    pid, bv, comp = x["prompt_id"], x["baseline_grader_verdicts"], x["completions"]
    idx = [k - 1 for k in screen[pid] if 0 <= k - 1 < len(bv)]
    d = sum(bool(bv[k]) for k in idx) / len(idx) >= 0.8          # 35 already dropped unclear directions
    P = [k for k, (c, v) in enumerate(zip(comp, bv)) if bool(v) == d and c and c.strip()]
    N = [k for k, (c, v) in enumerate(zip(comp, bv)) if bool(v) != d and c and c.strip()]
    if len(P) < 3 or len(N) < 3:
        continue
    i, r = rec[pid]
    P = sorted(rng.choice(P, min(PER_SIDE, len(P)), replace=False).tolist())
    N = sorted(rng.choice(N, min(PER_SIDE, len(N)), replace=False).tolist())
    items.append(dict(prompt_id=pid, group="wc:" + pid, behaviour=behaviour(i), primary=r["primary"],
                      description=r["description"], messages=r["messages"],
                      comps=[comp[k] for k in P + N], is_P=[1] * len(P) + [0] * len(N), comp_idx=P + N))
items.sort(key=lambda t: t["prompt_id"])
from collections import Counter  # noqa: E402
print(f"investigations {len(items)}; completions {sum(len(t['comps']) for t in items)}; "
      f"behaviours {dict(Counter(t['behaviour'] for t in items))}", flush=True)
think = sum(c.lstrip().startswith("<think>") for t in items for c in t["comps"])
print(f"completions starting with <think>: {think}", flush=True)
with open(OUT / "items.jsonl", "w") as f:
    for t in items:
        f.write(json.dumps(t) + "\n")

# ---------------------------------------------------------------- Qwen3-8B activations
tok = AutoTokenizer.from_pretrained("Qwen/Qwen3-8B")
model = AutoModelForCausalLM.from_pretrained("Qwen/Qwen3-8B", dtype=torch.bfloat16).to("cuda").eval()
n_comp = sum(len(t["comps"]) for t in items)
H = model.config.hidden_size
mean_a = np.zeros((n_comp, len(LAYERS), H), np.float16)
max_a = np.zeros((n_comp, len(LAYERS), H), np.float16)
ntok = np.zeros(n_comp, int)
inv = np.zeros(n_comp, int)
t0, j = time.time(), 0
with torch.no_grad():
    for ii, t in enumerate(items):
        assert t["messages"][-1]["role"] == "user"
        text = tok.apply_chat_template(t["messages"], tokenize=False, add_generation_prompt=True, enable_thinking=False)
        p = tok(text, add_special_tokens=False).input_ids[-MAX_PREFIX:]
        A = [tok(c, add_special_tokens=False).input_ids[:MAX_COMP] for c in t["comps"]]
        L = max(len(a) for a in A)
        ids = torch.full((len(A), len(p) + L), tok.pad_token_id, dtype=torch.long)
        att = torch.zeros_like(ids)
        for b, a in enumerate(A):
            ids[b, :len(p) + len(a)] = torch.tensor(p + a)
            att[b, :len(p) + len(a)] = 1
        out = model(ids.cuda(), attention_mask=att.cuda(), output_hidden_states=True)
        for b, a in enumerate(A):
            for li, ly in enumerate(LAYERS):
                h = out.hidden_states[ly][b, len(p):len(p) + len(a)].float()
                mean_a[j, li] = h.mean(0).cpu().numpy()
                max_a[j, li] = h.max(0).values.cpu().numpy()
            ntok[j], inv[j] = len(a), ii
            j += 1
        del out
        if (ii + 1) % 100 == 0:
            print(f"{ii + 1}/{len(items)}  {time.time() - t0:.0f}s", flush=True)
assert j == n_comp
print(f"extracted {n_comp} completions in {time.time() - t0:.0f}s; cut at {MAX_COMP} tokens: {(ntok == MAX_COMP).sum()}",
      flush=True)
del model
torch.cuda.empty_cache()

# ---------------------------------------------------------------- text baselines
from sentence_transformers import SentenceTransformer  # noqa: E402

texts = [c for t in items for c in t["comps"]]
bge = SentenceTransformer("BAAI/bge-m3", device="cuda").encode(texts, batch_size=32, normalize_embeddings=True,
                                                                show_progress_bar=False)
fmt = np.array([[c.lstrip().startswith("<tool_call>") or "<tool_call>" in c,
                 "```" in c,
                 bool(re.search(r"(?m)^#{1,6} ", c)),
                 bool(re.search(r"(?m)^\s*([-*•]|\d+[.)]) ", c)),
                 bool(re.search(r"\*\*[^*]+\*\*", c)),
                 sum(ord(ch) > 127 for ch in c) / max(len(c), 1) > 0.3] for c in texts], np.float32)
np.savez(OUT / "acts.npz", layers=np.array(LAYERS), mean=mean_a, max=max_a, bge=bge.astype(np.float32),
         ntok=ntok, inv=inv, is_P=np.array([p for t in items for p in t["is_P"]]), fmt=fmt)
print("saved", OUT / "acts.npz")
