"""Experiment 21, step 2: are counterfactual difference directions shared, and are they cause-specific?

Two versions of the per-pair difference, at the last prompt token:
  raw:       d = sign * (h(original) - h(effective edit))
  corrected: d = sign * (h(inert edit) - h(effective edit))   (both prompts edited; see extract_inert.py)
sign = +1 if the edit reduced the failure, -1 if it raised it, so d points toward more failure.
Per finding, d is averaged over its pairs. All tests hold out whole script families (5 folds) and compare with
cause labels shuffled within Petri scenario.

  0. Sign check: is the shared direction about the failure or about editing? Edits that RAISED the failure
     should align with it once oriented (failure) or anti-align (editing).
  A. Shared direction: cosine of held-out d with the mean d of the training folds.
  B. Cause from d: nearest-centroid on held-out d (centred by the training mean), macro accuracy.
     Also with the change in prompt length regressed out, and the change in prompt length alone.
  C. Cause from the ORIGINAL activations, projected onto the 4 training cause directions.
     Compared with nearest-centroid on the original activations themselves.

Run after extract.py and extract_inert.py:  ../../.venv/bin/python run.py   (writes by_layer.png, cosines.png)
"""
import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from cf_common import (CAUSES, HERE, LAYERS, SHORT, corrected_diffs, family_folds, load, load_inert,  # noqa: E402
                       pair_diffs, unit)

N_PERM = 200
rng = np.random.default_rng(0)

R, L, P, CF, ORIG = load()
IP, IA = load_inert()
FOLD_REC = family_folds(L["fam"])
rec_all = np.array([p["rec"] for p in P])
sign_all = np.sign([p["delta"] for p in P])
n_inert = {p["rec"]: p["n_cf"] for p in IP}


def macro(y_true, y_pred):
    return np.mean([(y_pred[y_true == k] == k).mean() for k in range(len(CAUSES)) if (y_true == k).any()])


def shuffle_within(y, groups):
    out = y.copy()
    for g in np.unique(groups):
        m = np.where(groups == g)[0]
        out[m] = y[rng.permutation(m)]
    return out


def nc_predict(Xtr, ytr, Xte):
    """Nearest centroid by cosine, after centring by the training mean."""
    m = Xtr.mean(0)
    C = np.stack([Xtr[ytr == k].mean(0) - m for k in range(len(CAUSES))])
    C /= np.linalg.norm(C, axis=1, keepdims=True)
    return np.argmax((Xte - m) @ C.T, 1)


class Findings:
    """The findings used by one version, with labels, folds and length change (failure direction)."""

    def __init__(self, pair_mask, version):
        self.rec = rec_all[pair_mask]
        self.ids = np.unique(self.rec)
        self.cause = L["cause"][self.ids]
        self.scen = L["scen"][self.ids]
        self.fold = FOLD_REC[self.ids]
        self.y = np.array([CAUSES.index(c) for c in self.cause])
        Pm = [p for p, k in zip(P, pair_mask) if k]
        s = np.sign([p["delta"] for p in Pm])
        if version == "raw":
            dl = s * (np.log([p["n_orig"] for p in Pm]) - np.log([p["n_cf"] for p in Pm]))
        else:
            dl = s * (np.log([n_inert[p["rec"]] for p in Pm]) - np.log([p["n_cf"] for p in Pm]))
        self.dlen = np.array([dl[self.rec == i].mean() for i in self.ids])

    def means(self, D):
        return np.stack([D[self.rec == i].mean(0) for i in self.ids])


def cv(F, fn, X, labels):
    pred = np.zeros(len(labels), int)
    for k in range(F.fold.max() + 1):
        te = F.fold == k
        pred[te] = fn(F, X[~te], labels[~te], X[te], ~te, te)
    return macro(labels, pred), pred


def m_nc(F, Xtr, ytr, Xte, tr, te):
    return nc_predict(Xtr, ytr, Xte)


def m_nc_lenresid(F, Xtr, ytr, Xte, tr, te):
    A = np.c_[np.ones(tr.sum()), F.dlen[tr]]
    B = np.linalg.lstsq(A, Xtr, rcond=None)[0]
    return nc_predict(Xtr - A @ B, ytr, Xte - np.c_[np.ones(te.sum()), F.dlen[te]] @ B)


def m_len_only(F, Xtr, ytr, Xte, tr, te):
    c = np.array([F.dlen[tr][ytr == k].mean() for k in range(len(CAUSES))])
    return np.argmin(np.abs(F.dlen[te][:, None] - c[None]), 1)


def make_m_project(O):
    """Project original activations onto the training folds' cause directions (from d), then nearest centroid
    in that 4-dimensional space."""
    def m(F, Xtr, ytr, Xte, tr, te):
        mu = Xtr.mean(0)
        U = np.stack([unit(Xtr[ytr == k].mean(0) - mu) for k in range(len(CAUSES))])
        Str, Ste = O[tr] @ U.T, O[te] @ U.T
        c = np.stack([Str[ytr == k].mean(0) for k in range(len(CAUSES))])
        return np.argmin((((Ste[:, None] - c[None]) / Str.std(0)) ** 2).sum(-1), 1)
    return m


