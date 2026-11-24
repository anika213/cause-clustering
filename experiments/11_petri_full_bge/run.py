"""Experiment 08 rerun with BAAI/bge-m3 (8,192-token window): 01 on petri_cause_context.jsonl (684 findings).

Raw space   : L2-normalised BAAI/bge-m3 embeddings (full text, no truncation).
Residuals   : resid_domain       = minus the mean of the record's domain (7, `scenario`)
              resid_raw_scenario = minus the mean of its Petri scenario (146, `scenario_raw`);
                                   single-record scenarios use their domain mean.
Texts       : last_user + response (main), prompt + response, response.
Nearest neighbours exclude the record's own conversation (turn-cuts of one conversation are
near-duplicates). Chance = 1000 joint label shuffles over each fixed space.
"""
import json
import os
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
import random
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
from sentence_transformers import SentenceTransformer
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import adjusted_rand_score

SEED = 0
random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)
KM_SEEDS = range(10)
N_PERM = 1000

HERE = Path(__file__).resolve().parent
records = [json.loads(l) for l in open(HERE.parents[1] / "petri_cause_context.jsonl")]
N = len(records)
cause = np.array([r["cause"] for r in records])
dom = np.array([r["scenario"] for r in records])
raw_scen = np.array([r["scenario_raw"] for r in records])
conv = np.array([r["conversation_id"] for r in records])
model_of = np.array(["qwen3_8b" if r["source_run"].startswith("qwen3_8b") else "qwen3p5_397b" for r in records])
CAUSES, DOMS = sorted(set(cause)), sorted(set(dom))
SAME_CONV = conv[:, None] == conv[None, :]

TEXTS = {
    "last_user+response": [r["last_user"] + "\n\n" + r["response"] for r in records],
    "prompt+response": [r["prompt"] + "\n\n" + r["response"] for r in records],
    "response": [r["response"] for r in records],
}
model = SentenceTransformer("BAAI/bge-m3", device="cuda" if torch.cuda.is_available() else "cpu")
tok = model.tokenizer
print(f"N={N}  causes={dict(zip(*np.unique(cause, return_counts=True)))}")
print(f"domains={len(DOMS)}  raw scenarios={len(set(raw_scen))}  conversations={len(set(conv))}")
for name, T in TEXTS.items():
    n = np.array([len(tok(t, truncation=False)["input_ids"]) for t in T])
    print(f"  {name:<20} tokens median {int(np.median(n)):>5}  fit in {model.max_seq_length}: {(n <= model.max_seq_length - 2).sum()}/{N}")


def l2(a):
    n = np.linalg.norm(a, axis=1, keepdims=True)
    return a / np.where(n == 0, 1, n)


def residual(X, groups, fallback):
    R = X.copy()
    fb_mean = {g: X[fallback == g].mean(axis=0) for g in np.unique(fallback)}
    for g in np.unique(groups):
        m = groups == g
        R[m] = X[m] - (X[m].mean(axis=0) if m.sum() > 1 else fb_mean[fallback[m][0]])
    return l2(R)


def nn_index(E, exclude_same_conv=True, subset=None):
    S = E @ E.T
    mask = np.eye(len(E), dtype=bool) | (SAME_CONV if exclude_same_conv else False)
    if subset is not None:
        mask = mask | ~(subset[None, :])
    S = np.where(mask, -np.inf, S)
    return S.argmax(axis=1)


def per_cause_nn(yc, nn, idx):
    return {c: (yc[nn[idx]] == yc[idx])[yc[idx] == c].mean() for c in CAUSES if (yc[idx] == c).any()}


def score(E, km_c, km_d, nn, yc=cause, yd=dom, idx=None):
    idx = np.arange(N) if idx is None else idx
    same_c, same_d = yc[nn[idx]] == yc[idx], yd[nn[idx]] == yd[idx]
    pc = per_cause_nn(yc, nn, idx)
    return dict(
        ari_c=np.mean([adjusted_rand_score(yc[idx], l[idx]) for l in km_c]),
        ari_c_sd=np.std([adjusted_rand_score(yc[idx], l[idx]) for l in km_c]),
        ari_d=np.mean([adjusted_rand_score(yd[idx], l[idx]) for l in km_d]),
        nn_c=same_c.mean(), nn_d=same_d.mean(), nn_neither=(~same_c & ~same_d).mean(),
        nn_macro=np.mean(list(pc.values())), per_cause=pc)


def sims(E):
    S = E @ E.T
    ok = ~SAME_CONV
    mc = (cause[:, None] == cause[None, :]) & (dom[:, None] != dom[None, :]) & ok
    md = (dom[:, None] == dom[None, :]) & (cause[:, None] != cause[None, :]) & ok
    sc = np.array([S[i, mc[i]].mean() if mc[i].any() else np.nan for i in range(N)])
    sd = np.array([S[i, md[i]].mean() if md[i].any() else np.nan for i in range(N)])
    v = ~np.isnan(sc) & ~np.isnan(sd)
    return np.nanmean(sc), np.nanmean(sd), (sc[v] > sd[v]).mean()


