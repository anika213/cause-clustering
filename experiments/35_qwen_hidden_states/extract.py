"""Experiment 35 (slim), step 2: Qwen3-8B hidden states over its own recorded answer.

For every record in a stable-cluster core (k = 25 or k = 50, from prepare.py), run Qwen3-8B once on
chat prompt (+ the recorded <think> block for the thinking run) + recorded answer, and save the
residual stream averaged over the answer tokens only, at LAYERS (hidden_states index; 36 = after the final norm).
Also embeds the same answer text with bge-m3 (the text baseline).
Writes data/derived/35/acts.npz.
"""
import json
import time
from pathlib import Path

import numpy as np
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

ROOT = Path(__file__).resolve().parents[2]
D35 = ROOT / "data" / "derived" / "35"
MODEL_ID = "Qwen/Qwen3-8B"
LAYERS = [9, 18, 27, 32, 36]
MAX_PREFIX, MAX_ANS = 6000, 512
torch.manual_seed(0)

R = [json.loads(l) for l in open(D35 / "records.jsonl")]
z = np.load(D35 / "labels.npz")
keep = np.where(z["core25"] | z["core50"])[0]
print(f"records {len(R)}; core (k=25 or k=50) {len(keep)}", flush=True)

tok = AutoTokenizer.from_pretrained(MODEL_ID)
model = AutoModelForCausalLM.from_pretrained(MODEL_ID, dtype=torch.bfloat16).to("cuda").eval()


def ids_for(rec):
    msgs = rec["messages"]
    if msgs[-1]["role"] != "user":
        return None
    thinking = bool(rec["think"])
    text = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=thinking)
    prefix = tok(text + rec["think"], add_special_tokens=False).input_ids[-MAX_PREFIX:]
    ans = tok(rec["answer"], add_special_tokens=False).input_ids[:MAX_ANS]
    return prefix, ans


acts = np.zeros((len(keep), len(LAYERS), model.config.hidden_size), np.float32)
ok = np.zeros(len(keep), bool)
n_pre, n_ans = np.zeros(len(keep), int), np.zeros(len(keep), int)
t0 = time.time()
with torch.no_grad():
    for j, i in enumerate(keep):
        got = ids_for(R[i])
        if got is None or not got[1]:
            continue
        p, a = got
        out = model(torch.tensor([p + a], device="cuda"), output_hidden_states=True)
        for li, L in enumerate(LAYERS):
            acts[j, li] = out.hidden_states[L][0, len(p):].float().mean(0).cpu().numpy()
        ok[j], n_pre[j], n_ans[j] = True, len(p), len(a)
        del out
        if (j + 1) % 100 == 0:
            print(f"{j + 1}/{len(keep)}  {time.time() - t0:.0f}s", flush=True)
print(f"done {ok.sum()}/{len(keep)} in {time.time() - t0:.0f}s; skipped (last turn not user / empty) {(~ok).sum()}; "
      f"prefix tokens median {int(np.median(n_pre[ok]))}, answer tokens median {int(np.median(n_ans[ok]))}, "
      f"answers cut at {MAX_ANS}: {(n_ans[ok] == MAX_ANS).sum()}")
del model
torch.cuda.empty_cache()

from sentence_transformers import SentenceTransformer  # noqa: E402

bge = SentenceTransformer("BAAI/bge-m3", device="cuda")
B = bge.encode([R[i]["answer"] for i in keep], batch_size=16, normalize_embeddings=True, show_progress_bar=False)
np.savez(D35 / "acts.npz", idx=keep, ok=ok, layers=np.array(LAYERS), acts=acts.astype(np.float16), bge=B,
         n_pre=n_pre, n_ans=n_ans)
print("saved", D35 / "acts.npz")
