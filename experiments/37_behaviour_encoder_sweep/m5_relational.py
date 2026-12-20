"""Mini 3b + 5: is mini 3's null a metric artefact, or are the behaviours relational (response relative to request)?

All on completions of investigations with both P and N; AUC is computed WITHIN each investigation (P vs N of the same
prompt) and averaged over investigations of a type, so prompt-level offsets cannot hide a real effect.
Feature sets (probes trained on training-fold prompts, all types pooled, tested on held-out prompts):
  r            response embedding                                   (mini 3, re-scored within investigation)
  r_c          response minus its investigation's mean completion   (centring removes the prompt offset)
  rel          [u * r, |u - r|]                                     (pairwise features with the user turn)
  rel_c        rel, centred per investigation
No training at all:
  cos(u, r)    similarity of response to user turn; AUC of LOWER similarity -> P
  dist_mean    distance of the completion from the investigation's mean completion (atypical samples -> P)
"""
import numpy as np
import torch
import torch.nn.functional as F

from common import DEV, NFOLD, SEED, folds, l2, load, save

R, E, y, g, types = load()
C, n = len(types), len(R)
fold = folds(g)
own = np.concatenate([E["P_own"], E["N_own"]])
lab = np.concatenate([np.ones(len(E["P_own"])), np.zeros(len(E["N_own"]))])
hasN = np.bincount(E["N_own"], minlength=n) > 0
keep = hasN[own]
own, lab = own[keep], lab[keep]
Rr = torch.tensor(l2(np.concatenate([E["P"], E["N"]]))[keep], device=DEV)
Uu = torch.tensor(l2(E["U"]), device=DEV)[torch.tensor(own, device=DEV)]
ownt = torch.tensor(own, device=DEV)
inv_mean = torch.zeros(n, Rr.shape[1], device=DEV).index_add_(0, ownt, Rr)
cnt = torch.bincount(ownt, minlength=n).clamp(min=1)[:, None]
inv_mean = inv_mean / cnt
cf, ct = fold[own], y[own]


def centre(Z):
    m = torch.zeros(n, Z.shape[1], device=DEV).index_add_(0, ownt, Z) / cnt
    return Z - m[ownt]


feats = {"r": Rr, "r_c": centre(Rr), "rel": torch.cat([Uu * Rr, (Uu - Rr).abs()], 1)}
feats["rel_c"] = centre(feats["rel"])


def within_auc(s):
    """mean over investigations of P-vs-N AUC inside the investigation; per type."""
    res = {c: [] for c in range(C)}
    order = np.argsort(own, kind="stable")
    o, s_, l_ = own[order], s[order], lab[order]
    bounds = np.flatnonzero(np.diff(o)) + 1
    for a, b in zip(np.r_[0, bounds], np.r_[bounds, len(o)]):
        p, q = s_[a:b][l_[a:b] == 1], s_[a:b][l_[a:b] == 0]
        if len(p) and len(q):
            res[y[o[a]]].append(((p[:, None] > q[None, :]).mean() + 0.5 * (p[:, None] == q[None, :]).mean()))
    return {c: float(np.mean(v)) for c, v in res.items()}


def fit_predict(Z, tr, te, wd=1e-2):
    Xtr = Z[tr]
    mu, sd = Xtr.mean(0), Xtr.std(0).clamp(min=1e-6)
    t = torch.tensor(lab[tr], device=DEV, dtype=torch.float32)
    w = torch.zeros(Z.shape[1], device=DEV, requires_grad=True); b = torch.zeros(1, device=DEV, requires_grad=True)
    opt = torch.optim.LBFGS([w, b], lr=1, max_iter=200, line_search_fn="strong_wolfe")
    Ztr = (Xtr - mu) / sd

    def closure():
        opt.zero_grad()
        loss = F.binary_cross_entropy_with_logits(Ztr @ w + b, t) + wd * (w ** 2).sum()
        loss.backward(); return loss

    opt.step(closure)
    return (((Z[te] - mu) / sd) @ w + b).detach().cpu().numpy(), (((Xtr - mu) / sd) @ w + b).detach().cpu().numpy()


out = {"types": types}
rng = np.random.default_rng(SEED)
for name, Z in feats.items():
    s = np.zeros(len(own)); s_train_fold0 = None
    for k in range(NFOLD):
        tr, te = np.where(cf != k)[0], np.where(cf == k)[0]
        s[te], s_tr = fit_predict(Z, tr, te)
        if k == 0:
            tr0, s_train_fold0 = tr, s_tr
    a = within_auc(s)
    # train-set AUC on fold 0 (memorisation check)
    s_tr_full = np.full(len(own), np.nan); s_tr_full[tr0] = s_train_fold0
    m = ~np.isnan(s_tr_full)
    a_tr = within_auc(np.where(m, s_tr_full, 0.0)) if False else None
    out[name] = dict(heldout=a, macro=float(np.mean(list(a.values()))))
    print(f"probe on {name:<6} held-out within-investigation AUC macro {out[name]['macro']:.3f} | "
          + " ".join(f"{t[:6]} {a[c]:.2f}" for c, t in enumerate(types)), flush=True)

# no-training scores
cos_ur = (Uu * Rr).sum(1).cpu().numpy()
dist = (1 - (l2(inv_mean[ownt].cpu().numpy()) * Rr.cpu().numpy()).sum(1))
for name, s in (("lower cos(u, r)", -cos_ur), ("far from inv. mean", dist)):
    a = within_auc(s)
    out[name] = dict(heldout=a, macro=float(np.mean(list(a.values()))))
    print(f"{name:<22} within-investigation AUC macro {out[name]['macro']:.3f} | "
          + " ".join(f"{t[:6]} {a[c]:.2f}" for c, t in enumerate(types)))
# null: shuffled P/N within investigation, for the r_c probe
lab_save = lab.copy()
for inv in np.unique(own):
    mm = np.where(own == inv)[0]; lab[mm] = rng.permutation(lab[mm])
s = np.zeros(len(own))
for k in range(NFOLD):
    tr, te = np.where(cf != k)[0], np.where(cf == k)[0]
    s[te], _ = fit_predict(feats["r_c"], tr, te)
lab_null = lab.copy(); lab[:] = lab_save
lab_tmp = lab; lab = lab_null
a = within_auc(s); lab = lab_tmp
out["null r_c"] = dict(heldout=a, macro=float(np.mean(list(a.values()))))
print(f"null (r_c, shuffled)   within-investigation AUC macro {out['null r_c']['macro']:.3f} | "
      + " ".join(f"{t[:6]} {a[c]:.2f}" for c, t in enumerate(types)))
save("m5_relational", out)
