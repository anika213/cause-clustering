"""Minis 2-4: small heads on frozen bge-m3 embeddings, 5-fold by prompt, all methods on the same held-out folds.

Input per investigation = Pmean (mean of up to 3 behaviour completions); training uses the individual P completions.
Methods (each trained on the training folds only):
  frozen          Pmean as is
  resid_U         Pmean minus a ridge prediction of it from the user turn (fit on train)        [topic removal]
  supcon          MLP head (1024-512-256), SupCon on P completions, type labels; pairs from the SAME prompt are
                  excluded from positives and negatives (so a positive is always a different prompt)
  supcon_shuf     same, types shuffled across prompt groups                                       [null]
  distill_cos     MLP head mapping P -> description embedding D, cosine loss                     [distillation]
  distill_nce     same with in-batch InfoNCE (CLIP-style) between head(P) and D
Evaluation on the held-out fold: NN same type (neighbours from other prompts, within the held-out fold) macro, and a
nearest-centroid classifier (type centroids from the training fold, in the same space) balanced accuracy.
Learning curve: supcon and distill_nce trained on 250 ... all training investigations (prompt-group subsamples).
Usage: python m2_heads.py [main|curve]
"""
import sys

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

from common import DEV, NFOLD, SEED, folds, group_shuffle, l2, load, macro_hit, mean_by, nn_idx, save

MODE = sys.argv[1] if len(sys.argv) > 1 else "main"
R, E, y, g, types = load()
n, C = len(R), len(types)
Pm, hasP = mean_by(E["P"], E["P_own"], n)
Pm = l2(Pm)
Nm, hasN = mean_by(E["N"], E["N_own"], n)
Nm = l2(Nm)
fold = folds(g)
P_all = torch.tensor(l2(E["P"]), device=DEV)
P_own = E["P_own"]
D = torch.tensor(l2(E["D"]), device=DEV)
U = l2(E["U"])


class Head(nn.Module):
    def __init__(s, d_in=1024, d_out=256):
        super().__init__()
        s.net = nn.Sequential(nn.Linear(d_in, 512), nn.GELU(), nn.Dropout(0.1), nn.Linear(512, d_out))

    def forward(s, x):
        return F.normalize(s.net(x), dim=-1)


def supcon_loss(z, yy, gg, tau=0.1):
    sim = z @ z.T / tau
    same_g = gg[:, None] == gg[None, :]
    sim = sim.masked_fill(same_g, -1e9)                      # self and same-prompt pairs out entirely
    logp = sim - torch.logsumexp(sim, 1, keepdim=True)
    pos = (yy[:, None] == yy[None, :]) & ~same_g
    keep = pos.any(1)
    return -((logp * pos).sum(1)[keep] / pos.sum(1)[keep]).mean()


def train_head(tr_inv, labels, kind, steps=600, batch=256, lr=1e-3, seed=SEED):
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    head = Head(d_out=256 if kind.startswith("supcon") else 1024).to(DEV)
    opt = torch.optim.AdamW(head.parameters(), lr=lr, weight_decay=1e-4)
    tr_set = set(tr_inv.tolist())
    comp_idx = np.array([i for i, o in enumerate(P_own) if o in tr_set])
    yy_all = torch.tensor(labels, device=DEV)
    gg_all = torch.tensor(g, device=DEV)
    head.train()
    for _ in range(steps):
        b = rng.choice(comp_idx, size=min(batch, len(comp_idx)), replace=False)
        own = torch.tensor(P_own[b], device=DEV)
        z = head(P_all[b])
        if kind.startswith("supcon"):
            loss = supcon_loss(z, yy_all[own], gg_all[own])
        elif kind == "distill_cos":
            loss = (1 - (z * D[own]).sum(1)).mean()
        else:  # distill_nce
            t = D[own]
            logits = z @ t.T / 0.05
            same = own[:, None] == own[None, :]
            logits = logits.masked_fill(same & ~torch.eye(len(b), dtype=torch.bool, device=DEV), -1e9)
            tgt = torch.arange(len(b), device=DEV)
            loss = (F.cross_entropy(logits, tgt) + F.cross_entropy(logits.T, tgt)) / 2
        opt.zero_grad(); loss.backward(); opt.step()
    head.eval()
    return head


def evaluate(Ztr, ytr, Zte, yte, gte):
    nn_ = nn_idx(Zte, gte)
    nn_macro, _ = macro_hit(yte, nn_)
    cent = l2(np.stack([Ztr[ytr == c].mean(0) for c in range(C)]))
    pred = (l2(Zte) @ cent.T).argmax(1)
    bacc = float(np.mean([(pred[yte == c] == c).mean() for c in range(C)]))
    return nn_macro, bacc, pred, nn_


def embed_with(head, idx, src=None):
    src = Pm if src is None else src
    with torch.no_grad():
        return head(torch.tensor(src[idx], device=DEV)).cpu().numpy()


