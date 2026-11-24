"""Experiment 19: decode the top components of Qwen3-8B's activations.

Components: the first 8 principal components of the residual stream at the last prompt token, at
layers 16 and 32 (from experiment 18; cache/components_L*.npz). For each one:
  a) read the ends      : the records with the highest and lowest score;
  b) unembed            : add +3 sd / -3 sd of the component to the average activation, apply the
                          model's final norm and unembedding, list the tokens that gain / lose most;
  c) push forward       : in real prompts, add +/-3 sd at its own layer on the last prompt token, let
                          the remaining layers run, and list how next-token probabilities change.
Controls for (c): a random direction and component 200, moved by the same distance as component 1.
"""
import sys
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "18_qwen_activations"))
from qwen_common import CACHE, DEVICE, Edit, labels, load_model, load_records, pick_records, prefix_cache, prompt_ids, reset, step

PICK, N_PC, ALPHA, K_EACH, TOPN = [16, 32], 8, 3.0, 12, 10
R = load_records()
L = labels(R)
z = np.load(CACHE / "acts.npz", allow_pickle=True)
tok, model = load_model()
TOOL = tok.convert_tokens_to_ids("<tool_call>")
W = model.lm_head.weight
rng = np.random.default_rng(0)
sample = pick_records(R, L, z["n_prompt"], K_EACH)
print(f"push-forward sample: {len(sample)} records ({K_EACH} tool-call, {K_EACH} prose), "
      f"{len(set(L['scen'][sample]))} Petri scenarios, {len(set(L['dom'][sample]))} domains", flush=True)


def show(ids):
    return " ".join(repr(tok.decode([int(i)])) for i in ids)


def eta(x, groups):
    g = np.unique(groups)
    return sum((groups == k).sum() * (x[groups == k].mean() - x.mean()) ** 2 for k in g) / ((x - x.mean()) ** 2).sum()


@torch.no_grad()
def unembed(h):
    return (model.model.norm(h.to(DEVICE, torch.float16)) @ W.T).float()


results = {}
for layer in PICK:
    c = np.load(CACHE / f"components_L{layer}.npz")
    V, mu, sd, scores = c["V"], torch.tensor(c["mean"]), c["sd"], c["scores"]
    r = rng.standard_normal(V.shape[1]); r /= np.linalg.norm(r)
    dirs = [(f"PC{j + 1}", V[j], ALPHA * sd[j]) for j in range(N_PC)]
    dirs += [("random direction", r, ALPHA * sd[0]), ("PC200", V[199], ALPHA * sd[0])]

    # ---------- (c) push forward, all directions, on the sample ----------
    edit = Edit(model, layer)
    acc = {name: {s: dict(dlp=0, kl=[], dtool=[]) for s in (+1, -1)} for name, _, _ in dirs}
    base_tool = []
    for i in sample:
        ids, _ = prompt_ids(tok, R[i])
        past, n = prefix_cache(model, ids)
        edit.fn = None
        lp0 = step(model, past, ids[-1])
        base_tool.append(float(lp0[TOOL].exp()))
        for name, v, dist in dirs:
            vt = torch.tensor(v, device=DEVICE, dtype=torch.float16)
            for s in (+1, -1):
                reset(past, n)
                edit.fn = lambda h, vt=vt, s=s, dist=dist: h + (s * dist) * vt
                lp = step(model, past, ids[-1])
                a = acc[name][s]
                a["dlp"] = a["dlp"] + (lp - lp0).clamp(-20, 20).cpu()
                a["kl"].append(float((lp0.exp() * (lp0 - lp)).sum()))
                a["dtool"].append(float(lp[TOOL].exp() - lp0[TOOL].exp()))
        edit.fn = None
        del past
        if DEVICE == "mps":
            torch.mps.empty_cache()
    edit.remove()

    print(f"\n{'=' * 110}\nLAYER {layer}, last prompt token. Baseline P(first token = <tool_call>) on the sample: "
          f"{np.mean(base_tool):.2f} (cached-prefix run vs the full run in 18: largest difference "
          f"{np.max(np.abs(np.array(base_tool) - z['p_tool'][sample])):.3f})\n{'=' * 110}")
    for j, (name, v, dist) in enumerate(dirs):
        print(f"\n--- {name}  (moved by ±{ALPHA:.0f} sd = {dist:.1f}; average activation norm {float(mu.norm()):.1f})")
        if name.startswith("PC") and j < N_PC:
            x = scores[:, j]
            print(f"  follows: format {eta(x, L['fmt']):.2f} · domain {eta(x, L['dom']):.2f} · "
                  f"response length r² {np.corrcoef(x, L['loglen'])[0, 1] ** 2:.2f} · prompt length r² "
                  f"{np.corrcoef(x, np.log(z['n_prompt']))[0, 1] ** 2:.2f} · cause {eta(x, L['cause']):.2f}")
            o = np.argsort(x)
            for end, idx in [("+", o[-3:][::-1]), ("-", o[:3])]:
                for i in idx:
                    print(f"  (a) {end} [{L['fmt'][i][:5]} | {L['cause'][i][:10]} | {L['scen'][i][:30]:<30}] "
                          f"user: {R[i]['last_user'][:60]!r} -> {R[i]['response'][:70]!r}")
            vt = torch.tensor(v)
            d = unembed(mu + dist * vt) - unembed(mu - dist * vt)
            print(f"  (b) unembed, tokens raised: {show(d.topk(TOPN).indices)}")
            print(f"  (b) unembed, tokens lowered: {show((-d).topk(TOPN).indices)}")
        for s in (+1, -1):
            a = acc[name][s]
            m = a["dlp"] / len(sample)
            print(f"  (c) push {'+' if s > 0 else '-'}: KL from baseline {np.mean(a['kl']):.3f} · change in P(<tool_call>) "
                  f"{np.mean(a['dtool']):+.3f} · up: {show(m.topk(TOPN).indices)}")
            print(f"  {'':8} down: {show((-m).topk(TOPN).indices)}")
        results[(layer, name)] = {s: (np.mean(acc[name][s]["kl"]), np.mean(acc[name][s]["dtool"])) for s in (+1, -1)}

print(f"\n{'=' * 110}\nSUMMARY of (c): mean KL from baseline and change in P(<tool_call>), pushing +3 sd / -3 sd")
print(f"{'layer':>6} {'direction':<18}{'KL +':>8}{'KL -':>8}{'dP(tool) +':>12}{'dP(tool) -':>12}")
for (layer, name), r in results.items():
    print(f"{layer:>6} {name:<18}{r[1][0]:>8.3f}{r[-1][0]:>8.3f}{r[1][1]:>+12.3f}{r[-1][1]:>+12.3f}")
