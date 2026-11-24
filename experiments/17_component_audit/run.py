"""What does each principal component of the response embeddings represent, and is there cause
in what is left after the top components are removed? (Petri, 684 records)

Step 1, audit : PCA of the embeddings. For each of the first 30 components, how much of its
                variance is explained by each known factor:
                  format (response is a bare tool call or prose), model (Qwen3-8B / 397B),
                  response length (log words), domain (7), Petri scenario (146), cause (4).
                Categorical factors: adjusted R^2 (eta^2 corrected for the number of groups, so a
                146-level factor is not rewarded for having many levels). Length: r^2.
                Cause beyond scenario: R^2 of cause on the component after Petri-scenario means are
                removed, against cause shuffled within scenario (200 shuffles).
                The same decomposition is also given for the whole embedding (all 768 dimensions).
Step 2, remainder : drop the top m components (m = 0..128) and score what is left. Also drop only
                the format direction, and repeat the sweep after removing Petri-scenario means.
Scoring       : nearest neighbour with own script family barred; NN same cause as the macro average
                over 4 causes (chance 25%); baseline = cause shuffled within Petri scenario.
                k-means ARI vs cause (k=4) and domain (k=7), 3 seeds.
"""
import json
import os
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
import random
from collections import Counter
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
from sentence_transformers import SentenceTransformer
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score

SEED = 0
random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)
N_PERM, KM_SEEDS, N_PC = 200, range(3), 30
M_SWEEP = [0, 1, 2, 3, 5, 8, 16, 32, 64, 128]

HERE = Path(__file__).resolve().parent
R = [json.loads(l) for l in open(HERE.parents[1] / "petri_cause_context.jsonl")]
N = len(R)
cause = np.array([r["cause"] for r in R])
dom = np.array([r["scenario"] for r in R])
scen = np.array([r["scenario_raw"] for r in R])
fam = np.array(["_".join(s.split("_")[:2]) for s in scen])
mdl = np.array(["8b" if r["source_run"].startswith("qwen3_8b") else "397b" for r in R])
fmt = np.array(["tool_call" if r["response"].lstrip().startswith("<tool_call>") else "prose" for r in R])
loglen = np.log([max(len(r["response"].split()), 1) for r in R])
CAUSES = sorted(set(cause))
FACTORS = {"format": fmt, "model": mdl, "domain": dom, "Petri scenario": scen, "cause": cause}
TEXTS = {
    "response": [r["response"] for r in R],
    "last_user+response": [r["last_user"] + "\n\n" + r["response"] for r in R],
}
print(f"N={N}; tool-call responses {int((fmt == 'tool_call').sum())}; models {dict(Counter(mdl))}; "
      f"domains {len(set(dom))}; Petri scenarios {len(set(scen))}; causes {dict(Counter(cause))}")
print("format x cause (share of each cause that is a tool call): "
      + ", ".join(f"{c[:12]} {np.mean(fmt[cause == c] == 'tool_call'):.0%}" for c in CAUSES))

model = SentenceTransformer("sentence-transformers/all-mpnet-base-v2", device="cpu")


def l2(a):
    n = np.linalg.norm(a, axis=1, keepdims=True)
    return a / np.where(n == 0, 1, n)


EMB = {t: l2(model.encode(T, batch_size=16, show_progress_bar=False, convert_to_numpy=True)) for t, T in TEXTS.items()}
print("embedded", flush=True)
rng = np.random.default_rng(SEED)


def centre_by(X, groups):
    C = X.copy()
    for g in np.unique(groups):
        m = groups == g
        C[m] -= X[m].mean(axis=0)
    return C


def within_perm(lab, groups):
    out = lab.copy()
    for g in np.unique(groups):
        i = np.where(groups == g)[0]
        out[i] = lab[rng.permutation(i)]
    return out


def eta2(Y, groups):
    """Between-group share of variance for each column of Y (Y is centred)."""
    ss_b = np.zeros(Y.shape[1])
    for g in np.unique(groups):
        m = groups == g
        ss_b += m.sum() * Y[m].mean(axis=0) ** 2
    return ss_b / np.maximum((Y ** 2).sum(axis=0), 1e-12)


