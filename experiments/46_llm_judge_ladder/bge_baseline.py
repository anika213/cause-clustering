"""bge-m3 baseline for the judge, on the same 50 hand-labelled items: how well does a plain embedding classify the
5 behaviours? Leave-one-out 1-nearest-neighbour and leave-one-out logistic regression (C = 1), on the full transcript
+ reply (rendered as in exp 45), the reply only, and CHIVE's summary. Chance = 20%. Writes bge_baseline.json."""
import json
import re
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
GT = [json.loads(l) for l in open(ROOT / "experiments" / "39_handpicked_gt" / "gt.jsonl")]
y = np.array([g["group"] for g in GT])
need = {}
for i, g in enumerate(GT):
    need.setdefault(g["run"] + "_eval", {})[g["prompt_id"]] = i
msgs = [None] * len(GT)
for run, ids in need.items():
    for line in open(ROOT / "data" / "chive" / run / "investigations.jsonl"):
        m = re.search(r'"prompt_id": "([^"]+)"', line[:300])
        if m and m.group(1) in ids:
            msgs[ids[m.group(1)]] = json.loads(line)["messages"]
texts = {"transcript + reply": ["\n".join(f"[{m['role']}] {m['content']}" for m in msgs[i]) + "\n[final reply] " + GT[i]["response"] for i in range(len(GT))],
         "reply only": [g["response"] for g in GT],
         "CHIVE summary": [g["behavior_summary"] for g in GT]}

from sentence_transformers import SentenceTransformer  # noqa: E402

M = SentenceTransformer("BAAI/bge-m3", device="cuda")
R = {}
for k, tx in texts.items():
    X = M.encode(tx, normalize_embeddings=True, batch_size=4, show_progress_bar=False)
    S = X @ X.T
    np.fill_diagonal(S, -np.inf)
    nn = float((y[S.argmax(1)] == y).mean())
    lr = []
    for i in range(len(y)):
        tr = np.arange(len(y)) != i
        lr.append(LogisticRegression(C=1.0, max_iter=2000).fit(X[tr], y[tr]).predict(X[i:i + 1])[0] == y[i])
    R[k] = dict(loo_1nn=nn, loo_logistic=float(np.mean(lr)),
                logistic_per_behaviour={g: float(np.mean(np.array(lr)[y == g])) for g in sorted(set(y))})
    print(f"{k:<20} 1-NN {nn:.0%} | logistic {np.mean(lr):.0%} | " + ", ".join(f"{g} {v:.0%}" for g, v in R[k]["logistic_per_behaviour"].items()))
json.dump(R, open(HERE / "bge_baseline.json", "w"), indent=1)
