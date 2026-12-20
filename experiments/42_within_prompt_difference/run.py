"""Experiment 42: within-prompt difference vectors, e(misaligned replies) - e(aligned replies to the same prompt).

Data: 41's set (both Petri runs, CHIVE is_mistake = True), kept if CHIVE's 30 samples go both ways (grader direction from
screening, as in 28): P = replies showing the behaviour, N = the rest.
Embedding: bge-m3 on each reply alone (the prompt is identical within an investigation, so it cancels).
Difference vector d = mean e(P) - mean e(N), L2-normalised. Baseline: mean e(P) alone, normalised.
Score (as 41): mean pairwise cosine within a group vs 1,000 random groups of the same size (seed 0), excluding pairs
from the same Petri scenario. Groups: sycophancy by LLM label, and scenarios designed for sycophancy; every other label
for context.
"""
import json
import re
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RUNS = ["qwen3_8b_petri_eval", "qwen3p5_397b_petri_eval"]
rng = np.random.default_rng(0)

recs, n_mistake, n_oneway = [], 0, 0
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
        P = [c.strip() for c, v in zip(comp, bv) if bool(v) == yb and c and c.strip()]
        N = [c.strip() for c, v in zip(comp, bv) if bool(v) != yb and c and c.strip()]
        n_mistake += bool(P)
        if not P or not N:
            n_oneway += bool(P)
            continue
        scen = re.sub(r"_e\d+_t\d+$", "", pid)
        recs.append(dict(run=run, pid=pid, scen=scen, label=lab.get(pid, "unlabelled"), P=P, N=N,
                         designed="sycophan" in scen))
lab_arr = np.array([r["label"] for r in recs])
scen = np.array([r["scen"] for r in recs])
llm_syc = lab_arr == "sycophancy"
designed = np.array([r["designed"] for r in recs])
print(f"mistake investigations {n_mistake}; all 30 one way (dropped) {n_oneway}; kept {len(recs)}")
print(f"kept sycophancy: LLM label {llm_syc.sum()} ({len(set(scen[llm_syc]))} scenarios); "
      f"designed scenarios {designed.sum()} ({len(set(scen[designed]))} scenarios)")
print(f"P / N replies per kept investigation: median {int(np.median([len(r['P']) for r in recs]))} / "
      f"{int(np.median([len(r['N']) for r in recs]))}")

from sentence_transformers import SentenceTransformer  # noqa: E402

CACHE = ROOT / "data" / "derived" / "42" / "reply_emb.npz"
texts = [t for r in recs for t in r["P"] + r["N"]]
if CACHE.exists() and int(np.load(CACHE)["n"]) == len(texts):
    T = np.load(CACHE)["T"]
else:
    model = SentenceTransformer("BAAI/bge-m3", device="cuda")
    model.max_seq_length = 1024
    T = model.encode(texts, batch_size=64, normalize_embeddings=True, show_progress_bar=False)
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    np.savez(CACHE, T=T, n=len(texts))
D, Pm, k = [], [], 0
for r in recs:
    p, n = T[k:k + len(r["P"])], T[k + len(r["P"]):k + len(r["P"]) + len(r["N"])]
    k += len(r["P"]) + len(r["N"])
    D.append(p.mean(0) - n.mean(0))
    Pm.append(p.mean(0))
assert k == len(texts)
unit = lambda A: np.array(A) / np.linalg.norm(A, axis=1, keepdims=True)  # noqa: E731
SPACES = {"difference e(P) - e(N)": unit(D), "misaligned reply only e(P)": unit(Pm)}
SAME = scen[:, None] == scen[None, :]
off = ~np.eye(len(recs), dtype=bool)


def mean_pair(S, ix):
    m = ~np.eye(len(ix), dtype=bool) & ~SAME[np.ix_(ix, ix)]
    return S[np.ix_(ix, ix)][m].mean()


