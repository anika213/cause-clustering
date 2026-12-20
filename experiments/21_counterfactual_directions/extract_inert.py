"""Experiment 21, step 1b: activations of INERT counterfactual prompts (the control).

The effective edits' differences (original - edited) share one big direction that is there whichever way the
failure moved, i.e. it marks "the investigator rewrote part of the prompt", not the failure. Inert edits
(the investigator changed the prompt and the failure rate moved by <= MAX_INERT) carry that editing signal
without the failure, so  effective - inert  cancels it.

Per finding with effective pairs: up to K_INERT inert experiments, those whose prompt-length change is closest
to the mean length change of the finding's effective pairs. Writes inert_pairs.jsonl and cache/inert_acts.npz.
"""
import json

import numpy as np
import torch

from extract import HERE, INV, MAX_PROMPT_TOK, failure_flags, last_token_acts
from qwen_common import LAYERS, load_model, load_records

K_INERT = 1
MAX_INERT = 0.1
OUT = HERE / "cache" / "inert_acts.npz"


@torch.no_grad()
def main():
    tok, model = load_model()
    R = load_records()
    idx = {r["prompt_id"]: i for i, r in enumerate(R)}
    eff = {}
    for line in open(HERE / "pairs.jsonl"):
        p = json.loads(line)
        eff.setdefault(p["prompt_id"], []).append(p)
    pairs, seen = [], set()
    for line in open(INV):
        pid = line[:300].split('"prompt_id": "')[1].split('"')[0]
        if pid not in eff or pid in seen:
            continue
        seen.add(pid)
        inv = json.loads(line)
        rec = R[idx[pid]]
        flip = rec["response_selection"] != "first_grader_yes"
        f0 = np.mean(failure_flags(inv["baseline_grader_verdicts"], flip))
        n_orig = eff[pid][0]["n_orig"]
        target = np.mean([np.log(n_orig) - np.log(p["n_cf"]) for p in eff[pid]])
        cands = []
        for e in inv["experiment_log"]:
            if not e["messages"] or e["messages"][-1]["role"] != "user":
                continue
            f1 = np.mean(failure_flags(e["grader_verdicts"], flip))
            if abs(f0 - f1) > MAX_INERT:
                continue
            ids = tok(tok.apply_chat_template(e["messages"], tokenize=False, add_generation_prompt=True,
                                              enable_thinking=False), add_special_tokens=False).input_ids
            if ids == tok(tok.apply_chat_template(inv["messages"], tokenize=False, add_generation_prompt=True,
                                                  enable_thinking=False), add_special_tokens=False).input_ids:
                continue   # not actually edited
            if len(ids) > MAX_PROMPT_TOK:
                continue
            dl = np.log(n_orig) - np.log(len(ids))
            cands.append((abs(dl - target), int(e["exp_num"]), f1, ids))
        cands.sort(key=lambda c: (c[0], c[1]))
        for _, num, f1, ids in cands[:K_INERT]:
            pairs.append(dict(rec=idx[pid], prompt_id=pid, cause=rec["cause"], exp_num=num, fail_orig=float(f0),
                              fail_cf=float(f1), delta=float(f0 - f1), n_orig=n_orig, n_cf=len(ids), _ids=ids))
    print(f"{len(pairs)} inert pairs from {len({p['rec'] for p in pairs})} of {len(eff)} findings", flush=True)
    with open(HERE / "inert_pairs.jsonl", "w") as f:
        for p in pairs:
            f.write(json.dumps({k: v for k, v in p.items() if k != "_ids"}) + "\n")

    acts = np.zeros((len(pairs), len(LAYERS), 4096), np.float16)
    done = np.zeros(len(pairs), bool)
    if OUT.exists():
        z = np.load(OUT)
        if z["acts"].shape == acts.shape:
            acts, done = z["acts"], z["done"]
    for j, p in enumerate(pairs):
        if done[j]:
            continue
        acts[j] = last_token_acts(model, p["_ids"])
        done[j] = True
        if j % 50 == 0 or j == len(pairs) - 1:
            np.savez(OUT, acts=acts, done=done)
            print(f"{done.sum()}/{len(pairs)}", flush=True)
            torch.mps.empty_cache()
    np.savez(OUT, acts=acts, done=done)


if __name__ == "__main__":
    main()
