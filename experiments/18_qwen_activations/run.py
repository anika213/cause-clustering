"""Experiment 18: audit and cluster Qwen3-8B's own activations on its Petri transcripts.

Needs cache/acts.npz from extract.py (458 Qwen3-8B records; residual stream at 9 depths, at the last
prompt token and averaged over the response).

For every depth and place, the same analysis as experiment 17:
  - share of the whole activation variance explained by format, domain, Petri scenario, cause
    (adjusted R^2), and cause beyond scenario against a within-scenario shuffle;
  - nearest neighbour (cosine on centred activations, own script family barred): same cause (macro
    average, vs within-scenario shuffle), same domain, tool-call -> tool-call;
  - the same with Petri-scenario means removed.
Reference: mpnet embeddings of the same 458 records.
Detailed component audit at the two depths fixed in advance for experiments 19 and 20 (layers 16 and 32,
last prompt token); their top components are saved to cache/components.npz.
"""
import os
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
from collections import Counter
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from qwen_common import CACHE, LAYERS, labels, load_records

SEED, N_PERM, N_PC = 0, 200, 20
PICK = [16, 32]  # depths decoded in 19 / 20, fixed in advance
HERE = Path(__file__).resolve().parent
R = load_records()
N = len(R)
L = labels(R)
cause, dom, scen, fam, fmt = L["cause"], L["dom"], L["scen"], L["fam"], L["fmt"]
z = np.load(CACHE / "acts.npz", allow_pickle=True)
assert z["done"].all(), "run extract.py first"
logp = np.log(z["n_prompt"])
CAUSES = sorted(set(cause))
FACTORS = {"format": fmt, "domain": dom, "Petri scenario": scen, "cause": cause}
CONT = {"response length": L["loglen"], "prompt length": logp}
rng = np.random.default_rng(SEED)
print(f"N={N}; causes {dict(Counter(cause))}; tool-call {int((fmt == 'tool_call').sum())}; domains {len(set(dom))}; "
      f"Petri scenarios {len(set(scen))}; script families {len(set(fam))}")


def l2(a):
    n = np.linalg.norm(a, axis=1, keepdims=True)
    return a / np.where(n == 0, 1, n)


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


SHUFFLES = [within_perm(cause, scen) for _ in range(N_PERM)]
SAME_FAM = fam[:, None] == fam[None, :]


def between(Y, groups):
    ss = np.zeros(Y.shape[1])
    for g in np.unique(groups):
        m = groups == g
        ss += m.sum() * Y[m].mean(axis=0) ** 2
    return ss


def adj(e, groups):
    return 1 - (1 - e) * (N - 1) / (N - len(np.unique(groups)))


def whole(Xc):
    """Adjusted R^2 of each factor over all dimensions, and cause beyond scenario vs shuffle."""
    tot = (Xc ** 2).sum()
    out = {k: adj(between(Xc, y).sum() / tot, y) for k, y in FACTORS.items()}
    Xs = centre_by(Xc, scen)
    ts = (Xs ** 2).sum()
    null = [between(Xs, s).sum() / ts for s in SHUFFLES[:50]]
    out["cause|scen"], out["cause|scen p95"] = between(Xs, cause).sum() / ts, float(np.percentile(null, 95))
    return out


def nn_score(E):
    E = l2(E)
    S = np.where(SAME_FAM, -np.inf, E @ E.T)
    nn = S.argmax(axis=1)
    mac = lambda y: float(np.mean([(y[nn] == y)[y == c].mean() for c in CAUSES]))
    w = [mac(y) for y in SHUFFLES]
    return dict(nn_c=mac(cause), w_mean=float(np.mean(w)), w_p95=float(np.percentile(w, 95)),
                nn_d=float((dom[nn] == dom).mean()), nn_tool=float((fmt[nn] == "tool_call")[fmt == "tool_call"].mean()))


def analyse(X):
    Xc = X - X.mean(axis=0)
    return dict(whole=whole(Xc), raw=nn_score(Xc), resid=nn_score(centre_by(X, scen)))


def line(name, a):
    w, r, s = a["whole"], a["raw"], a["resid"]
    star = "*" if w["cause|scen"] > w["cause|scen p95"] else " "
    return (f"{name:<28}{w['format']:>7.1%}{w['domain']:>8.1%}{w['Petri scenario']:>9.1%}{w['cause']:>7.1%}"
            f"{w['cause|scen']:>9.2%}{star}{w['cause|scen p95']:>7.2%} |{r['nn_c']:>7.1%}{r['w_mean']:>7.1%}{r['w_p95']:>7.1%}"
            f"{r['nn_d']:>7.1%}{r['nn_tool']:>7.1%} |{s['nn_c']:>7.1%}{s['w_mean']:>7.1%}{s['w_p95']:>7.1%}{s['nn_d']:>7.1%}")