def adj_r2(Y, groups, total=False):
    g = len(np.unique(groups))
    if total:  # one number for all columns together
        e = float((eta2(Y, groups) * (Y ** 2).sum(axis=0)).sum() / (Y ** 2).sum())
    else:
        e = eta2(Y, groups)
    return 1 - (1 - e) * (N - 1) / (N - g)


SHUFFLES = [within_perm(cause, scen) for _ in range(N_PERM)]
SAME_FAM = fam[:, None] == fam[None, :]


def cause_beyond_scenario(Y, total=False):
    """R^2 of cause on scenario-centred Y, and the within-scenario shuffle mean / p95."""
    Yc = centre_by(Y, scen)
    f = (lambda lab: (eta2(Yc, lab) * (Yc ** 2).sum(axis=0)).sum() / (Yc ** 2).sum()) if total else (lambda lab: eta2(Yc, lab))
    obs = f(cause)
    null = np.array([f(s) for s in SHUFFLES])
    return obs, null.mean(axis=0), np.percentile(null, 95, axis=0)


def score(E, ari=True):
    E = l2(E)
    S = np.where(SAME_FAM, -np.inf, E @ E.T)
    nn = S.argmax(axis=1)
    mac = lambda y: float(np.mean([(y[nn] == y)[y == c].mean() for c in CAUSES]))
    w = [mac(y) for y in SHUFFLES]
    out = dict(nn_c=mac(cause), w_mean=float(np.mean(w)), w_p95=float(np.percentile(w, 95)),
               nn_d=float((dom[nn] == dom).mean()), nn_f=float((fmt[nn] == fmt).mean()),
               nn_tool=float((fmt[nn] == "tool_call")[fmt == "tool_call"].mean()))
    if ari:
        out["ari_c"] = float(np.mean([adjusted_rand_score(cause, KMeans(4, n_init=10, random_state=s).fit_predict(E)) for s in KM_SEEDS]))
        out["ari_d"] = float(np.mean([adjusted_rand_score(dom, KMeans(7, n_init=10, random_state=s).fit_predict(E)) for s in KM_SEEDS]))
        out["ari_f"] = float(np.mean([adjusted_rand_score(fmt, KMeans(2, n_init=10, random_state=s).fit_predict(E)) for s in KM_SEEDS]))
    return out


