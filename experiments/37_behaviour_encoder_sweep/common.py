"""Shared loading, folds and metrics for experiment 37's mini-experiments.

Folds: 5-fold GroupKFold by WildChat prompt id (the same prompt answered by several models / runs stays together).
Metrics (all held out by prompt):
  nn     : nearest neighbour (cosine) has the same type, macro over types; neighbours sharing the prompt id are barred.
           Null = types shuffled across prompt groups (N_NULL draws), p95 reported.
  probe  : multinomial logistic regression (GPU, standardised inputs, L2), 5-fold by prompt; macro-F1 and balanced
           accuracy on out-of-fold predictions. Null = the same probe on group-shuffled labels (N_PROBE_NULL draws).
"""
import json
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
D37 = ROOT / "data" / "derived" / "37"
SEED, N_NULL, N_PROBE_NULL, NFOLD = 0, 200, 5, 5
DEV = "cuda"


def load():
    R = [json.loads(l) for l in open(D37 / "records.jsonl")]
    z = np.load(D37 / "emb.npz")
    E = {k: z[k] for k in z.files}
    types = sorted({r["type"] for r in R})
    y = np.array([types.index(r["type"]) for r in R])
    g = np.unique([r["prompt_id"] for r in R], return_inverse=True)[1]
    return R, E, y, g, types


def l2(x):
    x = np.asarray(x, np.float32)
    return x / np.linalg.norm(x, axis=-1, keepdims=True).clip(1e-9)


def mean_by(X, own, n):
    out = np.zeros((n, X.shape[1]), np.float32)
    np.add.at(out, own, X.astype(np.float32))
    cnt = np.bincount(own, minlength=n)[:, None]
    return out / np.maximum(cnt, 1), cnt[:, 0] > 0


def folds(g, k=NFOLD, seed=SEED):
    # fixed function of the global prompt index, so any subset keeps the same prompt -> fold assignment
    rng = np.random.default_rng(seed)
    fold_of_group = rng.permutation(100_000) % k
    return fold_of_group[g]


def group_shuffle(y, g, rng):
    ug, gi = np.unique(g, return_inverse=True)
    first = np.zeros(len(ug), int)
    first[gi[::-1]] = np.arange(len(gi))[::-1]
    gl = y[first]
    return rng.permutation(gl)[gi]


def nn_idx(X, g):
    X = torch.tensor(l2(X), device=DEV)
    G = torch.tensor(g, device=DEV)
    out = []
    for i in range(0, len(X), 2048):
        S = X[i:i + 2048] @ X.T
        S[G[i:i + 2048, None] == G[None, :]] = -1e9
        out.append(S.argmax(1).cpu().numpy())
    return np.concatenate(out)


def macro_hit(y, nn, types_present=None):
    hit = y[nn] == y
    ts = np.unique(y) if types_present is None else types_present
    return float(np.mean([hit[y == t].mean() for t in ts])), {int(t): float(hit[y == t].mean()) for t in ts}


def nn_eval(X, y, g, n_null=N_NULL):
    nn = nn_idx(X, g)
    obs, per = macro_hit(y, nn)
    rng = np.random.default_rng(SEED)
    null = np.array([macro_hit(ys, nn)[0] for ys in (group_shuffle(y, g, rng) for _ in range(n_null))])
    return dict(nn=obs, null_mean=float(null.mean()), null_p95=float(np.percentile(null, 95)), per_type=per,
                confusion=np.bincount(y * (y.max() + 1) + y[nn], minlength=(y.max() + 1) ** 2).reshape(y.max() + 1, -1).tolist())


def _probe_fit_predict(Xtr, ytr, Xte, n_cls, wd=1e-3, steps=300):
    mu, sd = Xtr.mean(0, keepdim=True), Xtr.std(0, keepdim=True).clamp(min=1e-6)
    Xtr, Xte = (Xtr - mu) / sd, (Xte - mu) / sd
    W = torch.zeros(Xtr.shape[1], n_cls, device=DEV, requires_grad=True)
    b = torch.zeros(n_cls, device=DEV, requires_grad=True)
    # class-balanced loss so macro metrics are not dominated by the big types
    cw = torch.bincount(ytr, minlength=n_cls).float().clamp(min=1)
    cw = (cw.sum() / cw) / n_cls
    opt = torch.optim.LBFGS([W, b], lr=1, max_iter=steps, line_search_fn="strong_wolfe")

    def closure():
        opt.zero_grad()
        loss = torch.nn.functional.cross_entropy(Xtr @ W + b, ytr, weight=cw) + wd * (W ** 2).sum()
        loss.backward()
        return loss

    opt.step(closure)
    return (Xte @ W + b).argmax(1)


def macro_f1(y, p, n_cls):
    f = []
    for c in range(n_cls):
        tp = ((p == c) & (y == c)).sum(); fp = ((p == c) & (y != c)).sum(); fn = ((p != c) & (y == c)).sum()
        f.append(2 * tp / max(2 * tp + fp + fn, 1))
    return float(np.mean(f))


def probe_eval(X, y, g, n_null=N_PROBE_NULL, fold=None):
    n_cls = int(y.max() + 1)
    fold = folds(g) if fold is None else fold
    Xt = torch.tensor(np.asarray(X, np.float32), device=DEV)

    def run(yy):
        yt = torch.tensor(yy, device=DEV)
        pred = np.zeros(len(yy), int)
        for k in range(NFOLD):
            tr, te = fold != k, fold == k
            pred[te] = _probe_fit_predict(Xt[tr], yt[tr], Xt[te], n_cls).cpu().numpy()
        bacc = float(np.mean([(pred[yy == c] == c).mean() for c in range(n_cls)]))
        return macro_f1(yy, pred, n_cls), bacc, pred

    f1, bacc, pred = run(y)
    rng = np.random.default_rng(SEED)
    null = [run(group_shuffle(y, g, rng))[:2] for _ in range(n_null)]
    return dict(f1=f1, bacc=bacc, null_f1_max=float(max(n[0] for n in null)), null_bacc_max=float(max(n[1] for n in null)),
                pred=pred)


def fmt(name, nn=None, pr=None):
    s = f"{name:<44}"
    if nn:
        s += f" NN {nn['nn']:.1%} (null p95 {nn['null_p95']:.1%})"
    if pr:
        s += f" | probe F1 {pr['f1']:.3f} bacc {pr['bacc']:.1%} (null max {pr['null_f1_max']:.3f} / {pr['null_bacc_max']:.1%})"
    return s


def save(key, obj):
    p = HERE / "results.json"
    R = json.load(open(p)) if p.exists() else {}
    R[key] = obj
    json.dump(R, open(p, "w"), indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