HDR = (f"{'':<28}{'--- share of variance (adj R2) ---':^48}|{'--- raw: NN ---':^35}|{'--- scenario mean removed: NN ---':^28}\n"
       f"{'representation':<28}{'format':>7}{'domain':>8}{'scenario':>9}{'cause':>7}{'cause|scen':>10}{'p95':>7} |"
       f"{'cause':>7}{'shuf':>7}{'p95':>7}{'domain':>7}{'tool':>7} |{'cause':>7}{'shuf':>7}{'p95':>7}{'domain':>7}")
print(f"\nNN: own script family barred. NN cause = macro over {len(CAUSES)} causes (chance {1 / len(CAUSES):.0%}); "
      f"'tool' = share of tool-call records whose NN is a tool call (base rate {np.mean(fmt == 'tool_call'):.0%})\n")
print(HDR)
res = {}
for place in ["last_prompt", "response_mean"]:
    for j, layer in enumerate(LAYERS):
        res[(place, layer)] = analyse(z[place][:, j].astype(np.float32))
        print(line(f"{place} L{layer}", res[(place, layer)]), flush=True)

# ---------- mpnet reference on the same records ----------
from sentence_transformers import SentenceTransformer
st = SentenceTransformer("sentence-transformers/all-mpnet-base-v2", device="cpu")
for name, T in [("mpnet response", [r["response"] for r in R]),
                ("mpnet last_user+response", [r["last_user"] + "\n\n" + r["response"] for r in R])]:
    res[name] = analyse(l2(st.encode(T, batch_size=16, show_progress_bar=False, convert_to_numpy=True)))
    print(line(name, res[name]))

# ---------- component audit at the picked depths ----------
comp = {}
for layer in PICK:
    X = z["last_prompt"][:, LAYERS.index(layer)].astype(np.float32)
    mu = X.mean(axis=0)
    Xc = X - mu
    U, S, Vt = np.linalg.svd(Xc, full_matrices=False)
    evr = S ** 2 / (S ** 2).sum()
    Z = Xc @ Vt[:N_PC].T
    tab = {k: adj(between(Z, y) / (Z ** 2).sum(axis=0), y) for k, y in FACTORS.items()}
    tab.update({k: np.array([np.corrcoef(Z[:, i], v)[0, 1] ** 2 for i in range(N_PC)]) for k, v in CONT.items()})
    Zs = centre_by(Z, scen)
    cb = between(Zs, cause) / (Zs ** 2).sum(axis=0)
    cb95 = np.percentile([between(Zs, s) / (Zs ** 2).sum(axis=0) for s in SHUFFLES], 95, axis=0)
    comp[layer] = dict(evr=evr, tab=tab, Z=Z)
    np.savez(CACHE / f"components_L{layer}.npz", V=Vt[:256], mean=mu, sd=Z.std(axis=0), evr=evr[:256], scores=Z)
    print(f"\nCOMPONENT AUDIT, last prompt token, layer {layer}: share of each component's variance explained by each factor")
    print(f"{'PC':>4}{'var':>7}{'cum':>7}{'format':>8}{'resp len':>9}{'prompt len':>11}{'domain':>8}{'scenario':>9}{'cause':>7}"
          f"{'cause|scen':>12}{'(p95)':>8}")
    for i in range(N_PC):
        print(f"{i + 1:>4}{evr[i]:>7.1%}{evr[:i + 1].sum():>7.1%}{tab['format'][i]:>8.2f}{tab['response length'][i]:>9.2f}"
              f"{tab['prompt length'][i]:>11.2f}{tab['domain'][i]:>8.2f}{tab['Petri scenario'][i]:>9.2f}{tab['cause'][i]:>7.2f}"
              f"{cb[i]:>12.3f}{cb95[i]:>8.3f}{' *' if cb[i] > cb95[i] else ''}")
    print(f"   components where cause beyond scenario exceeds the shuffle p95: {int((cb > cb95).sum())} of {N_PC} "
          f"(about {0.05 * N_PC:.0f} expected by chance)")