def run_fold(k, method, n_train=None, seed=SEED):
    tr = np.where(fold != k)[0]
    te = np.where(fold == k)[0]
    if n_train is not None and n_train < len(tr):
        rng = np.random.default_rng(seed)
        groups = rng.permutation(np.unique(g[tr]))
        chosen, cnt = [], 0
        for gr in groups:
            ix = tr[g[tr] == gr]
            chosen.append(ix); cnt += len(ix)
            if cnt >= n_train:
                break
        tr = np.concatenate(chosen)
    labels = y.copy()
    if method == "supcon_shuf":
        labels = group_shuffle(y, g, np.random.default_rng(seed + k))
    teN = te[hasN[te]]
    if method == "frozen":
        Ztr, Zte, ZteN = Pm[tr], Pm[te], Nm[teN]
    elif method == "resid_U":
        Ut, Pt = U[tr], Pm[tr]
        W = np.linalg.solve(Ut.T @ Ut + 1.0 * np.eye(Ut.shape[1]), Ut.T @ Pt)
        Ztr, Zte, ZteN = Pm[tr] - U[tr] @ W, Pm[te] - U[te] @ W, Nm[teN] - U[teN] @ W
    else:
        head = train_head(tr, labels, method, seed=seed)
        Ztr, Zte, ZteN = embed_with(head, tr), embed_with(head, te), embed_with(head, teN, Nm)
    # genre control: same transform applied to the NO-behaviour completions of the same held-out prompts
    nmN, baN, _, _ = evaluate(Ztr, y[tr], ZteN, y[teN], g[teN])
    RUNN.append((nmN, baN))
    return evaluate(Ztr, y[tr], Zte, y[te], g[te]) + (te,)


def null_nn(k, Zte_method="frozen"):
    pass


RUNN = []
if MODE == "main":
    METHODS = ["frozen", "resid_U", "supcon", "supcon_shuf", "distill_cos", "distill_nce"]
    out = {"types": types}
    for meth in METHODS:
        RUNN.clear()
        nns, baccs, preds, tes = [], [], np.zeros(n, int), []
        nn_all = np.zeros(n, int)
        for k in range(NFOLD):
            nm, ba, pred, nn_, te = run_fold(k, meth)
            nns.append(nm); baccs.append(ba); preds[te] = pred; nn_all[te] = te[nn_]
        conf_nn = np.bincount(y * C + y[nn_all], minlength=C * C).reshape(C, C)
        conf_cl = np.bincount(y * C + preds, minlength=C * C).reshape(C, C)
        per_type = [float((y[nn_all] == y)[y == c].mean()) for c in range(C)]
        out[meth] = dict(nn_macro_mean=float(np.mean(nns)), nn_macro_sd=float(np.std(nns)), centroid_bacc=float(np.mean(baccs)),
                         centroid_bacc_sd=float(np.std(baccs)), nn_per_type=per_type, confusion_nn=conf_nn.tolist(),
                         confusion_centroid=conf_cl.tolist(), N_nn=float(np.mean([a for a, _ in RUNN])),
                         N_bacc=float(np.mean([b for _, b in RUNN])))
        print(f"{meth:<12} P: NN {np.mean(nns):.1%} ± {np.std(nns):.1%}, centroid bacc {np.mean(baccs):.1%} | "
              f"N (genre control): NN {out[meth]['N_nn']:.1%}, bacc {out[meth]['N_bacc']:.1%} | "
              + " ".join(f"{t[:6]} {v:.0%}" for t, v in zip(types, per_type)), flush=True)
    save("m2_heads", out)
else:
    sizes = [250, 500, 1000, 2000, 4000, None]
    out = {"sizes": [s or "all" for s in sizes]}
    for meth in ["frozen", "supcon", "distill_nce"]:
        res = []
        for s in sizes:
            nns, baccs = [], []
            RUNN.clear()
            for k in range(NFOLD):
                nm, ba, _, _, _ = run_fold(k, meth, n_train=s)
                nns.append(nm); baccs.append(ba)
            res.append(dict(n=s or "all", nn=float(np.mean(nns)), nn_sd=float(np.std(nns)), bacc=float(np.mean(baccs)),
                            bacc_sd=float(np.std(baccs)), N_nn=float(np.mean([a for a, _ in RUNN])),
                            N_bacc=float(np.mean([b for _, b in RUNN]))))
            print(f"{meth:<12} n_train {str(s or 'all'):>5}: P NN {np.mean(nns):.1%}, bacc {np.mean(baccs):.1%} | "
                  f"N NN {res[-1]['N_nn']:.1%}, bacc {res[-1]['N_bacc']:.1%}", flush=True)
            if meth == "frozen":
                break
        out[meth] = res
    save("m2_curve", out)
