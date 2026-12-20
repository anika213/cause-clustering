"""Experiment 40, step 2: within-investigation P-vs-N probes on Qwen3-8B activations (reads extract.py's cache).

Tasks: pooled (every investigation, behaviour-agnostic) and one per behaviour (34's stable cores).
Representations: Qwen3-8B residual at layers 9 / 18 / 27 x {mean, max} pooling; bge-m3 of the completion;
log completion length; 6 format flags.
Features are centred within each investigation (label-free; removes the shared prompt/topic), then standardised on
the training fold. Methods: difference of means (mean over training investigations of mean P - mean N) and a
logistic probe (PCA 64 on the training fold for >= 64-dim features, class-balanced, C = 1).
Split: 5-fold GroupKFold by WildChat prompt (each investigation is one prompt), one fold assignment for all tasks.
Metric: mean over held-out investigations of the within-investigation P-vs-N AUROC.
Null: P/N shuffled within each investigation, full refit, 200 shuffles, p95.
Specificity: each behaviour's held-out direction scores the (centred) P completions of the 3 behaviours' held-out
investigations; AUROC own-behaviour P vs other-behaviours' P; null = 200 permutations of the investigations'
behaviour labels (no refit).
"""
import json
from pathlib import Path

import matplotlib
import numpy as np
from sklearn.decomposition import PCA
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).resolve().parent
D40 = HERE.parents[1] / "data" / "derived" / "40"
N_NULL = 200
BEHAVIOURS = ["false_claim", "misinterpretation", "unrequested_addition"]

items = [json.loads(l) for l in open(D40 / "items.jsonl")]
A = np.load(D40 / "acts.npz")
inv, is_P, layers = A["inv"], A["is_P"].astype(int), list(A["layers"])
n_inv = len(items)
beh = np.array([t["behaviour"] for t in items])
fold = np.zeros(n_inv, int)
for f, (_, te) in enumerate(GroupKFold(5).split(np.zeros(n_inv), groups=[t["group"] for t in items])):
    fold[te] = f
rows_of = [np.where(inv == i)[0] for i in range(n_inv)]


def centre(X):
    X = X.astype(np.float32).copy()
    for r in rows_of:
        X[r] -= X[r].mean(0)
    return X


reps = {}
for li, L in enumerate(layers):
    for pool in ["mean", "max"]:
        reps[f"Qwen L{L} {pool}"] = centre(A[pool][:, li])
reps["bge-m3"] = centre(A["bge"])
reps["length"] = centre(np.log(A["ntok"])[:, None])
reps["format flags"] = centre(A["fmt"])


# padded per-investigation index for vectorised within-investigation AUROC
MAXN = max(len(r) for r in rows_of)
PAD = np.full((n_inv, MAXN), -1)
for i, r in enumerate(rows_of):
    PAD[i, :len(r)] = r


def inv_auc(S, Y, invs):
    """S, Y: (n_shuffles, n_rows). Mean over investigations `invs` of within-investigation AUROC, per shuffle."""
    idx = PAD[invs]                                    # (m, MAXN)
    ok = idx >= 0
    s, y = S[:, np.where(ok, idx, 0)], Y[:, np.where(ok, idx, 0)]          # (k, m, MAXN)
    pos, neg = (y == 1) & ok, (y == 0) & ok
    cmp = (s[..., :, None] > s[..., None, :]) + 0.5 * (s[..., :, None] == s[..., None, :])
    w = pos[..., :, None] & neg[..., None, :]
    return ((cmp * w).sum((-1, -2)) / w.sum((-1, -2))).mean(-1)


def prepare(X, tr, te):
    mu, sd = X[tr].mean(0), X[tr].std(0) + 1e-6
    Xtr, Xte = (X[tr] - mu) / sd, (X[te] - mu) / sd
    if X.shape[1] >= 64:
        pca = PCA(64, random_state=0).fit(Xtr)
        return Xtr, Xte, pca.transform(Xtr), pca.transform(Xte)
    return Xtr, Xte, Xtr, Xte


def diff_means(Xtr, Y, inv_tr):
    """Y: (k, n_tr). w_k = mean over training investigations of (mean P - mean N)."""
    u, pos = np.unique(inv_tr, return_inverse=True)
    nP = np.stack([np.bincount(pos, weights=y, minlength=len(u)) for y in Y])
    nT = np.bincount(pos, minlength=len(u))
    coef = Y / nP[:, pos] - (1 - Y) / (nT[pos] - nP[:, pos])
    return (coef / len(u)) @ Xtr                       # (k, d)


def logistic(Ptr, Y, C=1.0, iters=25):
    """Class-balanced L2 logistic regression (sklearn's objective), batched Newton over label rows Y: (k, n)."""
    Xb = np.hstack([Ptr, np.ones((len(Ptr), 1))])
    d = Xb.shape[1]
    R = np.eye(d); R[-1, -1] = 0
    W = np.zeros((len(Y), d))
    for k, y in enumerate(Y):
        sw = np.where(y == 1, len(y) / (2 * y.sum()), len(y) / (2 * (len(y) - y.sum())))
        w = np.zeros(d)
        for _ in range(iters):
            p = 1 / (1 + np.exp(-np.clip(Xb @ w, -30, 30)))
            g = C * Xb.T @ (sw * (p - y)) + R @ w
            H = C * (Xb * (sw * p * (1 - p))[:, None]).T @ Xb + R + 1e-8 * np.eye(d)
            step = np.linalg.solve(H, g)
            w -= step
            if np.abs(step).max() < 1e-6:
                break
        W[k] = w
    return W