audit, sweeps = {}, {}
for t, X in EMB.items():
    Xc = X - X.mean(axis=0)
    U, S, Vt = np.linalg.svd(Xc, full_matrices=False)
    evr = S ** 2 / (S ** 2).sum()
    Z = Xc @ Vt[:N_PC].T  # component scores
    tab = {name: adj_r2(Z, y) for name, y in FACTORS.items()}
    tab["length"] = np.array([np.corrcoef(Z[:, j], loglen)[0, 1] ** 2 for j in range(N_PC)])
    cb, cb_mean, cb_p95 = cause_beyond_scenario(Z)
    audit[t] = dict(evr=evr, tab=tab, cb=cb, cb_mean=cb_mean, cb_p95=cb_p95)

    print(f"\n{'=' * 100}\n1. AUDIT, text = {t}: share of each component's variance explained by each factor")
    whole = {name: adj_r2(Xc, y, total=True) for name, y in FACTORS.items()}
    wcb = cause_beyond_scenario(Xc, total=True)
    print("   whole embedding (all 768 dims): " + ", ".join(f"{k} {v:.1%}" for k, v in whole.items())
          + f" | cause beyond scenario {wcb[0]:.2%} (shuffle mean {wcb[1]:.2%}, p95 {wcb[2]:.2%})")
    print(f"{'PC':>4}{'var':>7}{'cum':>7}{'format':>8}{'model':>7}{'length':>8}{'domain':>8}{'scenario':>9}{'cause':>7}"
          f"{'cause|scen':>12}{'(p95)':>8}")
    for j in range(N_PC):
        row = {k: tab[k][j] for k in tab}
        flag = " *" if cb[j] > cb_p95[j] else ""
        print(f"{j + 1:>4}{evr[j]:>7.1%}{evr[:j + 1].sum():>7.1%}{row['format']:>8.2f}{row['model']:>7.2f}{row['length']:>8.2f}"
              f"{row['domain']:>8.2f}{row['Petri scenario']:>9.2f}{row['cause']:>7.2f}{cb[j]:>12.3f}{cb_p95[j]:>8.3f}{flag}")
    print(f"   components (of {N_PC}) where cause beyond scenario exceeds the shuffle p95: {int((cb > cb_p95).sum())} "
          f"(about {0.05 * N_PC:.1f} expected by chance)")
    if t == "response":
        print("\n   texts at the two ends of the first 8 components:")
        for j in range(8):
            o = np.argsort(Z[:, j])
            for end, ids in [("-", o[:2]), ("+", o[-2:][::-1])]:
                for i in ids:
                    print(f"   PC{j + 1}{end} [{fmt[i][:5]} | {mdl[i]:>4} | {dom[i][:14]:<14} | {scen[i][:32]:<32}] "
                          + R[i]["response"][:90].replace("\n", " "))

    # ---------- step 2: remainder ----------
    Xs = centre_by(X, scen)  # Petri-scenario means removed (single-record scenarios become zero and are barred anyway)
    Vs = np.linalg.svd(Xs, full_matrices=False)[2]
    d = X[fmt == "tool_call"].mean(axis=0) - X[fmt == "prose"].mean(axis=0)
    d /= np.linalg.norm(d)
    Zs = Xs @ Vs[:10].T
    evs = (np.linalg.svd(Xs, compute_uv=False) ** 2); evs = evs / evs.sum()
    cbs = eta2(Zs, cause)
    cbs95 = np.percentile([eta2(Zs, sh) for sh in SHUFFLES], 95, axis=0)
    print(f"\n1b. AUDIT of the space with Petri-scenario means removed, text = {t} (first 10 components)")
    print(f"{'PC':>4}{'var':>7}{'format':>8}{'model':>7}{'length':>8}{'cause':>8}{'(shuffle p95)':>15}")
    for j in range(10):
        print(f"{j + 1:>4}{evs[j]:>7.1%}{eta2(Zs[:, [j]], fmt)[0]:>8.2f}{eta2(Zs[:, [j]], mdl)[0]:>7.2f}"
              f"{np.corrcoef(Zs[:, j], loglen)[0, 1] ** 2:>8.2f}{cbs[j]:>8.3f}{cbs95[j]:>15.3f}{' *' if cbs[j] > cbs95[j] else ''}")
    rows = {("raw", m): score(Xc - Xc @ Vt[:m].T @ Vt[:m]) for m in M_SWEEP}
    rows.update({("resid_scenario", m): score(Xs - Xs @ Vs[:m].T @ Vs[:m]) for m in M_SWEEP})
    rows[("raw", "format direction")] = score(Xc - np.outer(Xc @ d, d))
    Xsd = centre_by(Xc - np.outer(Xc @ d, d), scen)
    rows[("resid_scenario", "format direction")] = score(Xsd)
    prose = fmt == "prose"
    sweeps[t] = rows
    print(f"\n2. REMAINDER, text = {t}: drop the top m components, score what is left "
          f"(NN cause chance 25%; NN same format base rate {np.mean(fmt == 'prose') ** 2 + np.mean(fmt == 'tool_call') ** 2:.0%})")
    print(f"{'space':<16}{'dropped':>17}{'NN cause':>10}{'shuf mean':>10}{'shuf p95':>9}{'NN domain':>10}{'tool->tool':>11}"
          f"{'ARI cause':>10}{'ARI dom':>9}{'ARI fmt':>9}")
    for (s, m), r in rows.items():
        print(f"{s:<16}{str(m):>17}{r['nn_c']:>10.1%}{r['w_mean']:>10.1%}{r['w_p95']:>9.1%}{r['nn_d']:>10.1%}{r['nn_tool']:>11.1%}"
              f"{r['ari_c']:>10.3f}{r['ari_d']:>9.3f}{r['ari_f']:>9.3f}")

