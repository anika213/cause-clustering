"""Experiment 35 (slim), step 3: does Qwen3-8B's own answer activation separate 34's stable behaviour clusters?

Label sets: 34's stable-cluster cores at k = 50 (6 clusters) and k = 25 (3 clusters), Qwen3-8B records only.
Representations: Qwen3-8B mean-pooled answer residual at 5 depths; bge-m3 on the same answer; log answer length;
the description embeddings the labels were clustered from (circular ceiling).
Tests: NN same cluster (cosine after mean-centring, own leakage group barred) vs 1,000 label shuffles;
multinomial probe (standardise -> PCA 64 -> logistic), 5-fold GroupKFold by leakage group, macro one-vs-rest AUC
and balanced accuracy, vs 20 shuffled-label refits.
"""
import json
from pathlib import Path

import numpy as np
from sklearn.decomposition import PCA
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score, roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

HERE = Path(__file__).resolve().parent
D35 = HERE.parents[1] / "data" / "derived" / "35"
rng = np.random.default_rng(0)

R = [json.loads(l) for l in open(D35 / "records.jsonl")]
Z = np.load(D35 / "labels.npz")
A = np.load(D35 / "acts.npz")
idx, layers = A["idx"], list(A["layers"])
assert A["ok"].all()
grp_all = np.array([r["group"] for r in R])


def nn_same(X, y, g, n_null=1000):
    X = X - X.mean(0)
    X = X / np.linalg.norm(X, axis=1, keepdims=True)
    S = X @ X.T
    S[g[:, None] == g[None, :]] = -np.inf
    nn = S.argmax(1)
    obs = (y[nn] == y).mean()
    null = [(p[nn] == p).mean() for p in (rng.permutation(y) for _ in range(n_null))]
    return obs, float(np.percentile(null, 95))


def probe(X, y, g, n_null=20):
    def fit(lab):
        P = np.zeros((len(y), len(np.unique(y))))
        for tr, te in GroupKFold(5).split(X, lab, g):
            k = min(64, X.shape[1], len(tr) - 1)
            m = make_pipeline(StandardScaler(), PCA(k, random_state=0) if X.shape[1] > k else "passthrough",
                              LogisticRegression(C=0.1, max_iter=3000))
            m.fit(X[tr], lab[tr])
            P[te] = m.predict_proba(X[te])
        return roc_auc_score(lab, P, multi_class="ovr", average="macro"), balanced_accuracy_score(lab, P.argmax(1))
    auc, bacc = fit(y)
    null = [fit(rng.permutation(y)) for _ in range(n_null)]
    return auc, float(np.percentile([n[0] for n in null], 95)), bacc, float(np.percentile([n[1] for n in null], 95))


res = {}
for K in [50, 25]:
    core = Z[f"core{K}"][idx]
    sel = np.where(core)[0]
    lab = Z[f"lab{K}"][idx][sel]
    _, y = np.unique(lab, return_inverse=True)
    g = grp_all[idx][sel]
    reps = {f"Qwen L{L}": A["acts"][sel, li].astype(np.float32) for li, L in enumerate(layers)}
    reps["bge-m3 (answer)"] = A["bge"][sel]
    reps["log length"] = np.log(A["n_ans"][sel])[:, None].astype(np.float32)
    reps["description (circular)"] = Z["desc"][idx][sel]
    names = list(Z[f"names{K}"])
    print(f"\n=== k={K}: {len(sel)} core records, {len(names)} clusters, chance NN "
          f"{sum((y == c).sum() * ((y == c).sum() - 1) for c in np.unique(y)) / (len(y) * (len(y) - 1)):.3f}")
    res[K] = {}
    for name, X in reps.items():
        nn, nn95 = nn_same(X, y, g) if X.shape[1] > 1 else (np.nan, np.nan)
        auc, auc95, ba, ba95 = probe(X, y, g)
        res[K][name] = dict(nn=nn, nn_p95=nn95, auc=auc, auc_p95=auc95, bacc=ba, bacc_p95=ba95)
        print(f"{name:<24} NN {nn:.3f} (p95 {nn95:.3f})   probe AUC {auc:.3f} (p95 {auc95:.3f})   "
              f"bal-acc {ba:.3f} (p95 {ba95:.3f})", flush=True)
json.dump({str(k): v for k, v in res.items()}, open(HERE / "results.json", "w"), indent=1)
