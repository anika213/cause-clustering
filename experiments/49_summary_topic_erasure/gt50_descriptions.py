"""Exp 49 add-on: the topic-free LLM descriptions (variant D) on exp 39's 50 hand-labelled items, scored with exp 45's
metrics (bge-m3; NN same behaviour vs 1,000 label shuffles; k-means k = 5, 20 seeds, ARI with behaviour and topic).
Compares against the raw CHIVE summary. All 50 items have a description from adding_behavioural_gt. Writes gt50.json.
"""
import json
from pathlib import Path

import numpy as np
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score as ari

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
GT = [json.loads(l) for l in open(ROOT / "experiments" / "39_handpicked_gt" / "gt.jsonl")]
desc = {}
for g in GT:
    for l in open(ROOT / "adding_behavioural_gt" / "outputs" / f"{g['run']}_eval.jsonl"):
        x = json.loads(l)
        if x["prompt_id"] == g["prompt_id"] and x.get("parse_ok") and not x.get("is_fewshot_example"):
            desc[(g["run"], g["prompt_id"])] = " ".join(x["description"].split())
y = np.array([g["group"] for g in GT])
top = np.array([g["topic"] for g in GT])

from sentence_transformers import SentenceTransformer  # noqa: E402

M = SentenceTransformer("BAAI/bge-m3", device="cuda")
texts = {"CHIVE summary": [g["behavior_summary"] for g in GT],
         "topic-free description": [desc[(g["run"], g["prompt_id"])] for g in GT]}
R = {}
for name, tx in texts.items():
    X = M.encode(tx, normalize_embeddings=True, show_progress_bar=False)
    S = X @ X.T
    np.fill_diagonal(S, -np.inf)
    nn = S.argmax(1)
    rr = np.random.default_rng(0)
    null = [float((p[nn] == p).mean()) for p in (rr.permutation(y) for _ in range(1000))]
    ab = [ari(y, KMeans(5, n_init=10, random_state=s).fit_predict(X)) for s in range(20)]
    at = [ari(top, KMeans(5, n_init=10, random_state=s).fit_predict(X)) for s in range(20)]
    R[name] = dict(nn_same_behaviour=float((y[nn] == y).mean()), null_p95=float(np.percentile(null, 95)),
                   nn_same_topic=float((top[nn] == top).mean()), ari_behaviour=float(np.mean(ab)), ari_behaviour_sd=float(np.std(ab)),
                   ari_topic=float(np.mean(at)), mean_chars=float(np.mean([len(t) for t in tx])),
                   per_behaviour={g: float((y[nn] == y)[y == g].mean()) for g in sorted(set(y))})
    r = R[name]
    print(f"{name:<24} NN same behaviour {r['nn_same_behaviour']:.0%} (p95 {r['null_p95']:.0%}) | NN same topic {r['nn_same_topic']:.0%} | "
          f"ARI behaviour {r['ari_behaviour']:.2f} ± {r['ari_behaviour_sd']:.2f}, topic {r['ari_topic']:.2f} | {r['mean_chars']:.0f} chars | "
          + ", ".join(f"{g} {v:.0%}" for g, v in r["per_behaviour"].items()))
json.dump(R, open(HERE / "gt50.json", "w"), indent=1)