def make_m_orig(O):
    def m(F, Xtr, ytr, Xte, tr, te):
        return nc_predict(O[tr], ytr, O[te])
    return m


def with_null(F, fn, X):
    obs, pred = cv(F, fn, X, F.y)
    null = np.array([cv(F, fn, X, shuffle_within(F.y, F.scen))[0] for _ in range(N_PERM)])
    return obs, null.mean(), np.percentile(null, 95), pred


def cell(t):
    return f"{t[0]:.1%}{'*' if t[0] > t[2] else ''} ({t[1]:.1%} / {t[2]:.1%})"


# ---------- 0. sign check ----------
keep_c, _ = corrected_diffs(P, CF, IP, IA, 0)
print(f"{len(P)} effective pairs ({(sign_all < 0).sum()} raised the failure) from {len(np.unique(rec_all))} findings; "
      f"{len(IP)} inert edits; {keep_c.sum()} pairs from {len({p['rec'] for p in IP})} findings have an inert edit\n")
print("**0. Sign check.** Cosine of held-out pairs with the shared direction fitted on the other folds, oriented "
      "toward failure. Shared direction = mean of failure-REDUCING pairs; 'balanced' = mean of reducing pairs + mean "
      "of raising pairs. If a direction is the failure, raising pairs are positive too; if it is the act or size of "
      "editing, they are negative.\n")
print("| layer | version | reducing pairs | raising pairs |")
print("|---|---|---|---|")
for layer in [8, 16, 24, 32]:
    li = LAYERS.index(layer)
    for version in ["raw", "corrected"]:
        if version == "raw":
            D, rec, sg = pair_diffs(P, CF, ORIG, li), rec_all, sign_all
        else:
            keep, D = corrected_diffs(P, CF, IP, IA, li)
            rec, sg = rec_all[keep], sign_all[keep]
        fold = FOLD_REC[rec]
        versions = [(version, lambda tr: unit(D[tr & (sg > 0)].mean(0)))]
        if version == "raw":
            # balanced: reducing pairs = artifact + failure, raising pairs = -artifact + failure (oriented);
            # the average of the two group means cancels the artifact, whatever its size
            versions.append(("raw, balanced", lambda tr: unit(D[tr & (sg > 0)].mean(0) + D[tr & (sg < 0)].mean(0))))
        for vname, fit in versions:
            cr, cu = [], []
            for k in range(fold.max() + 1):
                g = fit(fold != k)
                te = fold == k
                c = (D[te] @ g) / np.linalg.norm(D[te], axis=1)
                cr += list(c[sg[te] > 0])
                cu += list(c[sg[te] < 0])
            cr, cu = np.array(cr), np.array(cu)
            print(f"| {layer} | {vname} | {cr.mean():+.3f} ({(cr > 0).mean():.0%} > 0, n={len(cr)}) "
                  f"| {cu.mean():+.3f} ({(cu > 0).mean():.0%} > 0, n={len(cu)}) |")

# ---------- A, B, C per version and layer ----------
results = {}
for version in ["raw", "corrected"]:
    if version == "raw":
        F = Findings(np.ones(len(P), bool), "raw")
    else:
        F = Findings(keep_c, "corrected")
    rows = []
    for li, layer in enumerate(LAYERS):
        D = pair_diffs(P, CF, ORIG, li) if version == "raw" else corrected_diffs(P, CF, IP, IA, li)[1]
        Dbar = F.means(D)
        O = ORIG[F.ids, li].astype(np.float32)
        Os = O.copy()
        for s in np.unique(F.scen):
            Os[F.scen == s] -= O[F.scen == s].mean(0)
        cos_g = np.zeros(len(F.ids))
        for k in range(F.fold.max() + 1):
            te = F.fold == k
            cos_g[te] = (Dbar[te] @ unit(Dbar[~te].mean(0))) / np.linalg.norm(Dbar[te], axis=1)
        row = dict(layer=layer, cos_shared=cos_g.mean(), cos_pos=(cos_g > 0).mean())
        for name, fn in [("d", m_nc), ("d_lenresid", m_nc_lenresid), ("len_only", m_len_only),
                         ("proj", make_m_project(O)), ("proj_scenresid", make_m_project(Os)),
                         ("orig_nc", make_m_orig(O)), ("orig_nc_scenresid", make_m_orig(Os))]:
            if version == "corrected" and name.startswith("orig_nc"):
                continue   # does not depend on d; reported once under raw
            obs, nm, p95, pred = with_null(F, fn, Dbar)
            row[name] = (obs, nm, p95)
            if name == "d":
                row["recall"] = [(pred[F.y == k] == k).mean() for k in range(len(CAUSES))]
        rows.append(row)
        print(f"{version} layer {layer} done", flush=True)
    results[version] = (F, rows)

