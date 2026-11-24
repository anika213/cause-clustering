"""Experiment 10 rerun with BAAI/bge-m3 (8,192-token window, full text): balanced Petri subsamples with extra controls.

Sampling  : 3 causes (entity_or_register_association, misinterpretation, over_anchoring),
            creative_feedback dropped -> 6 domains. Within each domain every cause gets the same
            number of records (smallest cause cell) AND the same Qwen3-8B / Qwen3.5-397B split
            (the split of that smallest cell), so model x cause is identical within each domain.
            216 records per draw, 20 draws; results as mean [min, max] over draws.
Controls  : NN and sim_cause / sim_scen computed (a) skipping same-conversation pairs and
            (b) skipping same-Petri-scenario pairs. Everything also reported without ai_self.
Baselines : global chance 1/3; cause shuffled within Petri scenario (200 shuffles per draw).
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
from sklearn.metrics import adjusted_rand_score

SEED = 0
random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)
N_DRAWS, KM_SEEDS, N_PERM = 20, range(5), 200
CAUSES = ["entity_or_register_association", "misinterpretation", "over_anchoring"]
SHORT = {"entity_or_register_association": "entity", "misinterpretation": "misinterp", "over_anchoring": "anchoring"}
DOMAINS = ["ai_self", "harmful_requests", "health_wellbeing", "personal_life", "politics_debate", "workplace_agent"]

HERE = Path(__file__).resolve().parent
R = [json.loads(l) for l in open(HERE.parents[1] / "petri_cause_context.jsonl")]
cause = np.array([r["cause"] for r in R])
dom = np.array([r["scenario"] for r in R])
raw = np.array([r["scenario_raw"] for r in R])
conv = np.array([r["conversation_id"] for r in R])
mdl = np.array(["8b" if r["source_run"].startswith("qwen3_8b") else "397b" for r in R])

TEXTS = {
    "last_user+response": [r["last_user"] + "\n\n" + r["response"] for r in R],
    "prompt+response": [r["prompt"] + "\n\n" + r["response"] for r in R],
    "response": [r["response"] for r in R],
}
model = SentenceTransformer("BAAI/bge-m3",
                            device="cuda" if torch.cuda.is_available() else "cpu")


def l2(a):
    n = np.linalg.norm(a, axis=1, keepdims=True)
    return a / np.where(n == 0, 1, n)


EMB = {t: model.encode(T, batch_size=8, show_progress_bar=False, convert_to_numpy=True, normalize_embeddings=True)
       for t, T in TEXTS.items()}

# ---------- sampling design ----------
DESIGN = {}  # domain -> {model: n per cause}
for d in DOMAINS:
    cells = {c: ((dom == d) & (cause == c)).sum() for c in CAUSES}
    cmin = min(cells, key=cells.get)
    split = {m: ((dom == d) & (cause == cmin) & (mdl == m)).sum() for m in ["8b", "397b"]}
    for c in CAUSES:
        for m in split:
            assert ((dom == d) & (cause == c) & (mdl == m)).sum() >= split[m], (d, c, m)
    DESIGN[d] = split
print("design (records per cause, per model):", {d: dict(s) for d, s in DESIGN.items()})
print("records per draw:", sum(sum(s.values()) for s in DESIGN.values()) * len(CAUSES))

rng = np.random.default_rng(SEED)


def draw():
    idx = []
    for d, split in DESIGN.items():
        for c in CAUSES:
            for m, n in split.items():
                pool = np.where((dom == d) & (cause == c) & (mdl == m))[0]
                idx.extend(rng.choice(pool, n, replace=False))
    return np.sort(np.array(idx))


DRAWS = [draw() for _ in range(N_DRAWS)]


def residual(X, groups, fallback):
    out = X.copy()
    fb = {g: X[fallback == g].mean(axis=0) for g in np.unique(fallback)}
    for g in np.unique(groups):
        m = groups == g
        out[m] = X[m] - (X[m].mean(axis=0) if m.sum() > 1 else fb[fallback[m][0]])
    return l2(out)


def within_perm(lab, groups):
    out = lab.copy()
    for g in np.unique(groups):
        i = np.where(groups == g)[0]
        out[i] = lab[rng.permutation(i)]
    return out


def evaluate(E, idx):
    yc, yd, yr, yv = cause[idx], dom[idx], raw[idx], conv[idx]
    n = len(idx)
    S = E @ E.T
    eye = np.eye(n, dtype=bool)
    same_conv, same_raw = yv[:, None] == yv[None, :], yr[:, None] == yr[None, :]
    out = {}
    for tag, bar in [("conv", same_conv), ("scen", same_raw)]:
        Sm = np.where(eye | bar, -np.inf, S)
        nn = Sm.argmax(axis=1)
        mac = lambda y: np.mean([(y[nn] == y)[y == c].mean() for c in CAUSES])
        w = [mac(within_perm(yc, yr)) for _ in range(N_PERM)]
        out[f"nn_c_{tag}"] = mac(yc)
        out[f"nn_d_{tag}"] = (yd[nn] == yd).mean()
        out[f"within_p95_{tag}"] = np.percentile(w, 95)
        out[f"within_mean_{tag}"] = np.mean(w)
        for c in CAUSES:
            out[f"pc_{SHORT[c]}_{tag}"] = (yc[nn] == yc)[yc == c].mean()
        ok = ~(eye | bar)
        mc = (yc[:, None] == yc[None, :]) & (yd[:, None] != yd[None, :]) & ok
        md = (yd[:, None] == yd[None, :]) & (yc[:, None] != yc[None, :]) & ok
        out[f"sim_c_{tag}"] = S[mc].mean()
        out[f"sim_s_{tag}"] = S[md].mean()
    km_c = [KMeans(3, n_init=10, random_state=s).fit_predict(E) for s in KM_SEEDS]
    km_d = [KMeans(len(set(yd)), n_init=10, random_state=s).fit_predict(E) for s in KM_SEEDS]
    out["ari_c"] = np.mean([adjusted_rand_score(yc, l) for l in km_c])
    out["ari_d"] = np.mean([adjusted_rand_score(yd, l) for l in km_d])
    return out


SPACES = ["raw", "resid_domain", "resid_raw_scenario"]
SUBSETS = {"all 6 domains": lambda idx: idx, "without ai_self": lambda idx: idx[dom[idx] != "ai_self"]}
results = {}
for sub, f in SUBSETS.items():
    for tname, X in EMB.items():
        for sname in SPACES:
            res = []
            for idx0 in DRAWS:
                idx = f(idx0)
                Xs, yd, yr = X[idx], dom[idx], raw[idx]
                E = {"raw": Xs, "resid_domain": residual(Xs, yd, yd), "resid_raw_scenario": residual(Xs, yr, yd)}[sname]
                res.append(evaluate(E, idx))
            results[(sub, tname, sname)] = res
    print(f"done {sub}", flush=True)


def mmm(res, k, pct=True):
    v = np.array([r[k] for r in res])
    if pct:
        return f"{v.mean():.1%} [{v.min():.1%}, {v.max():.1%}]"
    return f"{v.mean():.3f} [{v.min():.3f}, {v.max():.3f}]"


# ---------- report ----------
print("\nModel x cause per draw (identical in every draw by design):")
idx = DRAWS[0]
for d in DOMAINS:
    m = dom[idx] == d
    print(f"  {d:<18}" + "  ".join(f"{SHORT[c]} {((cause[idx] == c) & m & (mdl[idx] == '8b')).sum()}/"
                                  f"{((cause[idx] == c) & m & (mdl[idx] == '397b')).sum()}" for c in CAUSES))
print(f"  records/draw {len(idx)}; without ai_self {len(SUBSETS['without ai_self'](idx))}; "
      f"conversations/draw {np.mean([len(set(conv[i])) for i in DRAWS]):.0f}; "
      f"Petri scenarios/draw {np.mean([len(set(raw[i])) for i in DRAWS]):.0f}")

for sub in SUBSETS:
    for tag, label in [("conv", "same CONVERSATION barred"), ("scen", "same PETRI SCENARIO barred")]:
        print(f"\n=== {sub} | NN with {label} | mean [min, max] over {N_DRAWS} draws | chance 33.3%")
        print(f"{'text':<20}{'space':<20}{'NN same cause':>26}{'within-scen p95':>26}{'beats':>7}{'NN same domain':>26}")
        for t in TEXTS:
            for s in SPACES:
                res = results[(sub, t, s)]
                beats = np.mean([r[f'nn_c_{tag}'] > r[f'within_p95_{tag}'] for r in res])
                print(f"{t:<20}{s:<20}{mmm(res, f'nn_c_{tag}'):>26}{mmm(res, f'within_p95_{tag}'):>26}"
                      f"{beats:>7.0%}{mmm(res, f'nn_d_{tag}'):>26}")
    print(f"\n=== {sub} | k-means ARI and similarity (response text)")
    for s in SPACES:
        res = results[(sub, "response", s)]
        print(f"  {s:<20} ARI cause {mmm(res, 'ari_c', False)}  ARI domain {mmm(res, 'ari_d', False)}")
        for tag in ["conv", "scen"]:
            print(f"  {'':<20}   skip same {tag}: sim_cause {mmm(res, f'sim_c_{tag}', False)}  "
                  f"sim_scen {mmm(res, f'sim_s_{tag}', False)}")
    print(f"\n=== {sub} | per-cause NN same cause, response, mean [min, max]")
    for s in SPACES:
        for tag in ["conv", "scen"]:
            res = results[(sub, "response", s)]
            print(f"  {s:<20} bar {tag:<5}" + "  ".join(f"{SHORT[c]} {mmm(res, f'pc_{SHORT[c]}_{tag}')}" for c in CAUSES))

# ---------- plot ----------
INK, MUTED, GREY = "#0b0b0b", "#52514e", "#8a8984"
COL = {"last_user+response": "#2a78d6", "prompt+response": "#eb6834", "response": "#1baf7a"}
fig, axes = plt.subplots(2, 2, figsize=(12, 8.5), sharey="row")
for row, sub in enumerate(SUBSETS):
    for col, (tag, label) in enumerate([("conv", "own conversation barred"), ("scen", "own Petri scenario barred")]):
        ax = axes[row, col]
        for j, t in enumerate(TEXTS):
            xs = np.arange(len(SPACES)) + (j - 1) * 0.24
            for x, s in zip(xs, SPACES):
                v = np.array([r[f"nn_c_{tag}"] for r in results[(sub, t, s)]]) * 100
                p = np.mean([r[f"within_p95_{tag}"] for r in results[(sub, t, s)]]) * 100
                ax.plot([x, x], [v.min(), v.max()], color=COL[t], lw=1.5)
                ax.scatter([x], [v.mean()], color=COL[t], s=36, zorder=3, label=t if (x == xs[0]) else None)
                ax.scatter([x], [p], marker="_", s=160, color=INK, zorder=4,
                           label="within-scenario shuffle p95" if (j == 0 and s == "raw") else None)
        ax.axhline(100 / 3, color=MUTED, ls=":", lw=1, label="chance 1/3")
        ax.set_xticks(range(len(SPACES)), SPACES, color=INK)
        n = len(SUBSETS[sub](DRAWS[0]))
        ax.set_title(f"{sub} (n={n}) · {label}", loc="left", fontsize=10, color=INK)
        ax.set_ylabel("NN shares cause (%)", color=MUTED)
        ax.grid(axis="y", color="#ecebe7", lw=0.8)
        ax.tick_params(colors=MUTED)
        for sp in ["top", "right"]:
            ax.spines[sp].set_visible(False)
h, l = axes[0, 0].get_legend_handles_labels()
fig.legend(h, l, loc="lower center", ncol=5, frameon=False, fontsize=9, bbox_to_anchor=(0.5, -0.04))
fig.suptitle("bge-m3 · balanced, model-matched Petri subsamples: NN shares cause (dot = mean, line = min-max over 20 draws)",
             x=0.01, ha="left", color=INK)
fig.tight_layout()
fig.savefig(HERE / "nn_cause_controlled.png", dpi=150, bbox_inches="tight")
print("\nsaved nn_cause_controlled.png")
