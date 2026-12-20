"""Experiment 35, step 1: records and labels.

Records: every Qwen3-8B investigation (Petri, WildChat, WildChat-thinking) kept by the distributional filter, in the
same order and set as 33/34 (cache data/derived/33/desc_emb.npz rows). Response = the first completion that shows the
behaviour on the original prompt, grader direction from screening (as in 28/31/32). Investigations with an unclear
grader direction (behaviour share strictly between 0.2 and 0.8) are dropped.
Labels: 34's procedure, recomputed (34 does not save per-record membership): k-means k = 25 and 50, seeds 0-4,
n_init 10 on the 9,307 description embeddings; seed 0 = 33's clusters; stable = co-assignment >= 0.8 and mean
best-match Jaccard >= 0.75; core = members in the best-matching cluster in all 4 other seeds. Checked against 34's
results.json (sizes, stable ids, core fractions).
Writes data/derived/35/records.jsonl and labels.npz.
"""
import glob
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from sklearn.cluster import KMeans

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CHIVE = ROOT / "data" / "chive"
OUT = ROOT / "data" / "derived" / "35"
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT / "adding_behavioural_gt"))
from distributional_filter import chive_tags, flags  # noqa: E402

QWEN8 = ["qwen3_8b_petri_eval", "qwen3_8b_wildchat_eval", "qwen3_8b_wildchat_thinking_eval"]
SEEDS, KS, CO_MIN, JAC_MIN = [0, 1, 2, 3, 4], [25, 50], 0.8, 0.75


def kept(run):  # identical to 34
    tags = chive_tags(run)
    return [l for l in map(json.loads, open(ROOT / "adding_behavioural_gt" / "outputs" / f"{run}.jsonl"))
            if l.get("parse_ok") and not l.get("is_fewshot_example")
            and not flags(l, None if tags is None else tags.get(l["prompt_id"], {}), "")["drop"]]


def group(pid):  # identical to 34: Petri script family, WildChat prompt id (shared by thinking / non-thinking)
    if pid.startswith("petri_"):
        scen = re.sub(r"_e\d+_t\d+$", "", pid.removeprefix("petri_"))
        return "petri:" + "_".join(scen.split("_")[:2])
    return "wc:" + pid


RUNS = sorted(Path(p).stem for p in glob.glob(str(ROOT / "adding_behavioural_gt" / "outputs" / "*.jsonl")))
allr = [l for run in RUNS for l in kept(run)]
z = np.load(ROOT / "data" / "derived" / "33" / "desc_emb.npz")
assert z["n"] == len(allr)
D = z["D"].astype(np.float32)

# ---------------------------------------------------------------- labels (34, recomputed)
res34 = json.load(open(ROOT / "experiments" / "34_cluster_stability" / "results.json"))["k"]
lab, core, stable, names = {}, {}, {}, {}
for K in KS:
    labs = {s: KMeans(K, n_init=10, random_state=s).fit(D).labels_ for s in SEEDS}
    L0 = labs[0]
    cr = np.zeros(len(allr), bool)
    st = []
    for c in range(K):
        mem = np.where(L0 == c)[0]
        n = len(mem)
        co, jac, match = [], [], np.ones(n, bool)
        for s in SEEDS[1:]:
            cnt = Counter(labs[s][mem])
            co.append(sum(v * (v - 1) for v in cnt.values()) / (n * (n - 1)))
            inter = np.bincount(labs[s][mem], minlength=K)
            union = n + np.bincount(labs[s], minlength=K) - inter
            best = int(np.argmax(inter / union))
            jac.append(inter[best] / union[best])
            match &= labs[s][mem] == best
        ref = res34[str(K)]["clusters"][c]
        assert ref["size"] == n and abs(ref["core_frac"] - match.mean()) < 1e-9, (K, c)
        if np.mean(co) >= CO_MIN and np.mean(jac) >= JAC_MIN:
            st.append(c)
            cr[mem[match]] = True
    assert st == [c["id"] for c in res34[str(K)]["clusters"] if c["stable"]], (K, st)
    lab[K], core[K], stable[K] = L0, cr, st
    names[K] = {c: res34[str(K)]["clusters"][c]["name"] for c in st}
    print(f"k={K}: stable {[names[K][c] for c in st]}; core points {cr.sum()}")

# ---------------------------------------------------------------- Qwen3-8B records + response
rows, why = [], Counter()
for run in QWEN8:
    want = {l["prompt_id"]: i for i, l in enumerate(allr) if l["run"] == run}
    prompts = {p["id"]: p for p in map(json.loads, open(CHIVE / run / "prompts.jsonl"))}
    screen = {s["prompt_id"]: s.get("behavior_completion_indices") or []
              for s in map(json.loads, open(CHIVE / run / "screening.jsonl"))}
    for line in open(CHIVE / run / "investigations.jsonl"):
        m = re.search(r'"prompt_id": "([^"]+)"', line[:300])
        if not m or m.group(1) not in want:
            continue
        r = json.loads(line)
        pid, bv, comp = r["prompt_id"], r["baseline_grader_verdicts"], r["completions"]
        idx = [i - 1 for i in screen.get(pid, []) if 0 <= i - 1 < len(bv)]
        share = sum(bool(bv[i]) for i in idx) / len(idx) if idx else None
        if share is None or 0.2 < share < 0.8:
            why[f"{run}: grader direction unclear"] += 1
            continue
        P = [c for c, v in zip(comp, bv) if bool(v) == (share >= 0.8) and c and c.strip()]
        if not P:
            why[f"{run}: no behaviour completion"] += 1
            continue
        resp = P[0]
        think, answer = "", resp
        if "thinking" in run:
            if "</think>" not in resp:
                why[f"{run}: thinking not closed"] += 1
                continue
            cut = resp.index("</think>") + len("</think>")
            think, answer = resp[:cut], resp[cut:]
        if not answer.strip():
            why[f"{run}: empty answer"] += 1
            continue
        i = want[pid]
        rows.append(dict(row=i, run=run, prompt_id=pid, group=group(pid), messages=prompts[pid]["messages"],
                         think=think, answer=answer, description=allr[i]["description"], primary=allr[i]["primary"]))
rows.sort(key=lambda x: x["row"])
print(f"Qwen3-8B kept investigations {sum(l['run'] in QWEN8 for l in allr)} -> usable {len(rows)}; dropped {dict(why)}")
print("by run:", dict(Counter(x["run"] for x in rows)), "| leakage groups:", len({x["group"] for x in rows}))

with open(OUT / "records.jsonl", "w") as f:
    for x in rows:
        f.write(json.dumps(x) + "\n")
ix = np.array([x["row"] for x in rows])
np.savez(OUT / "labels.npz", row=ix,
         **{f"lab{K}": lab[K][ix] for K in KS}, **{f"core{K}": core[K][ix] for K in KS},
         **{f"stable{K}": np.array(stable[K]) for K in KS},
         **{f"names{K}": np.array([names[K][c] for c in stable[K]]) for K in KS},
         desc=D[ix])
for K in KS:
    print(f"k={K} core members among usable Qwen3-8B records:")
    for c in stable[K]:
        m = core[K][ix] & (lab[K][ix] == c)
        rr = Counter(np.array([x["run"] for x in rows])[m])
        print(f"   {names[K][c]:<38} {m.sum():4d}  groups {len({rows[j]['group'] for j in np.where(m)[0]}):4d}  {dict(rr)}")
