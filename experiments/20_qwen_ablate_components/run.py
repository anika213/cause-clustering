"""Experiment 20: remove a component of Qwen3-8B's activations and let it answer again.

Components: the first 4 principal components at layers 16 and 32 (last prompt token; from 18).
Edit      : at that layer, from the last prompt token onward (the token the components were fitted on,
            and every generated token after it), set the component to its average value:
            h <- h - ((h - mean) . v) v. Prompt tokens before it are untouched.
Controls  : a random direction and component 200, removed the same way.
Sample    : 15 tool-call + 15 prose records, spread over domains, prompts <= 3000 tokens.
Measures  : first-token KL from the unedited model; change in P(first token = <tool_call>); greedy
            continuation of 48 tokens: does the format flip, and how many tokens match the unedited
            continuation before the first difference. All continuations are saved to continuations.jsonl.
"""
import json
import sys
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "18_qwen_activations"))
from qwen_common import CACHE, DEVICE, Edit, labels, load_model, load_records, pick_records, prefix_cache, prompt_ids, reset, step

PICK, N_PC, K_EACH, N_NEW = [16, 32], 4, 15, 48
R = load_records()
L = labels(R)
z = np.load(CACHE / "acts.npz", allow_pickle=True)
tok, model = load_model()
TOOL = tok.convert_tokens_to_ids("<tool_call>")
EOS = {tok.eos_token_id, tok.convert_tokens_to_ids("<|im_end|>")}
rng = np.random.default_rng(0)
sample = pick_records(R, L, z["n_prompt"], K_EACH)
print(f"sample: {len(sample)} records, {len(set(L['scen'][sample]))} Petri scenarios, {len(set(L['dom'][sample]))} domains", flush=True)

variants = [("baseline", None, None, None)]
edits = {}
for layer in PICK:
    c = np.load(CACHE / f"components_L{layer}.npz")
    r = rng.standard_normal(c["V"].shape[1]); r /= np.linalg.norm(r)
    edits[layer] = Edit(model, layer)
    mu = torch.tensor(c["mean"], device=DEVICE, dtype=torch.float32)
    for name, v in [(f"PC{j + 1}", c["V"][j]) for j in range(N_PC)] + [("random", r), ("PC200", c["V"][199])]:
        variants.append((f"L{layer} {name}", layer, torch.tensor(v, device=DEVICE, dtype=torch.float32), mu))


def ablate(v, mu):
    def fn(h):
        hf = h.float()
        return (hf - ((hf - mu) @ v).unsqueeze(-1) * v).to(h.dtype)
    return fn


@torch.no_grad()
def generate(past, n, last, fn_layer):
    for e in edits.values():
        e.fn = None
    if fn_layer is not None:
        edits[fn_layer[0]].fn = fn_layer[1]
    reset(past, n)
    lp0 = step(model, past, last)
    out, t = [], int(lp0.argmax())
    for _ in range(N_NEW):
        out.append(t)
        if t in EOS:
            break
        t = int(step(model, past, t).argmax())
    for e in edits.values():
        e.fn = None
    return lp0, out


rows, log = [], open(HERE / "continuations.jsonl", "w")
for k, i in enumerate(sample):
    ids, _ = prompt_ids(tok, R[i])
    past, n = prefix_cache(model, ids)
    base_lp, base_out = None, None
    for name, layer, v, mu in variants:
        lp, out = generate(past, n, ids[-1], None if layer is None else (layer, ablate(v, mu)))
        if name == "baseline":
            base_lp, base_out = lp, out
        same = next((j for j, (a, b) in enumerate(zip(out, base_out)) if a != b), min(len(out), len(base_out)))
        row = dict(record=R[i]["id"], recorded_format=L["fmt"][i], domain=L["dom"][i], scenario=L["scen"][i], variant=name,
                   kl=float((base_lp.exp() * (base_lp - lp)).sum()), p_tool=float(lp[TOOL].exp()),
                   starts_tool=bool(out[0] == TOOL), same_prefix=same, n_tokens=len(out), text=tok.decode(out))
        rows.append(row)
        log.write(json.dumps(row) + "\n")
    del past
    if DEVICE == "mps":
        torch.mps.empty_cache()
    print(f"{k + 1}/{len(sample)} done", flush=True)
log.close()

base = {r["record"]: r for r in rows if r["variant"] == "baseline"}
print(f"\nBaseline (unedited model): starts with <tool_call> on "
      f"{np.mean([b['starts_tool'] for b in base.values() if b['recorded_format'] == 'tool_call']):.0%} of recorded tool-call "
      f"records and {np.mean([b['starts_tool'] for b in base.values() if b['recorded_format'] == 'prose']):.0%} of prose records")
print(f"\n{'variant':<14}{'KL (1st token)':>15}{'first token':>13}{'format':>9}{'tokens matching':>17}"
      f"{'P(tool) tool recs':>19}{'P(tool) prose recs':>20}")
print(f"{'':<14}{'':>15}{'changed':>13}{'flipped':>9}{'baseline (of 48)':>17}{'base -> edited':>19}{'base -> edited':>20}")
for name, *_ in variants[1:]:
    rs = [r for r in rows if r["variant"] == name]
    b = [base[r["record"]] for r in rs]
    first = np.mean([r["same_prefix"] == 0 for r in rs])
    flip = np.mean([r["starts_tool"] != x["starts_tool"] for r, x in zip(rs, b)])
    def pt(fmt_):
        k = [j for j, r in enumerate(rs) if r["recorded_format"] == fmt_]
        return f"{np.mean([b[j]['p_tool'] for j in k]):.2f} -> {np.mean([rs[j]['p_tool'] for j in k]):.2f}"
    print(f"{name:<14}{np.mean([r['kl'] for r in rs]):>15.3f}{first:>13.0%}{flip:>9.0%}"
          f"{np.mean([r['same_prefix'] for r in rs]):>17.1f}{pt('tool_call'):>19}{pt('prose'):>20}")

print("\nExamples (first 5 sampled records of each recorded format; 110 characters of each continuation):")
for f in ["tool_call", "prose"]:
    for rec in [r["record"] for r in rows if r["variant"] == "baseline" and r["recorded_format"] == f][:5]:
        print(f"\n[{f}] {rec}")
        for r in rows:
            if r["record"] == rec and (r["variant"] == "baseline" or r["same_prefix"] < 8):
                print(f"   {r['variant']:<12} same {r['same_prefix']:>2} | {r['text'][:110]!r}")
