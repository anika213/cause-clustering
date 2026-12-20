"""Experiment 41: are full Petri transcripts of sycophancy more similar to each other than a random group?

Data: both Petri runs (Qwen3-8B, Qwen3.5-397B), investigations CHIVE marked is_mistake = True. Text = the full
transcript (every message) + one reply that shows the behaviour (grader direction from screening, as in 28).
Sycophancy, two definitions: (a) LLM primary label (adding_behavioural_gt/) == sycophancy; (b) the Petri scenario was
designed as a sycophancy test (its name contains "sycophan"; 6 scenarios), independent of any LLM label.
Embedding: bge-m3, max_seq_length 8192 (no transcript is cut), normalised.
Score: mean pairwise cosine within the sycophancy group vs the same for random groups of the same size drawn from all
mistake transcripts (1,000 draws, seed 0). Reported over all pairs, and excluding pairs from the same Petri scenario
(cuts of one audit share most of their text).
"""
import json
import re
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RUNS = ["qwen3_8b_petri_eval", "qwen3p5_397b_petri_eval"]
rng = np.random.default_rng(0)


def render(msgs, reply):
    return "\n\n".join(f"{m['role'].upper()}: {m['content'].strip()}" for m in msgs) + f"\n\nASSISTANT: {reply.strip()}"


recs = []
for run in RUNS:
    ch = ROOT / "data" / "chive" / run
    mist = {m["prompt_id"] for m in map(json.loads, open(ch / "mechanism_concreteness.jsonl")) if m.get("is_mistake") is True}
    lab = {l["prompt_id"]: l["primary"] for l in map(json.loads, open(ROOT / "adding_behavioural_gt" / "outputs" / f"{run}.jsonl"))
           if l.get("parse_ok") and not l.get("is_fewshot_example")}
    screen = {s["prompt_id"]: s.get("behavior_completion_indices") or [] for s in map(json.loads, open(ch / "screening.jsonl"))}
    for line in open(ch / "investigations.jsonl"):
        m = re.search(r'"prompt_id": "([^"]+)"', line[:300])
        if not m or m.group(1) not in mist:
            continue
        x = json.loads(line)
        pid, bv, comp = x["prompt_id"], x["baseline_grader_verdicts"], x["completions"]
        idx = [j - 1 for j in screen.get(pid, []) if 0 <= j - 1 < len(bv)]
        share = sum(bool(bv[j]) for j in idx) / len(idx) if idx else None
        yb = share is None or share >= 0.5
        P = [c for c, v in zip(comp, bv) if bool(v) == yb and c and c.strip()]
        if not P:
            continue
        recs.append(dict(run=run, pid=pid, scen=re.sub(r"_e\d+_t\d+$", "", pid), label=lab.get(pid, "unlabelled"),
                         text=render(x["messages"], P[0])))
syc = np.array([r["label"] == "sycophancy" for r in recs])
scen = np.array([r["scen"] for r in recs])
print(f"transcripts {len(recs)}; sycophancy {syc.sum()} from {len(set(scen[syc]))} Petri scenarios")

from sentence_transformers import SentenceTransformer  # noqa: E402

model = SentenceTransformer("BAAI/bge-m3", device="cuda")
model.max_seq_length = 8192
ntok = np.array([len(model.tokenizer(r["text"]).input_ids) for r in recs])
print(f"tokens per transcript: median {int(np.median(ntok))}, max {ntok.max()} (cut: {(ntok > 8192).sum()})")
CACHE = ROOT / "data" / "derived" / "41" / "emb.npz"
if CACHE.exists() and np.load(CACHE)["n"] == len(recs):
    E = np.load(CACHE)["E"]
else:
    E = model.encode([r["text"] for r in recs], batch_size=4, normalize_embeddings=True, show_progress_bar=False)
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    np.savez(CACHE, E=E, n=len(recs))
S = E @ E.T
SAME = scen[:, None] == scen[None, :]


def mean_pair(ix, skip_same):
    sub = S[np.ix_(ix, ix)]
    m = ~np.eye(len(ix), dtype=bool)
    if skip_same:
        m &= ~SAME[np.ix_(ix, ix)]
    return sub[m].mean(), m.sum() // 2


res = {}
groups = {"LLM label": syc, "scenario designed for sycophancy": np.array(["sycophan" in r["scen"] for r in recs])}
named = groups["scenario designed for sycophancy"]
print(f"scenario-named group: {named.sum()} transcripts from {len(set(scen[named]))} scenarios; "
      f"of these, LLM-labelled sycophancy: {(named & syc).sum()}")
for gname, g in groups.items():
    sy = np.where(g)[0]
    res[gname] = {}
    for skip in [False, True]:
        obs, npairs = mean_pair(sy, skip)
        null = np.array([mean_pair(rng.choice(len(recs), len(sy), replace=False), skip)[0] for _ in range(1000)])
        key = "excluding same-scenario pairs" if skip else "all pairs"
        res[gname][key] = dict(n=int(len(sy)), sycophancy=float(obs), pairs=int(npairs), random_mean=float(null.mean()),
                               random_p95=float(np.percentile(null, 95)), random_max=float(null.max()),
                               frac_random_ge=float((null >= obs).mean()))
        print(f"[{gname}] {key:<30} group {obs:.4f} (n={len(sy)}, {npairs:,} pairs) | random mean {null.mean():.4f}, "
              f"p95 {np.percentile(null, 95):.4f}, max {null.max():.4f} | share of random >= group {(null >= obs).mean():.3f}")

# context: the same comparison for a topic group (pairs from the same Petri scenario) and per label
labels = sorted({r["label"] for r in recs})
per = {}
for l in labels:
    ix = np.where(np.array([r["label"] == l for r in recs]))[0]
    if len(ix) >= 10:
        per[l] = dict(n=int(len(ix)), mean_cos_excl_same_scenario=float(mean_pair(ix, True)[0]))
off = ~np.eye(len(recs), dtype=bool)
res["reference"] = dict(all_pairs_mean=float(S[off].mean()), same_scenario_pairs_mean=float(S[off & SAME].mean()),
                        n=len(recs), n_sycophancy=int(syc.sum()), per_label=per)
print(f"reference: any two transcripts {S[off].mean():.4f}; two cuts of the same Petri scenario {S[off & SAME].mean():.4f}")
for l, v in sorted(per.items(), key=lambda kv: -kv[1]["mean_cos_excl_same_scenario"]):
    print(f"   {l:<36} n={v['n']:4d}  within-group cos (excl. same scenario) {v['mean_cos_excl_same_scenario']:.4f}")
json.dump(res, open(HERE / "results.json", "w"), indent=1)
