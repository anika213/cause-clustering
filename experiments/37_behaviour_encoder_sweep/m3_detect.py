"""Mini 3: is the behaviour visible in a single completion, in a way that carries over to new prompts?

Task with no genre confound: completion shows the investigation's behaviour (P) or not (N); both come from the same
prompt, so topic and task are matched. Per type: linear probe (frozen bge-m3, standardised, L2 logistic, class
balanced) trained on training-fold prompts of that type, AUC on held-out prompts of every type (transfer matrix).
'all' = one probe trained on all types. Null: P/N labels shuffled within each investigation (AUC ~ 0.5 band).
Mini 4 (same script): type assignment from behaviour directions, genre-free by construction.
  For each held-out investigation, s_t = mean_P(w_t . x) - mean_N(w_t . x) per type direction t (fold-trained).
  Predicted type = argmax_t of s_t / sd_t (sd over held-out completions). Control: the same with a random half of
  the N completions playing 'P' (no behaviour difference) should be at chance.
"""
import numpy as np
import torch
import torch.nn.functional as F

from common import DEV, NFOLD, SEED, folds, l2, load, save

R, E, y, g, types = load()
C, n = len(types), len(R)
fold = folds(g)
X = torch.tensor(l2(np.concatenate([E["P"], E["N"]])), device=DEV)
own = np.concatenate([E["P_own"], E["N_own"]])
lab = np.concatenate([np.ones(len(E["P_own"])), np.zeros(len(E["N_own"]))])
hasN = np.bincount(E["N_own"], minlength=n) > 0
ok_c = hasN[own]                                   # only investigations with both P and N
ctype, cfold = y[own], fold[own]
rng = np.random.default_rng(SEED)


def auc(s, l):
    order = np.argsort(s)
    r = np.empty(len(s)); r[order] = np.arange(1, len(s) + 1)
    n1, n0 = l.sum(), (1 - l).sum()
    return float((r[l == 1].sum() - n1 * (n1 + 1) / 2) / max(n1 * n0, 1))


def fit(idx, labels, wd=1e-2, steps=200):
    Xtr = X[idx]
    mu, sd = Xtr.mean(0), Xtr.std(0).clamp(min=1e-6)
    Z = (Xtr - mu) / sd
    t = torch.tensor(labels, device=DEV, dtype=torch.float32)
    pw = (1 - t).sum() / t.sum().clamp(min=1)
    w = torch.zeros(X.shape[1], device=DEV, requires_grad=True); b = torch.zeros(1, device=DEV, requires_grad=True)
    opt = torch.optim.LBFGS([w, b], lr=1, max_iter=steps, line_search_fn="strong_wolfe")

    def closure():
        opt.zero_grad()
        loss = F.binary_cross_entropy_with_logits(Z @ w + b, t, pos_weight=pw) + wd * (w ** 2).sum()
        loss.backward(); return loss

    opt.step(closure)
    return lambda Xq: (((Xq - mu) / sd) @ w + b).detach().cpu().numpy()


def within_inv_shuffle(idx):
    out = lab[idx].copy()
    o = own[idx]
    for inv in np.unique(o):
        m = np.where(o == inv)[0]
        out[m] = rng.permutation(out[m])
    return out


trainers = list(range(C)) + ["all"]
transfer = np.zeros((C + 1, C)); null_auc = np.zeros((C + 1, C))
scores = {t: np.zeros(len(own)) for t in trainers}
for k in range(NFOLD):
    tr_mask, te_mask = ok_c & (cfold != k), ok_c & (cfold == k)
    for t in trainers:
        idx = np.where(tr_mask & ((ctype == t) if t != "all" else True))[0]
        f = fit(idx, lab[idx])
        te = np.where(te_mask)[0]
        scores[t][te] = f(X[te])
        if k == 0:  # one shuffled-label fit per trainer, fold 0 only (null band)
            fn = fit(idx, within_inv_shuffle(idx))
            sn = fn(X[te])
            row = C if t == "all" else t
            null_auc[row] = [auc(sn[ctype[te] == c], lab[te][ctype[te] == c]) for c in range(C)]
for i, t in enumerate(trainers):
    row = C if t == "all" else t
    transfer[row] = [auc(scores[t][ok_c & (ctype == c)], lab[ok_c & (ctype == c)]) for c in range(C)]

print("held-out AUC, P vs N completions of the same prompt (rows: probe trained on; cols: tested on)")
print(f"{'':<16}" + "".join(f"{t[:9]:>10}" for t in types))
for i in range(C + 1):
    name = "all types" if i == C else types[i][:15]
    print(f"{name:<16}" + "".join(f"{v:>10.2f}" for v in transfer[i]))
print("null (fold 0, shuffled within investigation): mean {:.3f}, max {:.3f}".format(null_auc.mean(), null_auc.max()))

# ---- mini 4: type assignment from behaviour directions
S = np.stack([scores[c] for c in range(C)], 1)               # held-out scores per completion per type direction
sd = S[ok_c].std(0)
inv_ok = np.where(hasN)[0]
P_mask, N_mask = lab == 1, lab == 0


def assign(pos_mask, neg_mask):
    pred = np.full(n, -1)
    for i in inv_ok:
        a, b = (own == i) & pos_mask, (own == i) & neg_mask
        if a.any() and b.any():
            pred[i] = int(np.argmax((S[a].mean(0) - S[b].mean(0)) / sd))
    m = pred >= 0
    bacc = float(np.mean([(pred[m & (y == c)] == c).mean() for c in range(C)]))
    return bacc, pred


bacc, pred = assign(P_mask, N_mask)
# control: split each investigation's N completions in two halves, one playing 'P'
half = np.zeros(len(own), bool)
for i in inv_ok:
    m = np.where((own == i) & N_mask)[0]
    half[m[: len(m) // 2]] = True
bacc_ctrl, _ = assign(N_mask & half, N_mask & ~half)
per = [float((pred[y == c] == c).mean()) for c in range(C)]
print(f"\nmini 4: type from behaviour directions (P - N), balanced accuracy {bacc:.1%} (chance {1 / C:.0%}); "
      f"control N-half vs N-half {bacc_ctrl:.1%}")
print("per type:", ", ".join(f"{t[:10]} {v:.0%}" for t, v in zip(types, per)))
save("m3_detect", dict(types=types, transfer_auc=transfer.tolist(), null_auc=null_auc.tolist(),
                       m4_bacc=bacc, m4_bacc_control=bacc_ctrl, m4_per_type=per,
                       m4_confusion=np.bincount(y[pred >= 0] * C + pred[pred >= 0], minlength=C * C).reshape(C, C).tolist()))