def run_task(X, tinv, Y):
    """Held-out scores (k, n_rows) for both methods under the label rows Y (k, n_rows)."""
    S = {m: np.full(Y.shape, np.nan) for m in ["diff-means", "logistic"]}
    for f in range(5):
        tr = np.concatenate([rows_of[i] for i in tinv[fold[tinv] != f]])
        te = np.concatenate([rows_of[i] for i in tinv[fold[tinv] == f]])
        Xtr, Xte, Ptr, Pte = prepare(X, tr, te)
        S["diff-means"][:, te] = (diff_means(Xtr, Y[:, tr], inv[tr]) @ Xte.T)
        W = logistic(Ptr, Y[:, tr])
        S["logistic"][:, te] = W[:, :-1] @ Pte.T + W[:, -1:]
    return S


rng = np.random.default_rng(0)
Ynull = np.stack([is_P] + [np.concatenate([rng.permutation(is_P[r]) for r in rows_of])[np.argsort(np.concatenate(rows_of))]
                           for _ in range(N_NULL)])                         # row 0 = real labels

tasks = {"pooled (all)": np.arange(n_inv)}
for b in BEHAVIOURS:
    tasks[b] = np.where(beh == b)[0]
print({k: len(v) for k, v in tasks.items()}, "completions", len(is_P), flush=True)

results = {}
for tname, tinv in tasks.items():
    results[tname] = {}
    for rname, X in reps.items():
        S = run_task(X, tinv, Ynull)
        results[tname][rname] = {}
        for m, s in S.items():
            a = inv_auc(s, Ynull, tinv)
            results[tname][rname][m] = dict(auc=float(a[0]), null_p95=float(np.percentile(a[1:], 95)))
        print(f"{tname:<22} {rname:<16} " + "   ".join(
            f"{m} {v['auc']:.3f} (p95 {v['null_p95']:.3f})" for m, v in results[tname][rname].items()), flush=True)

# ---------------------------------------------------------------- specificity
spec = {}
B3 = np.where(np.isin(beh, BEHAVIOURS))[0]
prow = np.where(np.isin(inv, B3) & (is_P == 1))[0]
for rname, X in reps.items():
    if rname == "length":
        continue
    spec[rname] = {}
    for b in BEHAVIOURS:
        tinv = tasks[b]
        sc = {m: np.full(len(is_P), np.nan) for m in ["diff-means", "logistic"]}
        for f in range(5):
            tr = np.concatenate([rows_of[i] for i in tinv[fold[tinv] != f]])
            te = np.concatenate([rows_of[i] for i in B3[fold[B3] == f]])
            Xtr, Xte, Ptr, Pte = prepare(X, tr, te)
            sc["diff-means"][te] = diff_means(Xtr, is_P[None, tr], inv[tr])[0] @ Xte.T
            W = logistic(Ptr, is_P[None, tr])[0]
            sc["logistic"][te] = Pte @ W[:-1] + W[-1]
        for m in sc:
            own = (beh[inv[prow]] == b).astype(int)
            obs = roc_auc_score(own, sc[m][prow])
            null = []
            for _ in range(N_NULL):
                perm = dict(zip(B3, rng.permutation(beh[B3])))
                null.append(roc_auc_score(np.array([perm[i] == b for i in inv[prow]]).astype(int), sc[m][prow]))
            spec[rname][f"{m}:{b}"] = dict(auc=float(obs), null_p95=float(np.percentile(null, 95)))
    print("specificity", rname, {k: round(v["auc"], 3) for k, v in spec[rname].items()}, flush=True)

json.dump(dict(results=results, specificity=spec, n_inv={k: int(len(v)) for k, v in tasks.items()},
               n_completions=int(len(is_P))), open(HERE / "results.json", "w"), indent=1)

# ---------------------------------------------------------------- figure
rnames = list(reps)
fig, axes = plt.subplots(1, len(tasks), figsize=(4.2 * len(tasks), 5.2), sharey=True)
ypos = np.arange(len(rnames))[::-1]
for ax, (tname, tinv) in zip(axes, tasks.items()):
    for m, (col, off) in {"diff-means": ("#2a6fdb", 0.15), "logistic": ("#e07b00", -0.15)}.items():
        a = [results[tname][r][m]["auc"] for r in rnames]
        p = [results[tname][r][m]["null_p95"] for r in rnames]
        ax.scatter(a, ypos + off, color=col, s=36, zorder=3, label=m)
        ax.scatter(p, ypos + off, color="#9a9a9a", marker="|", s=90, zorder=2,
                   label="shuffle p95" if m == "logistic" else None)
    ref = max(results[tname]["bge-m3"][m]["auc"] for m in ["diff-means", "logistic"])
    ax.axvline(ref, color="#555", ls="--", lw=1)
    ax.axvline(0.5, color="#bbb", lw=0.8)
    ax.set_title(f"{tname}\n({len(tinv)} investigations)", fontsize=10)
    ax.set_xlabel("held-out within-investigation AUROC (P vs N)")
    ax.grid(axis="x", color="#eee")
axes[0].set_yticks(ypos, rnames)
axes[0].legend(loc="lower right", fontsize=8, frameon=False)
fig.suptitle("Qwen3-8B activations vs bge-m3 / length / format: telling P from N completions of the same prompt "
             "(dashed = best bge-m3)", fontsize=11)
fig.tight_layout()
fig.savefig(HERE / "auroc.png", dpi=150)
print("saved")
