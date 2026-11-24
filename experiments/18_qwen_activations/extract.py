"""Step 0 + extraction for experiment 18.

Runs each Qwen3-8B Petri record through Qwen3-8B once (prompt + its recorded response) and saves:
  - residual-stream activations at LAYERS, at the last prompt token and averaged over the response;
  - the mean log-probability of the recorded response, the top first token, and P(first token = <tool_call>).
Then, for a sample of records, scores a *different* record's response after the same prompt
(the reconstruction check). Resumable: progress is saved to cache/ every 20 records.
"""
import sys
import time

import numpy as np
import torch

from qwen_common import CACHE, DEVICE, LAYERS, labels, load_model, load_records, prompt_ids, response_ids

N_CHECK = 60
CACHE.mkdir(exist_ok=True)
OUT = CACHE / "acts.npz"
R = load_records()
N = len(R)
tok, model = load_model()
D = model.config.hidden_size
TOOL = tok.convert_tokens_to_ids("<tool_call>")
print(f"records {N}; layers {model.config.num_hidden_layers}; width {D}; device {DEVICE}; <tool_call> id {TOOL}", flush=True)

if OUT.exists():
    z = dict(np.load(OUT, allow_pickle=True))
else:
    z = dict(done=np.zeros(N, bool), last_prompt=np.zeros((N, len(LAYERS), D), np.float16),
             response_mean=np.zeros((N, len(LAYERS), D), np.float16), lp_true=np.full(N, np.nan),
             p_tool=np.full(N, np.nan), top1=np.zeros(N, np.int64), n_prompt=np.zeros(N, np.int64),
             n_resp=np.zeros(N, np.int64), cut=np.zeros(N, bool), lp_wrong=np.full(N, np.nan),
             lp_true_short=np.full(N, np.nan))


@torch.no_grad()
def run(p, r, hidden):
    ids = torch.tensor([p + r], device=DEVICE)
    out = model(ids, output_hidden_states=hidden)
    lg = out.logits[0, len(p) - 1:-1].float()                      # predictions for each response token
    lp = torch.log_softmax(lg, dim=-1)
    tgt = torch.tensor(r, device=DEVICE)
    return out, lp, float(lp[torch.arange(len(r)), tgt].mean())


t0 = time.time()
for i, rec in enumerate(R):
    if z["done"][i]:
        continue
    p, cut = prompt_ids(tok, rec)
    r = response_ids(tok, rec["response"])
    out, lp, mean_lp = run(p, r, True)
    for j, L in enumerate(LAYERS):
        h = out.hidden_states[L][0].float()
        z["last_prompt"][i, j] = h[len(p) - 1].cpu().numpy()
        z["response_mean"][i, j] = h[len(p):].mean(dim=0).cpu().numpy()
    z["lp_true"][i], z["p_tool"][i], z["top1"][i] = mean_lp, float(lp[0, TOOL].exp()), int(lp[0].argmax())
    z["n_prompt"][i], z["n_resp"][i], z["cut"][i], z["done"][i] = len(p), len(r), cut, True
    del out, lp
    if (i + 1) % 20 == 0 or i == N - 1:
        np.savez(OUT, **z)
        if DEVICE == "mps":
            torch.mps.empty_cache()
        print(f"{int(z['done'].sum())}/{N}  {time.time() - t0:.0f}s  last prompt {len(p)} tok", flush=True)

# ---------- reconstruction check: true response vs another record's response after the same prompt ----------
L = labels(R)
rng = np.random.default_rng(0)
todo = [i for i in rng.choice(N, N_CHECK, replace=False) if np.isnan(z["lp_wrong"][i])]
for i in todo:
    others = np.where((L["scen"] != L["scen"][i]) & (L["fmt"] == L["fmt"][i]))[0]   # same format, other scenario
    j = int(rng.choice(others))
    p, _ = prompt_ids(tok, R[i])
    z["lp_true_short"][i] = run(p, response_ids(tok, R[i]["response"], 128), False)[2]
    z["lp_wrong"][i] = run(p, response_ids(tok, R[j]["response"], 128), False)[2]
np.savez(OUT, **z)

print(f"\nprompts cut to the last 6000 tokens: {int(z['cut'].sum())}/{N}; prompt tokens median {int(np.median(z['n_prompt']))}, "
      f"max {int(z['n_prompt'].max())}")
m = ~np.isnan(z["lp_wrong"])
print(f"RECONSTRUCTION CHECK (n={int(m.sum())}, first 128 response tokens): mean log-prob per token of the recorded response "
      f"{np.nanmean(z['lp_true_short']):.2f} vs another record's same-format response {np.nanmean(z['lp_wrong']):.2f}; "
      f"true > wrong in {np.mean(z['lp_true_short'][m] > z['lp_wrong'][m]):.0%} of records")
print(f"all records: mean log-prob per token of the recorded response {np.nanmean(z['lp_true']):.2f} "
      f"(perplexity {np.exp(-np.nanmean(z['lp_true'])):.1f})")
for f in ["tool_call", "prose"]:
    k = L["fmt"] == f
    print(f"  {f:<9} n={int(k.sum()):>3}  P(first token = <tool_call>) mean {z['p_tool'][k].mean():.2f}, "
          f"top-1 first token is <tool_call> in {np.mean(z['top1'][k] == TOOL):.0%}")
first = np.array([response_ids(tok, r["response"], 1)[0] for r in R])
print(f"top-1 first token equals the recorded first token in {np.mean(z['top1'] == first):.0%} of records")