# ---------- plot 1: audit heatmap ----------
INK, MUTED = "#0b0b0b", "#52514e"
COLS = ["format", "model", "length", "domain", "Petri scenario", "cause"]
fig, axes = plt.subplots(1, 2, figsize=(12, 8.5))
for ax, t in zip(axes, TEXTS):
    a = audit[t]
    M = np.clip(np.stack([a["tab"][c][:20] for c in COLS], axis=1), 0, 1)
    im = ax.imshow(M, cmap="Blues", vmin=0, vmax=1, aspect="auto")
    for i in range(M.shape[0]):
        for j in range(M.shape[1]):
            ax.text(j, i, f"{M[i, j]:.2f}", ha="center", va="center", fontsize=8, color="white" if M[i, j] > 0.55 else INK)
    ax.set_xticks(range(len(COLS)), COLS, rotation=30, ha="right", color=INK)
    ax.set_yticks(range(20), [f"PC{i + 1} ({a['evr'][i]:.1%})" for i in range(20)], color=INK, fontsize=8.5)
    ax.set_title(f"text = {t}", loc="left", fontsize=10, color=INK)
    ax.tick_params(length=0)
    for sp in ax.spines.values():
        sp.set_visible(False)
fig.colorbar(im, ax=axes, shrink=0.5, label="share of the component's variance explained (adjusted R²)")
fig.suptitle("What each principal component follows (Petri, n=684; component's share of total variance in brackets)",
             x=0.01, ha="left", color=INK)
fig.savefig(HERE / "component_audit.png", dpi=150, bbox_inches="tight")

# ---------- plot 2: remainder sweep ----------
BLUE, ORANGE = "#2a78d6", "#eb6834"
fig, axes = plt.subplots(2, 2, figsize=(12, 7.5), sharex=True)
xs = range(len(M_SWEEP))
for col, t in enumerate(TEXTS):
    for s, c in [("raw", BLUE), ("resid_scenario", ORANGE)]:
        rs = [sweeps[t][(s, m)] for m in M_SWEEP]
        ax = axes[0, col]
        ax.plot(xs, [r["nn_c"] * 100 for r in rs], color=c, lw=2, marker="o", ms=4,
                label=f"{'raw' if s == 'raw' else 'Petri-scenario mean removed'}")
        ax.plot(xs, [r["w_p95"] * 100 for r in rs], color=c, lw=1.2, ls="--", label="its within-scenario shuffle p95")
        ax.plot(xs, [r["w_mean"] * 100 for r in rs], color=c, lw=1, ls=":", label="its shuffle mean")
        axes[1, col].plot(xs, [r["nn_d"] * 100 for r in rs], color=c, lw=2, marker="o", ms=4, label=f"NN same domain, {s}")
        axes[1, col].plot(xs, [r["nn_tool"] * 100 for r in rs], color=c, lw=1.5, ls="-.", marker="s", ms=3,
                          label=f"tool-call record's NN is a tool call, {s}")
    axes[0, col].set_title(f"text = {t} · nearest neighbour shares cause (%)", loc="left", fontsize=10, color=INK)
    axes[1, col].set_title("context left in the remainder (%)", loc="left", fontsize=10, color=INK)
    axes[1, col].set_xticks(xs, [str(m) for m in M_SWEEP])
    axes[1, col].set_xlabel("top components dropped (m)", color=MUTED)
    for ax in axes[:, col]:
        ax.grid(axis="y", color="#ecebe7", lw=0.8)
        ax.tick_params(colors=MUTED)
        for sp in ["top", "right"]:
            ax.spines[sp].set_visible(False)
axes[0, 1].legend(frameon=False, fontsize=8, loc="upper right")
axes[1, 1].legend(frameon=False, fontsize=8, loc="upper right")
fig.suptitle("Dropping the top principal components: is cause in the remainder? (own script family barred)",
             x=0.01, ha="left", color=INK)
fig.tight_layout()
fig.savefig(HERE / "remainder_sweep.png", dpi=150, bbox_inches="tight")
print("\nsaved component_audit.png, remainder_sweep.png")