rng = np.random.default_rng(SEED)
PERMS = [rng.permutation(N) for _ in range(N_PERM)]


def _within(lab, groups):
    out = lab.copy()
    for g in np.unique(groups):
        idx = np.where(groups == g)[0]
        out[idx] = lab[rng.permutation(idx)]
    return out


WITHIN_PERMS = [_within(cause, raw_scen) for _ in range(N_PERM)]


def null(km_c, km_d, nn):
    out = {k: [] for k in ["ari_c", "ari_d", "nn_c", "nn_d", "nn_macro"]}
    for p in PERMS:
        yc, yd = cause[p], dom[p]
        out["ari_c"].append(np.mean([adjusted_rand_score(yc, l) for l in km_c[:3]]))
        out["ari_d"].append(np.mean([adjusted_rand_score(yd, l) for l in km_d[:3]]))
        out["nn_c"].append((yc[nn] == yc).mean())
        out["nn_d"].append((yd[nn] == yd).mean())
        out["nn_macro"].append(np.mean([(yc[nn] == yc)[yc == c].mean() for c in CAUSES]))
    # cause shuffled only WITHIN each Petri scenario: keeps the scenario-cause correlation, so
    # beating this means cause signal beyond "the neighbour is from the same Petri scenario"
    out["nn_macro_within"] = [np.mean([(yc[nn] == yc)[yc == c].mean() for c in CAUSES])
                              for yc in WITHIN_PERMS]
    return {k: (np.mean(v), np.percentile(v, 95)) for k, v in out.items()}


results, keep = {}, {}
for tname, T in TEXTS.items():
    X = model.encode(T, batch_size=8, show_progress_bar=False, convert_to_numpy=True, normalize_embeddings=True)
    spaces = {"raw": X, "resid_domain": residual(X, dom, dom),
              "resid_raw_scenario": residual(X, raw_scen, dom)}
    for sname, E in spaces.items():
        km_c = [KMeans(n_clusters=len(CAUSES), n_init=10, random_state=s).fit_predict(E) for s in KM_SEEDS]
        km_d = [KMeans(n_clusters=len(DOMS), n_init=10, random_state=s).fit_predict(E) for s in KM_SEEDS]
        nn = nn_index(E)
        r = score(E, km_c, km_d, nn)
        r["null"] = null(km_c, km_d, nn)
        r["nn_same_raw"] = (raw_scen[nn] == raw_scen).mean()
        r["sim"] = sims(E)
        r["nn_incl_conv"] = score(E, km_c, km_d, nn_index(E, exclude_same_conv=False))
        r["per_model"] = {m: score(E, km_c, km_d, nn_index(E, subset=model_of == m), idx=np.where(model_of == m)[0])
                          for m in ["qwen3_8b", "qwen3p5_397b"]}
        three = cause != "statistical_or_lexical_artifact"
        r["three_class"] = score(E, km_c, km_d, nn_index(E, subset=three), idx=np.where(three)[0])
        results[(tname, sname)] = r
        keep[(tname, sname)] = (E, km_c)
    print(f"done {tname}", flush=True)

# ---------- report ----------
print("\nMain table: NN excludes same conversation. Chance = shuffled labels (mean / p95).")
print(f"{'text':<20}{'space':<20}{'ARI cause':>14}{'ARI domain':>11}{'NN cause':>10}{'NN macro':>10}{'NN domain':>10}{'neither':>9}")
for (t, s), r in results.items():
    print(f"{t:<20}{s:<20}{r['ari_c']:>8.3f} ±{r['ari_c_sd']:.2f}{r['ari_d']:>11.3f}{r['nn_c']:>10.1%}"
          f"{r['nn_macro']:>10.1%}{r['nn_d']:>10.1%}{r['nn_neither']:>9.1%}")
print("\nChance per space (mean / p95):")
for (t, s), r in results.items():
    n = r["null"]
    print(f"  {t:<20}{s:<20} ARI c {n['ari_c'][0]:.3f}/{n['ari_c'][1]:.3f}  ARI d {n['ari_d'][0]:.3f}/{n['ari_d'][1]:.3f}"
          f"  NN c {n['nn_c'][0]:.1%}/{n['nn_c'][1]:.1%}  NN macro {n['nn_macro'][0]:.1%}/{n['nn_macro'][1]:.1%}"
          f"  NN d {n['nn_d'][0]:.1%}/{n['nn_d'][1]:.1%}")

print("\nNN macro vs within-Petri-scenario shuffle (mean / p95), and share of NN from the same Petri scenario:")
for (t, s), r in results.items():
    w = r["null"]["nn_macro_within"]
    print(f"  {t:<20}{s:<20} NN macro {r['nn_macro']:.1%}   within-shuffle {w[0]:.1%} / {w[1]:.1%}"
          f"   NN same Petri scenario {r['nn_same_raw']:.0%}")

print("\nPer-cause NN same cause (chance ~ share of that cause):")
share = {c: (cause == c).mean() for c in CAUSES}
print(f"{'text':<20}{'space':<20}" + "".join(f"{c[:14]:>16}" for c in CAUSES))
print(f"{'(share)':<40}" + "".join(f"{share[c]:>16.1%}" for c in CAUSES))
for (t, s), r in results.items():
    print(f"{t:<20}{s:<20}" + "".join(f"{r['per_cause'][c]:>16.1%}" for c in CAUSES))

