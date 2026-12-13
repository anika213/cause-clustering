"""Experiment 21, step 3: move the activation along a counterfactual direction and see if the failure fades.

For held-out findings (directions fitted on the other script-family folds), at layer L, from the last prompt
token onward:   h <- h - s * v,   v = a direction fitted from corrected counterfactual differences
(inert edit - effective edit, see run.py), s = the average projection of those differences on v (the typical
size of a real counterfactual edit along v). Findings without an inert edit are skipped.

Failure is measured without a judge, from CHIVE's own graded completions (temperature 1, 30 per prompt):
  pref = mean per-token log-prob of failing completions - same for non-failing completions,
both scored after the ORIGINAL prompt. Failing completions come from the original prompt's 30, non-failing ones
from the counterfactual experiment's 30. If the edit removes the cause, pref should drop.

Conditions: unedited; own cause's direction; each other cause's direction; the shared (all-cause) direction;
the raw shared direction (original - effective edit, mostly "was edited"); a random direction with the
own-cause shift; and, for scale, the real counterfactual prompt, unedited.

Run after extract.py:  ../../.venv/bin/python ablate.py   (about 2.5 h on an M-series Mac)
Writes ablation.jsonl and ablation.png.
"""
import json
import os
import sys

import matplotlib
import numpy as np
import torch

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from cf_common import (CAUSES, HERE, LAYERS, SHORT, corrected_diffs, directions, family_folds,  # noqa: E402
                       finding_means, load, load_inert, pair_diffs, unit)

sys.path.insert(0, str(HERE.parent / "18_qwen_activations"))
from qwen_common import DEVICE, ROOT, Edit, load_model, prefix_cache, reset  # noqa: E402

INV = ROOT / "data" / "chive" / "qwen3_8b_petri_eval" / "investigations.jsonl"
ABL_LAYERS = [16, 24]   # fixed in advance: middle layers (32 is the output-format layer, see 20)
N_EACH = int(os.environ.get("N_EACH", 10))   # findings per cause (set N_EACH=1 for a quick check)
N_COMP = 6              # failing and non-failing completions per finding
MAX_COMP_TOK = 96
MAX_PROMPT = 3000
rng = np.random.default_rng(0)

R, L, P, CF, ORIG = load()
IP, IA = load_inert()
HAS_INERT = {p["rec"] for p in IP}
rec = np.array([p["rec"] for p in P])
ids = np.unique(rec)
cause_f = L["cause"][ids]
fold_rec = family_folds(L["fam"])
fold_f = fold_rec[ids]
pos = {int(i): j for j, i in enumerate(ids)}

# ---------- choose findings: top pair reduces the failure, enough completions on both sides ----------
best = {}
for p in P:
    if p["delta"] > 0 and (p["rec"] not in best or p["delta"] > best[p["rec"]]["delta"]):
        best[p["rec"]] = p
want = {p["prompt_id"]: p for p in best.values() if p["n_orig"] <= MAX_PROMPT and p["rec"] in HAS_INERT}
inv = {}
for line in open(INV):
    head = line[:300]
    pid = head.split('"prompt_id": "')[1].split('"')[0]
    if pid in want and pid not in inv:
        r = json.loads(line)
        flip = R[want[pid]["rec"]]["response_selection"] != "first_grader_yes"
        e = next(x for x in r["experiment_log"] if int(x["exp_num"]) == want[pid]["exp_num"])
        fail = [c for c, v in zip(r["completions"], r["baseline_grader_verdicts"]) if bool(v) != flip]
        ok = [c for c, v in zip(e["completions"], e["grader_verdicts"]) if bool(v) == flip]
        if len(fail) >= N_COMP and len(ok) >= N_COMP:
            inv[pid] = dict(orig=r["messages"], cf=e["messages"], fail=fail[:N_COMP], ok=ok[:N_COMP])

chosen = []
for c in CAUSES:
    cand = [want[pid] for pid in inv if want[pid]["cause"] == c]
    cand = [cand[j] for j in rng.permutation(len(cand))]
    used, pick = set(), []
    for p in cand:                       # one finding per Petri scenario first, then fill
        if L["scen"][p["rec"]] not in used:
            pick.append(p)
            used.add(L["scen"][p["rec"]])
    pick += [p for p in cand if p not in pick]
    chosen += pick[:N_EACH]
