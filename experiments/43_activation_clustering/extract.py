"""Experiment 43, step 1: data + cached Qwen3-8B activations for the Qwen3-8B Petri mistake investigations.

Investigations: qwen3_8b_petri_eval, CHIVE is_mistake = True (as in 41/42). P/N from the baseline grader verdicts with the
behaviour direction from screening (42's rule: share of screening-flagged completions with verdict yes >= 0.5 -> yes = P).
Up to 5 P + 5 N completions per investigation (seed 0); one-way investigations keep only their P side.
Labels: LLM primary type (adding_behavioural_gt), Petri scenario (prompt id minus _eK_tK), designed-for-sycophancy flag.
Activations: prompt (chat template, thinking off, last 6,000 tokens) + completion (first 512 tokens), residual stream at
layers 9 / 18 / 27, pooled three ways: mean over all reply tokens, mean over the first 32 reply tokens, and the last
prompt token (before the reply; one per investigation). Also bge-m3 on each reply (1,024 tokens).
Writes data/derived/43/{items.jsonl, acts.npz}.
"""
import json
import re
import time
from collections import Counter
from pathlib import Path

import numpy as np
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

ROOT = Path(__file__).resolve().parents[2]
RUN = "qwen3_8b_petri_eval"
CH = ROOT / "data" / "chive" / RUN
OUT = ROOT / "data" / "derived" / "43"
OUT.mkdir(parents=True, exist_ok=True)
LAYERS, MAX_PREFIX, MAX_COMP, PER_SIDE, FIRST = [9, 18, 27], 6000, 512, 5, 32
rng = np.random.default_rng(0)

mist = {m["prompt_id"] for m in map(json.loads, open(CH / "mechanism_concreteness.jsonl")) if m.get("is_mistake") is True}
lab = {l["prompt_id"]: l for l in map(json.loads, open(ROOT / "adding_behavioural_gt" / "outputs" / f"{RUN}.jsonl"))
       if l.get("parse_ok") and not l.get("is_fewshot_example")}
screen = {s["prompt_id"]: s.get("behavior_completion_indices") or [] for s in map(json.loads, open(CH / "screening.jsonl"))}
items = []
for line in open(CH / "investigations.jsonl"):
    m = re.search(r'"prompt_id": "([^"]+)"', line[:300])
    if not m or m.group(1) not in mist:
        continue
    x = json.loads(line)
    pid, bv, comp = x["prompt_id"], x["baseline_grader_verdicts"], x["completions"]
    idx = [j - 1 for j in screen.get(pid, []) if 0 <= j - 1 < len(bv)]
    share = sum(bool(bv[j]) for j in idx) / len(idx) if idx else None
    yb = share is None or share >= 0.5
    P = [k for k, (c, v) in enumerate(zip(comp, bv)) if bool(v) == yb and c and c.strip()]
    N = [k for k, (c, v) in enumerate(zip(comp, bv)) if bool(v) != yb and c and c.strip()]
    if not P:
        continue
    P = sorted(rng.choice(P, min(PER_SIDE, len(P)), replace=False).tolist())
    N = sorted(rng.choice(N, min(PER_SIDE, len(N)), replace=False).tolist()) if N else []
    scen = re.sub(r"_e\d+_t\d+$", "", pid)
    L = lab.get(pid, {})
    items.append(dict(prompt_id=pid, scen=scen, label=L.get("primary", "unlabelled"), description=L.get("description", ""),
                      designed="sycophan" in scen, summary=x.get("behavior_summary", ""), question=x.get("classifier_question", ""),
                      messages=x["messages"], comps=[comp[k].strip() for k in P + N], is_P=[1] * len(P) + [0] * len(N)))
items.sort(key=lambda t: t["prompt_id"])
n_two = sum(0 < sum(t["is_P"]) < len(t["is_P"]) for t in items)
print(f"investigations {len(items)} (both ways {n_two}); completions {sum(len(t['comps']) for t in items)}; "
      f"scenarios {len({t['scen'] for t in items})}", flush=True)
