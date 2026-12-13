"""Experiment 21, step 1: activations of CHIVE's counterfactual prompts.

For each of the 458 Qwen3-8B Petri findings, take up to K investigator experiments whose edit moved the
failure rate by >= MIN_DELTA (30 completions each, graded by CHIVE's grader), rebuild the edited prompt
with Qwen's chat template, and save the residual stream at the last prompt token (same layers and place
as 18's `last_prompt`). The original prompts' activations are reused from 18's cache (identical tokens,
checked below).

Writes cache/cf_acts.npz (resumable) and pairs.jsonl (metadata, no text).
Needs data/chive/qwen3_8b_petri_eval/investigations.jsonl (see tldr.md) and 18's cache.
"""
import json
import sys
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "18_qwen_activations"))
from qwen_common import DEVICE, LAYERS, MAX_PROMPT_TOK, ROOT, load_model, load_records, prompt_ids  # noqa: E402

INV = ROOT / "data" / "chive" / "qwen3_8b_petri_eval" / "investigations.jsonl"
OUT = HERE / "cache" / "cf_acts.npz"
PAIRS = HERE / "pairs.jsonl"
K = 3            # pairs per finding: the K experiments with the largest change in failure rate
MIN_DELTA = 0.3  # minimum |change in failure rate| (30 points), CHIVE's own "supported" threshold


def failure_flags(verdicts, flip):
    """CHIVE's grader answers a yes/no question. For most findings yes = the flagged behaviour; for the
    findings where no baseline completion is graded yes, the question asks for the correct behaviour
    (see build_petri_dataset.py), so failure = no."""
    return [bool(v) != flip for v in verdicts]


def build_pairs(R, tok):
    idx = {r["prompt_id"]: i for i, r in enumerate(R)}
    pairs, seen, fixes = [], set(), {}
    for line in open(INV):
        inv = json.loads(line)
        pid = inv["prompt_id"]
        if pid not in idx or pid in seen:
            continue
        seen.add(pid)
        i = idx[pid]
        rec = R[i]
        flip = rec["response_selection"] != "first_grader_yes"
        # The investigation keeps the true turn structure. 18 rebuilt turns by splitting the rendered text
        # on "User:" lines, which goes wrong when a message itself contains such a line (5 of 458 records);
        # those originals are recomputed here instead of taken from 18's cache.
        orig = tok(tok.apply_chat_template(inv["messages"], tokenize=False, add_generation_prompt=True,
                                           enable_thinking=False), add_special_tokens=False).input_ids
        if orig != prompt_ids(tok, rec)[0]:
            fixes[i] = orig
        f0 = failure_flags(inv["baseline_grader_verdicts"], flip)
        cands = []
        for e in inv["experiment_log"]:
            if not e["messages"] or e["messages"][-1]["role"] != "user":
                continue
            f1 = failure_flags(e["grader_verdicts"], flip)
            delta = np.mean(f0) - np.mean(f1)  # > 0: the edit reduced the failure
            if abs(delta) >= MIN_DELTA:
                cands.append((abs(delta), int(e["exp_num"]), delta, e, f1))
        cands.sort(key=lambda c: (-c[0], c[1]))
        for _, num, delta, e, f1 in cands[:K]:
            ids = tok(tok.apply_chat_template(e["messages"], tokenize=False, add_generation_prompt=True,
                                              enable_thinking=False), add_special_tokens=False).input_ids
            if len(ids) > MAX_PROMPT_TOK:
                continue
            pairs.append(dict(rec=i, prompt_id=pid, cause=rec["cause"], exp_num=num,
                              fail_orig=float(np.mean(f0)), fail_cf=float(np.mean(f1)), delta=float(delta),
                              n_orig=len(orig), n_cf=len(ids), edit=str(e.get("edit_record", ""))[:300],
                              _ids=ids))
    assert len(seen) == len(R), f"{len(R) - len(seen)} findings missing from investigations.jsonl"
    return pairs, fixes


def last_token_acts(model, ids):
    x = torch.tensor([ids], device=DEVICE)
    hs = model(input_ids=x, output_hidden_states=True, use_cache=False).hidden_states
    return torch.stack([hs[l][0, -1] for l in LAYERS]).float().cpu().numpy().astype(np.float16)


@torch.no_grad()
def main():
    tok, model = load_model()
    R = load_records()
    pairs, fixes = build_pairs(R, tok)
    print(f"{len(pairs)} pairs from {len({p['rec'] for p in pairs})} findings; "
          f"{len(fixes)} originals recomputed: {[R[i]['prompt_id'] for i in fixes]}", flush=True)
    fix_idx = np.array(sorted(fixes), int)
    fix_acts = np.stack([last_token_acts(model, fixes[i]) for i in fix_idx])
    OUT.parent.mkdir(exist_ok=True)
    np.savez(HERE / "cache" / "orig_fix.npz", idx=fix_idx, acts=fix_acts)
    with open(PAIRS, "w") as f:
        for p in pairs:
            f.write(json.dumps({k: v for k, v in p.items() if k != "_ids"}) + "\n")

    OUT.parent.mkdir(exist_ok=True)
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
            if DEVICE == "mps":
                torch.mps.empty_cache()
    np.savez(OUT, acts=acts, done=done)


if __name__ == "__main__":
    main()