print({SHORT[c]: sum(p["cause"] == c for p in chosen) for c in CAUSES}, flush=True)

# ---------- directions per held-out fold ----------
# Cause and shared directions come from the corrected differences (inert edit - effective edit). The raw shared
# direction (original - effective edit) is kept as "edit": it mostly marks that the prompt was rewritten.
DIRS = {}
for layer in ABL_LAYERS:
    li = LAYERS.index(layer)
    keep, Dc = corrected_diffs(P, CF, IP, IA, li)
    ids_c = np.unique(rec[keep])
    Dbar_c = np.stack([Dc[rec[keep] == i].mean(0) for i in ids_c])
    cause_c, fold_c = L["cause"][ids_c], fold_rec[ids_c]
    Dpair = pair_diffs(P, CF, ORIG, li)
    _, Draw = finding_means(P, Dpair, len(R))
    sg, fold_p = np.sign([p["delta"] for p in P]), fold_rec[rec]
    for k in range(fold_f.max() + 1):
        DIRS[layer, k] = directions(Dbar_c, cause_c, fold_c != k)
        DIRS[layer, k]["edit"] = directions(Draw, cause_f, fold_f != k)["generic"]
        # balanced: mean of failure-reducing pairs + mean of failure-raising pairs (oriented toward failure),
        # which cancels the editing artifact whatever its size
        tr = fold_p != k
        v = unit(Dpair[tr & (sg > 0)].mean(0) + Dpair[tr & (sg < 0)].mean(0))
        DIRS[layer, k]["balanced"] = (v, float((Dpair[tr] @ v).mean()))
RAND = {layer: unit(rng.standard_normal(4096)) for layer in ABL_LAYERS}

tok, model = load_model()
edits = {layer: Edit(model, layer) for layer in ABL_LAYERS}


def chat_ids(msgs):
    return tok(tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False),
               add_special_tokens=False).input_ids


@torch.no_grad()
def score(ids_, comps):
    """Mean per-token log-prob of each completion after the prompt (cache reused; edits as currently set)."""
    past, n = prefix_cache(model, ids_)
    out = []
    for c in comps:
        cid = tok(c, add_special_tokens=False).input_ids[:MAX_COMP_TOK]
        x = torch.tensor([[ids_[-1]] + cid], device=DEVICE)
        logits = model(input_ids=x, past_key_values=reset(past, n), use_cache=True).logits[0, :-1].float()
        lp = torch.log_softmax(logits, -1).gather(1, torch.tensor(cid, device=DEVICE)[:, None])
        out.append(float(lp.mean()))
    return out


def shift_fn(v, s):
    vt = torch.tensor(v * s, dtype=torch.float16, device=DEVICE)
    return lambda h: h - vt


rows = []
for n_done, p in enumerate(chosen):
    d = inv[p["prompt_id"]]
    k = fold_rec[p["rec"]]
    o_ids, c_ids = chat_ids(d["orig"]), chat_ids(d["cf"])
    comps = d["fail"] + d["ok"]
    res = {"none": score(o_ids, comps), "cf_prompt": score(c_ids, comps)}
    for layer in ABL_LAYERS:
        dirs = DIRS[layer, k]
        conds = {f"L{layer}:{c}": dirs[c] for c in CAUSES}
        conds[f"L{layer}:shared"] = dirs["generic"]
        conds[f"L{layer}:edit"] = dirs["edit"]
        conds[f"L{layer}:balanced"] = dirs["balanced"]
        conds[f"L{layer}:random"] = (RAND[layer], dirs[p["cause"]][1])
        for name, (v, s) in conds.items():
            edits[layer].fn = shift_fn(v, s)
            res[name] = score(o_ids, comps)
            edits[layer].fn = None
    for name, lp in res.items():
        lp = np.array(lp)
        rows.append(dict(prompt_id=p["prompt_id"], cause=p["cause"], cond=name,
                         lp_fail=float(lp[:N_COMP].mean()), lp_ok=float(lp[N_COMP:].mean()),
                         pref=float(lp[:N_COMP].mean() - lp[N_COMP:].mean())))
    print(f"{n_done + 1}/{len(chosen)}", flush=True)
    if DEVICE == "mps":
        torch.mps.empty_cache()

with open(HERE / "ablation.jsonl", "w") as f:
    for r in rows:
        f.write(json.dumps(r) + "\n")