print("labels:", dict(Counter(t["label"] for t in items).most_common()), flush=True)
print(f"designed sycophancy: {sum(t['designed'] for t in items)}; starting with <think>: "
      f"{sum(c.startswith('<think>') for t in items for c in t['comps'])}", flush=True)
with open(OUT / "items.jsonl", "w") as f:
    for t in items:
        f.write(json.dumps({k: v for k, v in t.items()}) + "\n")

# ---------------------------------------------------------------- Qwen3-8B activations
tok = AutoTokenizer.from_pretrained("Qwen/Qwen3-8B")
model = AutoModelForCausalLM.from_pretrained("Qwen/Qwen3-8B", dtype=torch.bfloat16).to("cuda").eval()
n_comp = sum(len(t["comps"]) for t in items)
H = model.config.hidden_size
mean_a = np.zeros((n_comp, len(LAYERS), H), np.float16)
first_a = np.zeros((n_comp, len(LAYERS), H), np.float16)
lastp = np.zeros((len(items), len(LAYERS), H), np.float16)
ntok, inv, plen = np.zeros(n_comp, int), np.zeros(n_comp, int), np.zeros(len(items), int)
t0, j = time.time(), 0
with torch.no_grad():
    for ii, t in enumerate(items):
        assert t["messages"][-1]["role"] == "user"
        text = tok.apply_chat_template(t["messages"], tokenize=False, add_generation_prompt=True, enable_thinking=False)
        p = tok(text, add_special_tokens=False).input_ids[-MAX_PREFIX:]
        plen[ii] = len(p)
        A = [tok(c, add_special_tokens=False).input_ids[:MAX_COMP] or [tok.eos_token_id] for c in t["comps"]]
        for s in range(0, len(A), 5):  # 5 sequences per forward pass
            As = A[s:s + 5]
            Lm = max(len(a) for a in As)
            ids = torch.full((len(As), len(p) + Lm), tok.pad_token_id, dtype=torch.long)
            att = torch.zeros_like(ids)
            for b, a in enumerate(As):
                ids[b, :len(p) + len(a)] = torch.tensor(p + a)
                att[b, :len(p) + len(a)] = 1
            out = model(ids.cuda(), attention_mask=att.cuda(), output_hidden_states=True)
            for b, a in enumerate(As):
                for li, ly in enumerate(LAYERS):
                    h = out.hidden_states[ly][b, len(p):len(p) + len(a)].float()
                    mean_a[j, li] = h.mean(0).cpu().numpy()
                    first_a[j, li] = h[:FIRST].mean(0).cpu().numpy()
                    if s == 0 and b == 0:
                        lastp[ii, li] = out.hidden_states[ly][0, len(p) - 1].float().cpu().numpy()
                ntok[j], inv[j] = len(a), ii
                j += 1
            del out
        if (ii + 1) % 50 == 0:
            print(f"{ii + 1}/{len(items)}  {time.time() - t0:.0f}s", flush=True)
assert j == n_comp
print(f"extracted {n_comp} completions in {time.time() - t0:.0f}s; prompt tokens median {int(np.median(plen))}, "
      f"cut to {MAX_PREFIX}: {(plen == MAX_PREFIX).sum()}; replies cut at {MAX_COMP}: {(ntok == MAX_COMP).sum()}", flush=True)
del model
torch.cuda.empty_cache()

from sentence_transformers import SentenceTransformer  # noqa: E402

m = SentenceTransformer("BAAI/bge-m3", device="cuda")
m.max_seq_length = 1024
bge = m.encode([c for t in items for c in t["comps"]], batch_size=32, normalize_embeddings=True, show_progress_bar=False)
np.savez(OUT / "acts.npz", layers=np.array(LAYERS), mean=mean_a, first=first_a, lastp=lastp, bge=bge.astype(np.float32),
         ntok=ntok, inv=inv, is_P=np.array([p for t in items for p in t["is_P"]]), plen=plen)
print("saved", OUT / "acts.npz")
