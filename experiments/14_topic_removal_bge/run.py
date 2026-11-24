"""Experiment 13 with BAAI/bge-m3 instead of mpnet: remove topic BEFORE evaluation
(after Zhang, Spirling & Danescu-Niculescu-Mizil, "Asking too much?").

Same 20 balanced draws as experiments 10/12/13, same metrics and controls. bge-m3 reads 8,192
tokens, so every context and response is embedded whole (no end-of-context truncation, no shared
window). Representations:
  R0  raw response (recomputed with bge-m3; draws verified against exp 12)
  R1  topic-masked text (spaCy: entities -> [TYPE], other nouns / proper nouns -> [NOUN])
        R1a masked response
        R1b masked context + masked response (both in full)
  R2  prompt-residualized response: ridge P -> R, cross-fitted over the full eligible pool with
      5 folds grouped by conversation; alpha chosen by inner grouped CV; residual R - R_hat, re-normalised
        + secondary rows: R2 then subtract domain / Petri-scenario means within each draw
  R3  R2 run on masked context and masked response
"Context" = the conversation before the response (`prompt` field), embedded in full.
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
import spacy
import torch
from sentence_transformers import SentenceTransformer
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, r2_score
from sklearn.model_selection import GroupKFold

SEED = 0
random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)
N_DRAWS, KM_SEEDS, N_PERM = 20, range(5), 200
CAUSES = ["entity_or_register_association", "misinterpretation", "over_anchoring"]
SHORT = {"entity_or_register_association": "entity", "misinterpretation": "misinterp", "over_anchoring": "anchoring"}
DOMAINS = ["ai_self", "harmful_requests", "health_wellbeing", "personal_life", "politics_debate", "workplace_agent"]
ALPHAS = np.logspace(-2, 4, 13)

HERE = Path(__file__).resolve().parent
R = [json.loads(l) for l in open(HERE.parents[1] / "petri_cause_context.jsonl")]
cause = np.array([r["cause"] for r in R])
dom = np.array([r["scenario"] for r in R])
raw = np.array([r["scenario_raw"] for r in R])
conv = np.array([r["conversation_id"] for r in R])
mdl = np.array(["8b" if r["source_run"].startswith("qwen3_8b") else "397b" for r in R])
POOL = np.where(np.isin(cause, CAUSES) & np.isin(dom, DOMAINS))[0]
print(f"eligible pool: {len(POOL)} records, {len(set(conv[POOL]))} conversations")

# ---------- draws: exactly experiment 10's sampling code and RNG stream ----------
DESIGN = {}
for d in DOMAINS:
    cells = {c: ((dom == d) & (cause == c)).sum() for c in CAUSES}
    cmin = min(cells, key=cells.get)
    DESIGN[d] = {m: ((dom == d) & (cause == cmin) & (mdl == m)).sum() for m in ["8b", "397b"]}
draw_rng = np.random.default_rng(SEED)


def draw():
    idx = []
    for d, split in DESIGN.items():
        for c in CAUSES:
            for m, n in split.items():
                pool = np.where((dom == d) & (cause == c) & (mdl == m))[0]
                idx.extend(draw_rng.choice(pool, n, replace=False))
    return np.sort(np.array(idx))


DRAWS = [draw() for _ in range(N_DRAWS)]
json.dump([d.tolist() for d in DRAWS], open(HERE / "draws.json", "w"))
assert all(np.isin(d, POOL).all() for d in DRAWS)
rng = np.random.default_rng(SEED + 1)   # separate stream for nulls, so draws stay identical to exp 10

# ---------- embedder ----------
model = SentenceTransformer("BAAI/bge-m3", device="cuda" if torch.cuda.is_available() else "cpu")
tok = model.tokenizer


def l2(a):
    n = np.linalg.norm(a, axis=1, keepdims=True)
    return a / np.where(n == 0, 1, n)


def embed(texts):
    return model.encode(texts, batch_size=8, show_progress_bar=False, convert_to_numpy=True,
                        normalize_embeddings=True)

# ---------- R0 embeddings (for the draw check and as R in R2) ----------
resp = [r["response"] for r in R]
ctx = [r["prompt"] for r in R]
E_R = embed(resp)


def nn_macro_conv(E, idx):
    yc, yv = cause[idx], conv[idx]
    S = E[idx] @ E[idx].T
    S[np.eye(len(idx), dtype=bool) | (yv[:, None] == yv[None, :])] = -np.inf
    nn = S.argmax(axis=1)
    return np.mean([(yc[nn] == yc)[yc == c].mean() for c in CAUSES])


_chk = np.mean([nn_macro_conv(E_R, d) for d in DRAWS])
print(f"draw check: R0 NN same cause (conv barred) = {_chk:.1%}  (exp 12, bge-m3, reported 36.8%)")
assert abs(_chk - 0.368) < 0.0006, "draws do not reproduce experiment 12"

# ---------- R1: masking ----------
nlp = spacy.load("en_core_web_sm", disable=["lemmatizer"])
print(f"spaCy model: en_core_web_sm {nlp.meta['version']} (en_core_web_trf not installed)")


def mask_doc(doc):
    ents = {e.start: e for e in doc.ents}
    out, i = [], 0
    while i < len(doc):
        if i in ents:
            e = ents[i]
            out.append(f"[{e.label_}]" + doc[e.end - 1].whitespace_)
            i = e.end
        else:
            t = doc[i]
            out.append(("[NOUN]" if t.pos_ in ("NOUN", "PROPN") else t.text) + t.whitespace_)
            i += 1
    return "".join(out)


def mask_all(texts):
    return [mask_doc(d) for d in nlp.pipe(texts, batch_size=32)]


# only the pool is needed; contexts are masked in full
m_resp, m_ctx = list(resp), list(ctx)
for i, mr, mc in zip(POOL, mask_all([resp[i] for i in POOL]), mask_all([ctx[i] for i in POOL])):
    m_resp[i], m_ctx[i] = mr, mc


def ctx_plus_resp(c, r):
    """Full masked context, then full masked response (bge-m3 reads it all)."""
    return c + "\n\n" + r


E_R1a = embed(m_resp)
E_R1b = embed([ctx_plus_resp(m_ctx[i], m_resp[i]) if i in set(POOL) else "" for i in range(len(R))])

# ---------- R2 / R3: cross-fitted ridge P -> R ----------


def ridge_fit_predict(Xtr, Ytr, Xte, alpha):
    mx, my = Xtr.mean(0), Ytr.mean(0)
    U, s, Vt = np.linalg.svd(Xtr - mx, full_matrices=False)
    W = Vt.T @ np.diag(s / (s ** 2 + alpha)) @ U.T @ (Ytr - my)
    return (Xte - mx) @ W + my


def crossfit(P, Y, groups, n_outer=5, n_inner=5):
    pred = np.zeros_like(Y)
    chosen = []
    for tr, te in GroupKFold(n_outer).split(P, Y, groups):
        scores = []
        for a in ALPHAS:
            inner = []
            for itr, iva in GroupKFold(n_inner).split(P[tr], Y[tr], groups[tr]):
                yh = ridge_fit_predict(P[tr][itr], Y[tr][itr], P[tr][iva], a)
                inner.append(r2_score(Y[tr][iva], yh, multioutput="variance_weighted"))
            scores.append(np.mean(inner))
        a_best = ALPHAS[int(np.argmax(scores))]
        chosen.append(a_best)
        pred[te] = ridge_fit_predict(P[tr], Y[tr], P[te], a_best)
    r2 = r2_score(Y, pred, multioutput="variance_weighted")
    return pred, r2, chosen


def residualize(P_all, Y_all, label):
    P, Y, g = P_all[POOL], Y_all[POOL], conv[POOL]
    pred, r2, chosen = crossfit(P, Y, g)
    res = np.zeros_like(Y_all)
    res[POOL] = l2(Y - pred)
    print(f"{label}: cross-validated R^2 (variance-weighted) = {r2:.3f}; alpha per outer fold = {chosen}")
    return res, r2, chosen


E_P = embed(ctx)
E_R2, R2_r2, R2_alpha = residualize(E_P, E_R, "R2 prompt -> response")
E_Pm = embed(m_ctx)
E_R3, R3_r2, R3_alpha = residualize(E_Pm, E_R1a, "R3 masked prompt -> masked response")

# ---------- evaluation (as in experiment 10) ----------


def residual(X, groups):
    out = X.copy()
    for g in np.unique(groups):
        m = groups == g
        if m.sum() > 1:
            out[m] = X[m] - X[m].mean(axis=0)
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
    out = {}
    for tag, bar in [("conv", yv[:, None] == yv[None, :]), ("scen", yr[:, None] == yr[None, :])]:
        Sm = np.where(eye | bar, -np.inf, S)
        nn = Sm.argmax(axis=1)
        mac = lambda y: np.mean([(y[nn] == y)[y == c].mean() for c in CAUSES])
        w = [mac(within_perm(yc, yr)) for _ in range(N_PERM)]
        out[f"nn_c_{tag}"] = mac(yc)
        out[f"beats_{tag}"] = float(mac(yc) > np.percentile(w, 95))
        out[f"nn_d_{tag}"] = (yd[nn] == yd).mean()
        for c in CAUSES:
            out[f"pc_{SHORT[c]}_{tag}"] = (yc[nn] == yc)[yc == c].mean()
        ok = ~(eye | bar)
        out[f"sim_c_{tag}"] = S[(yc[:, None] == yc[None, :]) & (yd[:, None] != yd[None, :]) & ok].mean()
        out[f"sim_s_{tag}"] = S[(yd[:, None] == yd[None, :]) & (yc[:, None] != yc[None, :]) & ok].mean()
    km = [KMeans(3, n_init=10, random_state=s).fit_predict(E) for s in KM_SEEDS]
    out["ari_c"] = np.mean([adjusted_rand_score(yc, l) for l in km])
    return out


REPS = {
    "R0 raw response": lambda idx: E_R[idx],
    "R1a masked response": lambda idx: E_R1a[idx],
    "R1b masked context + response": lambda idx: E_R1b[idx],
    "R2 prompt-residualized": lambda idx: E_R2[idx],
    "R2 + domain-mean (secondary)": lambda idx: residual(E_R2[idx], dom[idx]),
    "R2 + Petri-scenario-mean (secondary)": lambda idx: residual(E_R2[idx], raw[idx]),
    "R3 masked + residualized": lambda idx: E_R3[idx],
}
SUBSETS = {"all 6 domains": lambda idx: idx, "without ai_self": lambda idx: idx[dom[idx] != "ai_self"]}

results = {}
for sub, f in SUBSETS.items():
    for rname, getE in REPS.items():
        results[(sub, rname)] = [evaluate(getE(f(i0)), f(i0)) for i0 in DRAWS]
    print(f"done {sub}", flush=True)


def mmm(res, k, pct=True):
    v = np.array([r[k] for r in res])
    f = (lambda x: f"{x:.1%}") if pct else (lambda x: f"{x:.3f}")
    return f"{f(v.mean())} [{f(v.min())}, {f(v.max())}]"


def r0fmt(t, pct=True):
    f = (lambda x: f"{x:.1%}") if pct else (lambda x: f"{x:.3f}")
    return f"{f(t[0])} [{f(t[1])}, {f(t[2])}]"


print(f"\nRegression R^2 (cross-validated, variance-weighted over embedding dims): "
      f"R2 prompt->response {R2_r2:.3f} | R3 masked {R3_r2:.3f}")

for sub in SUBSETS:
    n = len(SUBSETS[sub](DRAWS[0]))
    print(f"\n=== {sub} (n={n}); mean [min, max] over {N_DRAWS} draws; chance 33.3%")
    print("| rep | NN same cause (conv barred) | beats | NN same cause (scen barred) | beats | NN same domain (conv / scen barred) "
          "| sim_cause | sim_scen skip conv | sim_scen skip scen | cause ARI |")
    for rname in REPS:
        res = results[(sub, rname)]
        print(f"| {rname} | {mmm(res, 'nn_c_conv')} | {np.mean([r['beats_conv'] for r in res]):.0%} | "
              f"{mmm(res, 'nn_c_scen')} | {np.mean([r['beats_scen'] for r in res]):.0%} | "
              f"{np.mean([r['nn_d_conv'] for r in res]):.1%} / {np.mean([r['nn_d_scen'] for r in res]):.1%} | "
              f"{mmm(res, 'sim_c_conv', False)} | {mmm(res, 'sim_s_conv', False)} | {mmm(res, 'sim_s_scen', False)} | "
              f"{mmm(res, 'ari_c', False)} |")
    print("  per-cause NN same cause (conv barred), mean:")
    for rname in REPS:
        res = results[(sub, rname)]
        print(f"    {rname:<40}" + "  ".join(f"{SHORT[c]} {np.mean([r[f'pc_{SHORT[c]}_conv'] for r in res]):.1%}" for c in CAUSES))

# ---------- masking examples ----------
ex_rng = np.random.default_rng(SEED)
ex = []
for d in DOMAINS:
    ex.extend(ex_rng.choice(POOL[dom[POOL] == d], 2 if d in ("ai_self", "workplace_agent", "politics_debate", "health_wellbeing") else 1, replace=False))
ex = ex[:10]
print("\nMasking examples (first 260 characters of the response):")
for i in ex:
    b = " ".join(resp[i].split())[:260]
    a = " ".join(m_resp[i].split())[:260]
    print(f"--- {R[i]['id']} [{dom[i]} | {SHORT[cause[i]]}]\nBEFORE: {b}\nAFTER:  {a}")

# ---------- plot ----------
INK, MUTED = "#0b0b0b", "#52514e"
names = list(REPS)
short = ["R0", "R1a", "R1b", "R2", "R2+dom", "R2+scen", "R3"]
fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.8), sharey=True)
for ax, sub in zip(axes, SUBSETS):
    for j, (nm, sh) in enumerate(zip(names, short)):
        res = results[(sub, nm)]
        v = np.array([r["nn_c_conv"] for r in res]); c = (v.mean(), v.min(), v.max())
        w = np.array([r["nn_d_conv"] for r in res]); d = (w.mean(), w.min(), w.max())
        ax.plot([j - 0.12] * 2, [c[1] * 100, c[2] * 100], color="#2a78d6", lw=1.5)
        ax.scatter([j - 0.12], [c[0] * 100], color="#2a78d6", s=36, zorder=3, label="NN same cause" if j == 0 else None)
        ax.plot([j + 0.12] * 2, [d[1] * 100, d[2] * 100], color="#eb6834", lw=1.5)
        ax.scatter([j + 0.12], [d[0] * 100], color="#eb6834", s=36, zorder=3, label="NN same domain" if j == 0 else None)
    ax.axhline(100 / 3, color=MUTED, ls=":", lw=1, label="cause chance 1/3")
    ax.set_xticks(range(len(short)), short, color=INK)
    ax.set_title(f"{sub} (n={len(SUBSETS[sub](DRAWS[0]))})", loc="left", fontsize=10, color=INK)
    ax.set_ylabel("% of nearest neighbours (own conversation barred)", color=MUTED)
    ax.grid(axis="y", color="#ecebe7", lw=0.8)
    ax.tick_params(colors=MUTED)
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
h, l = axes[0].get_legend_handles_labels()
fig.legend(h, l, loc="lower center", ncol=3, frameon=False, fontsize=9, bbox_to_anchor=(0.5, -0.06))
fig.suptitle("bge-m3 · topic removal before evaluation: did topic go down, did cause go up? (dot = mean, line = min-max over 20 draws)",
             x=0.01, ha="left", color=INK)
fig.tight_layout()
fig.savefig(HERE / "topic_vs_cause.png", dpi=150, bbox_inches="tight")
print("\nsaved topic_vs_cause.png, draws.json")