# ---------- summary ----------
tab = {}
for r in rows:
    tab.setdefault(r["prompt_id"], {"cause": r["cause"]})[r["cond"]] = r
pids = list(tab)


def change(pid, cond):
    return tab[pid][cond]["pref"] - tab[pid]["none"]["pref"]


def ci(x):
    b = [np.mean(rng.choice(x, len(x))) for _ in range(2000)]
    return np.mean(x), np.percentile(b, 2.5), np.percentile(b, 97.5)


print("\nunedited pref (fail - ok, log-prob per token): mean "
      f"{np.mean([tab[q]['none']['pref'] for q in pids]):.3f}")
print("\n| condition | change in pref, mean [95% CI] | change in log-prob, failing | change in log-prob, non-failing |")
print("|---|---|---|---|")
summary = {}
for name in ["cf_prompt"] + [f"L{l}:{c}" for l in ABL_LAYERS for c in ["own", "other", "shared", "balanced", "edit", "random"]]:
    xs, fa, okk = [], [], []
    for q in pids:
        c = tab[q]["cause"]
        if name.endswith(":own"):
            conds = [name.replace("own", c)]
        elif name.endswith(":other"):
            conds = [name.replace("other", o) for o in CAUSES if o != c]
        else:
            conds = [name]
        xs.append(np.mean([change(q, x) for x in conds]))
        fa.append(np.mean([tab[q][x]["lp_fail"] - tab[q]["none"]["lp_fail"] for x in conds]))
        okk.append(np.mean([tab[q][x]["lp_ok"] - tab[q]["none"]["lp_ok"] for x in conds]))
    m, lo, hi = ci(np.array(xs))
    summary[name] = np.array(xs)
    print(f"| {name} | {m:+.3f} [{lo:+.3f}, {hi:+.3f}] | {np.mean(fa):+.3f} | {np.mean(okk):+.3f} |")

print("\n**Own cause vs other causes, per cause** (change in pref; share of findings where own < mean of others)\n")
print("| layer | cause | n | own | others | shared | random | own < others |")
print("|---|---|---|---|---|---|---|---|")
for layer in ABL_LAYERS:
    for c in CAUSES:
        qs = [q for q in pids if tab[q]["cause"] == c]
        own = np.array([change(q, f"L{layer}:{c}") for q in qs])
        oth = np.array([np.mean([change(q, f"L{layer}:{o}") for o in CAUSES if o != c]) for q in qs])
        sh = np.array([change(q, f"L{layer}:shared") for q in qs])
        rd = np.array([change(q, f"L{layer}:random") for q in qs])
        print(f"| {layer} | {SHORT[c]} | {len(qs)} | {own.mean():+.3f} | {oth.mean():+.3f} | {sh.mean():+.3f} "
              f"| {rd.mean():+.3f} | {(own < oth).mean():.0%} |")

print("\n**Direction x finding cause** (mean change in pref)\n")
for layer in ABL_LAYERS:
    print(f"layer {layer}\n\n| direction \\ findings | " + " | ".join(SHORT[c] for c in CAUSES) + " |")
    print("|---|" + "---|" * len(CAUSES))
    for dname in CAUSES + ["shared", "balanced", "edit", "random"]:
        vals = [np.mean([change(q, f"L{layer}:{dname}") for q in pids if tab[q]["cause"] == c]) for c in CAUSES]
        print(f"| {SHORT.get(dname, dname)} | " + " | ".join(f"{v:+.3f}" for v in vals) + " |")
    print()

fig, ax = plt.subplots(figsize=(8, 4))
names = list(summary)
m = [summary[n].mean() for n in names]
e = [[summary[n].mean() - ci(summary[n])[1] for n in names], [ci(summary[n])[2] - summary[n].mean() for n in names]]
ax.bar(range(len(names)), m, yerr=e, color=["C3"] + ["C0", "C1", "C2", "C5", "C4", "C7"] * len(ABL_LAYERS), capsize=3)
ax.axhline(0, color="k", lw=0.8)
ax.set_xticks(range(len(names)), names, rotation=35, ha="right", fontsize=8)
ax.set_ylabel("change in pref (failing - non-failing log-prob)")
ax.set_title(f"Moving along counterfactual directions ({len(pids)} held-out findings; 95% CI)")
fig.savefig(HERE / "ablation.png", dpi=140, bbox_inches="tight")
print("wrote ablation.jsonl, ablation.png")