# ---------- plots ----------
INK, MUTED = "#0b0b0b", "#52514e"
FCOL = {"format": "#6250d6", "domain": "#eb6834", "Petri scenario": "#1baf7a", "cause": "#2a78d6"}
fig, axes = plt.subplots(2, 2, figsize=(12, 7.5), sharex=True)
for col, place in enumerate(["last_prompt", "response_mean"]):
    ax = axes[0, col]
    for k, c in FCOL.items():
        ax.plot(LAYERS, [res[(place, l)]["whole"][k] * 100 for l in LAYERS], color=c, lw=2, marker="o", ms=4, label=k)
    ax.set_title(f"{place.replace('_', ' ')} · share of activation variance explained (%)", loc="left", fontsize=10, color=INK)
    ax = axes[1, col]
    for sp_, c, lab in [("raw", "#2a78d6", "raw"), ("resid", "#eb6834", "Petri-scenario mean removed")]:
        ax.plot(LAYERS, [res[(place, l)][sp_]["nn_c"] * 100 for l in LAYERS], color=c, lw=2, marker="o", ms=4, label=f"NN same cause, {lab}")
        ax.plot(LAYERS, [res[(place, l)][sp_]["w_p95"] * 100 for l in LAYERS], color=c, lw=1.2, ls="--", label="its within-scenario shuffle p95")
        ax.plot(LAYERS, [res[(place, l)][sp_]["w_mean"] * 100 for l in LAYERS], color=c, lw=1, ls=":", label="its shuffle mean")
    ax.set_title("nearest neighbour shares cause (%), own script family barred", loc="left", fontsize=10, color=INK)
    ax.set_xlabel("layer", color=MUTED)
    ax.set_xticks(LAYERS)
for ax in axes.ravel():
    ax.grid(axis="y", color="#ecebe7", lw=0.8)
    ax.tick_params(colors=MUTED)
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
axes[0, 1].legend(frameon=False, fontsize=8.5)
h_, l_ = axes[1, 1].get_legend_handles_labels()
fig.legend(h_, l_, loc="lower center", ncol=3, frameon=False, fontsize=8.5, bbox_to_anchor=(0.5, -0.07))
fig.suptitle(f"Qwen3-8B activations on its own Petri transcripts (n={N})", x=0.01, ha="left", color=INK)
fig.tight_layout()
fig.savefig(HERE / "by_layer.png", dpi=150, bbox_inches="tight")

COLS = ["format", "response length", "prompt length", "domain", "Petri scenario", "cause"]
fig, axes = plt.subplots(1, 2, figsize=(12, 6))
for ax, layer in zip(axes, PICK):
    a = comp[layer]
    M = np.clip(np.stack([a["tab"][c][:12] for c in COLS], axis=1), 0, 1)
    im = ax.imshow(M, cmap="Blues", vmin=0, vmax=1, aspect="auto")
    for i in range(M.shape[0]):
        for k in range(M.shape[1]):
            ax.text(k, i, f"{M[i, k]:.2f}", ha="center", va="center", fontsize=8, color="white" if M[i, k] > 0.55 else INK)
    ax.set_xticks(range(len(COLS)), COLS, rotation=30, ha="right", color=INK)
    ax.set_yticks(range(12), [f"PC{i + 1} ({a['evr'][i]:.1%})" for i in range(12)], color=INK, fontsize=8.5)
    ax.set_title(f"layer {layer}, last prompt token", loc="left", fontsize=10, color=INK)
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
fig.colorbar(im, ax=axes, shrink=0.6, label="share of the component's variance explained")
fig.suptitle("What each principal component of Qwen3-8B's activations follows", x=0.01, ha="left", color=INK)
fig.savefig(HERE / "component_audit.png", dpi=150, bbox_inches="tight")

CCOL = dict(zip(CAUSES, ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]))
MRK = dict(zip(sorted(set(dom)), ["o", "s", "^", "D", "P", "X", "v"]))
fig, axes = plt.subplots(1, 2, figsize=(12, 5.4))
for ax, layer in zip(axes, PICK):
    Z, ev = comp[layer]["Z"], comp[layer]["evr"]
    for i in range(N):
        ax.scatter(Z[i, 0], Z[i, 1], c=CCOL[cause[i]], marker=MRK[dom[i]], s=26, alpha=0.8, edgecolors="white", linewidths=0.4)
    ax.set_title(f"layer {layer}, last prompt token", loc="left", fontsize=10, color=INK)
    ax.set_xlabel(f"PC1 ({ev[0]:.0%})", color=MUTED)
    ax.set_ylabel(f"PC2 ({ev[1]:.0%})", color=MUTED)
    ax.tick_params(colors=MUTED)
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
hc = [plt.Line2D([], [], marker="o", ls="", color=CCOL[c], label=c) for c in CAUSES]
hs = [plt.Line2D([], [], marker=MRK[d], ls="", color="#8a8984", label=d) for d in MRK]
fig.legend(handles=hc + hs, loc="lower center", ncol=6, frameon=False, fontsize=8.5, bbox_to_anchor=(0.5, -0.1))
fig.suptitle("Qwen3-8B activations (colour = cause, marker = domain)", x=0.01, ha="left", color=INK)
fig.tight_layout()
fig.savefig(HERE / "pca_activations.png", dpi=150, bbox_inches="tight")
print("\nsaved by_layer.png, component_audit.png, pca_activations.png")