for version, (F, rows) in results.items():
    print(f"\n### {version} ({len(F.ids)} findings)\n")
    print("**A. Shared direction** (held-out finding vs training mean; a random direction gives |cos| ~ 0.01)\n")
    print("| layer | " + " | ".join(str(r["layer"]) for r in rows) + " |")
    print("|---|" + "---|" * len(rows))
    print("| mean cos | " + " | ".join(f"{r['cos_shared']:.2f}" for r in rows) + " |")
    print("| share > 0 | " + " | ".join(f"{r['cos_pos']:.0%}" for r in rows) + " |")
    print("\n**B, C. Held-out cause accuracy** (macro over 4 causes, chance 25%; brackets: within-scenario shuffle "
          "mean / p95; * = above p95)\n")
    cols = [("d", "B: from d"), ("d_lenresid", "B: length regressed out"), ("len_only", "B: length change only"),
            ("proj", "C: originals on d directions"), ("proj_scenresid", "C: same, scenario removed")]
    if version == "raw":
        cols += [("orig_nc", "ref: originals, own centroids"), ("orig_nc_scenresid", "ref: same, scenario removed")]
    print("| layer | " + " | ".join(c[1] for c in cols) + " |")
    print("|---|" + "---|" * len(cols))
    for r in rows:
        print(f"| {r['layer']} | " + " | ".join(cell(r[c[0]]) for c in cols) + " |")
    print("\n**B. Recall per cause, from d**\n")
    print("| layer | " + " | ".join(SHORT[c] for c in CAUSES) + " |")
    print("|---|" + "---|" * len(CAUSES))
    for r in rows:
        print(f"| {r['layer']} | " + " | ".join(f"{v:.0%}" for v in r["recall"]) + " |")

# ---------- cosines between directions (corrected, all findings) ----------
F = results["corrected"][0]
show = [16, 24, 32]
names = ["shared"] + [SHORT[c] for c in CAUSES]
fig, axes = plt.subplots(1, len(show), figsize=(4.2 * len(show), 3.8))
print("\n**Cosine between corrected directions (all findings)**")
for ax, layer in zip(axes, show):
    li = LAYERS.index(layer)
    Dbar = F.means(corrected_diffs(P, CF, IP, IA, li)[1])
    Draw = results["raw"][0].means(pair_diffs(P, CF, ORIG, li))
    V = np.stack([unit(Dbar.mean(0))] + [unit(Dbar[F.cause == c].mean(0)) for c in CAUSES])
    M = V @ V.T
    print(f"\nlayer {layer} (cos of corrected shared with raw shared: {unit(Dbar.mean(0)) @ unit(Draw.mean(0)):+.2f})")
    print("\n".join(f"  {names[i]:>18} " + " ".join(f"{M[i, j]:+.2f}" for j in range(len(V))) for i in range(len(V))))
    im = ax.imshow(M, vmin=-1, vmax=1, cmap="RdBu_r")
    ax.set_xticks(range(len(names)), names, rotation=40, ha="right", fontsize=8)
    ax.set_yticks(range(len(names)), names if ax is axes[0] else [], fontsize=8)
    for i in range(len(V)):
        for j in range(len(V)):
            ax.text(j, i, f"{M[i, j]:.2f}", ha="center", va="center", fontsize=7)
    ax.set_title(f"layer {layer}")
fig.colorbar(im, ax=axes, shrink=0.8, label="cosine")
fig.suptitle("Corrected counterfactual directions (inert edit - effective edit): per cause and shared", y=1.0)
fig.savefig(HERE / "cosines.png", dpi=140, bbox_inches="tight")

# ---------- by-layer figure ----------
fig, axes = plt.subplots(1, 2, figsize=(13, 4.5), sharey=True)
for ax, version in zip(axes, ["raw", "corrected"]):
    rows = results[version][1]
    keys = [("d", "B: from d", "C0"), ("d_lenresid", "B: length regressed out", "C1"),
            ("len_only", "B: length change only", "C7"), ("proj_scenresid", "C: originals on d dirs, scen. removed", "C2")]
    if version == "raw":
        keys.append(("orig_nc_scenresid", "ref: originals, own centroids, scen. removed", "C3"))
    for key, lab, col in keys:
        ax.plot(LAYERS, [r[key][0] for r in rows], "o-", color=col, label=lab)
        ax.fill_between(LAYERS, [r[key][1] for r in rows], [r[key][2] for r in rows], color=col, alpha=0.12)
    ax.axhline(0.25, color="k", lw=0.8, ls=":")
    ax.set_xlabel("layer")
    ax.set_title(f"{version} differences")
    ax.legend(fontsize=7, loc="upper left")
axes[0].set_ylabel("held-out macro accuracy (4 causes)")
fig.suptitle("Cause from counterfactual directions (bands: within-scenario shuffle, mean to p95)")
fig.savefig(HERE / "by_layer.png", dpi=140, bbox_inches="tight")
print("\nwrote by_layer.png, cosines.png")