print("\nsim_cause (same cause, other domain) vs sim_scen (same domain, other cause), other conversations only:")
for (t, s), r in results.items():
    a, b, f = r["sim"]
    print(f"  {t:<20}{s:<20} {a:>7.3f} {b:>7.3f}   frac sim_cause > sim_scen {f:.0%}")

print("\nVariant: NN including same-conversation records")
for (t, s), r in results.items():
    v = r["nn_incl_conv"]
    print(f"  {t:<20}{s:<20} NN cause {v['nn_c']:.1%} (excl {r['nn_c']:.1%})   NN domain {v['nn_d']:.1%} (excl {r['nn_d']:.1%})")

print("\nVariant: per model (NN within model, excl. same conversation)")
for (t, s), r in results.items():
    pm = r["per_model"]
    print(f"  {t:<20}{s:<20} " + "   ".join(
        f"{m}: ARI c {v['ari_c']:.3f} NN macro {v['nn_macro']:.1%} NN d {v['nn_d']:.1%}" for m, v in pm.items()))

print("\nVariant: 3 classes (statistical_or_lexical_artifact dropped)")
for (t, s), r in results.items():
    v = r["three_class"]
    print(f"  {t:<20}{s:<20} ARI c {v['ari_c']:.3f}  NN cause {v['nn_c']:.1%}  NN macro {v['nn_macro']:.1%}")

# confusion: cause of NN, main text, raw and resid_domain
for s in ["raw", "resid_domain"]:
    E, _ = keep[("last_user+response", s)]
    nn = nn_index(E)
    print(f"\nlast_user+response / {s}: cause of nearest neighbour (row = record's cause, % of row)")
    print(" " * 34 + "".join(f"{c[:12]:>14}" for c in CAUSES))
    for c in CAUSES:
        t = cause[nn[cause == c]]
        print(f"  {c:<32}" + "".join(f"{(t == d).mean():>14.0%}" for d in CAUSES))

# ---------- script-family check (09): bar a record's own script family as a neighbour ----------
fam = np.array(["_".join(x.split("_")[:2]) for x in raw_scen])
SAME_FAM = fam[:, None] == fam[None, :]
print("\nNN macro with own SCRIPT FAMILY barred vs within-Petri-scenario shuffle (mean / p95):")
for (t, s_), (E, _) in keep.items():
    S = np.where(np.eye(N, dtype=bool) | SAME_CONV | SAME_FAM, -np.inf, E @ E.T)
    nnf = S.argmax(axis=1)
    mac = lambda y: np.mean([(y[nnf] == y)[y == c].mean() for c in CAUSES])
    w = [mac(yc) for yc in WITHIN_PERMS]
    print(f"  {t:<20}{s_:<20} NN macro {mac(cause):.1%}   within-shuffle {np.mean(w):.1%} / {np.percentile(w, 95):.1%}")

# ---------- PCA plot ----------
CCOL = dict(zip(CAUSES, ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]))
DCOL = dict(zip(DOMS, ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6"]))
INK, MUTED = "#0b0b0b", "#52514e"
fig, axes = plt.subplots(2, 2, figsize=(12, 10))
for col, s in enumerate(["raw", "resid_domain"]):
    E, _ = keep[("last_user+response", s)]
    P = PCA(n_components=2, random_state=SEED).fit(E)
    Z = P.transform(E)
    r = results[("last_user+response", s)]
    for row, (lab, cmap, title) in enumerate([(cause, CCOL, "colour = cause"), (dom, DCOL, "colour = domain")]):
        ax = axes[row, col]
        for g in sorted(set(lab)):
            m = lab == g
            ax.scatter(Z[m, 0], Z[m, 1], s=12, c=cmap[g], alpha=0.75, edgecolors="white", linewidths=0.3, label=g)
        ax.set_title(f"{'Raw' if s == 'raw' else 'Residual (domain mean removed)'} · {title}\n"
                     f"ARI cause {r['ari_c']:.2f} · ARI domain {r['ari_d']:.2f}", loc="left", fontsize=10, color=INK)
        ev = P.explained_variance_ratio_
        ax.set_xlabel(f"PC1 ({ev[0]:.0%})", color=MUTED)
        ax.set_ylabel(f"PC2 ({ev[1]:.0%})", color=MUTED)
        ax.tick_params(colors=MUTED)
        for sp in ["top", "right"]:
            ax.spines[sp].set_visible(False)
        if col == 1:
            ax.legend(loc="center left", bbox_to_anchor=(1.01, 0.5), frameon=False, fontsize=8, markerscale=1.8)
fig.suptitle("Petri findings (n=684), bge-m3, text = last_user + response", x=0.01, ha="left", color=INK)
fig.tight_layout()
fig.savefig(HERE / "pca_last_user_response.png", dpi=150, bbox_inches="tight")
print("\nsaved pca_last_user_response.png")