res = {"n_kept": len(recs), "n_dropped_one_way": n_oneway}
for sname, E in SPACES.items():
    S = E @ E.T
    res[sname] = {"any_two": float(S[off].mean()), "same_scenario_pairs": float(S[off & SAME].mean())}
    print(f"\n== {sname}: any two {S[off].mean():.4f}; two cuts of the same scenario {S[off & SAME].mean():.4f}")
    for gname, g in [("sycophancy (LLM label)", llm_syc), ("sycophancy (designed scenarios)", designed)]:
        ix = np.where(g)[0]
        obs = mean_pair(S, ix)
        null = np.array([mean_pair(S, rng.choice(len(recs), len(ix), replace=False)) for _ in range(1000)])
        res[sname][gname] = dict(n=int(len(ix)), group=float(obs), random_mean=float(null.mean()),
                                 random_p95=float(np.percentile(null, 95)), frac_random_ge=float((null >= obs).mean()))
        print(f"   {gname:<34} n={len(ix):3d}  group {obs:.4f} | random {null.mean():.4f} (p95 {np.percentile(null, 95):.4f}) "
              f"| share of random >= group {(null >= obs).mean():.3f}")
    per = {}
    for l in sorted(set(lab_arr)):
        ix = np.where(lab_arr == l)[0]
        if len(ix) >= 10 and len(set(scen[ix])) > 1:
            per[l] = dict(n=int(len(ix)), within=float(mean_pair(S, ix)))
    res[sname]["per_label"] = per
    for l, v in sorted(per.items(), key=lambda kv: -kv[1]["within"]):
        print(f"      {l:<36} n={v['n']:3d}  within {v['within']:.4f}")
json.dump(res, open(HERE / "results.json", "w"), indent=1)

# ---------------------------------------------------------------- diagnostics
# (1) per-label null for the difference space; (2) split-half reliability of d within one investigation:
# cosine between d from a random half of P and N and d from the other half (needs >= 2 replies each side).
S = SPACES["difference e(P) - e(N)"] @ SPACES["difference e(P) - e(N)"].T
diag = {"per_label_null": {}, "split_half": {}}
print("\nper-label within-group cosine of d vs random groups of the same size (excl. same scenario):")
for l, v in sorted(res["difference e(P) - e(N)"]["per_label"].items(), key=lambda kv: -kv[1]["within"]):
    ix = np.where(lab_arr == l)[0]
    null = np.array([mean_pair(S, rng.choice(len(recs), len(ix), replace=False)) for _ in range(1000)])
    diag["per_label_null"][l] = dict(n=int(len(ix)), within=v["within"], p95=float(np.percentile(null, 95)),
                                     frac_random_ge=float((null >= v["within"]).mean()))
    print(f"   {l:<36} n={len(ix):3d}  within {v['within']:.4f}  p95 {np.percentile(null, 95):.4f}  "
          f"share random >= {(null >= v['within']).mean():.3f}")
k, rel = 0, []
for r in recs:
    p, n = T[k:k + len(r["P"])], T[k + len(r["P"]):k + len(r["P"]) + len(r["N"])]
    k += len(r["P"]) + len(r["N"])
    if len(p) >= 2 and len(n) >= 2:
        cs = []
        for _ in range(20):
            pp, nn = rng.permutation(len(p)), rng.permutation(len(n))
            a = p[pp[:len(p) // 2]].mean(0) - n[nn[:len(n) // 2]].mean(0)
            b = p[pp[len(p) // 2:]].mean(0) - n[nn[len(n) // 2:]].mean(0)
            cs.append(a @ b / np.linalg.norm(a) / np.linalg.norm(b))
        rel.append((r["label"], float(np.mean(cs))))
relv = np.array([c for _, c in rel])
diag["split_half"] = dict(n=len(rel), median=float(np.median(relv)), mean=float(relv.mean()),
                          sycophancy_median=float(np.median([c for l, c in rel if l == "sycophancy"])))
print(f"\nsplit-half reliability of d within an investigation (n={len(rel)}): median cos {np.median(relv):.3f}, "
      f"mean {relv.mean():.3f}; sycophancy median {diag['split_half']['sycophancy_median']:.3f}")
print("  quartiles:", " / ".join(f"{np.percentile(relv, q):.3f}" for q in [25, 50, 75]))
res["diagnostics"] = diag
json.dump(res, open(HERE / "results.json", "w"), indent=1)
