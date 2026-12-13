"""34 on all nine CHIVE eval runs: remove the prompt embedding from the prompt + response embedding. No labels in any fit.

Records: every investigation that has a CHIVE cause tag (is_mistake, first of the 7 cause tags in `categories`;
8 runs, qwen3_32b has none) or an LLM behaviour type kept by the distributional filter (31's set; 9 runs).
Texts (bge-m3, full length): prompt = rendered messages, response = first completion the grader marked yes
(else the first), and prompt + response.

With n ~ 9,500 > d = 1,024 the covariances are full rank. That does NOT make it possible to give LEACE the whole
prompt embedding as the concept: Sigma_XZ is then a full-rank 1,024 x 1,024 matrix, so LEACE erases every
direction of X (checked below). LEACE removes *directions of X*, and every direction of X covaries with some
direction of the prompt. Two ways to remove prompt information are therefore run:
  LEACE, Z = top-k prompt PCs:  r(x) = x - W^+ P W (x - mu); erases k directions of X. Needs only x at use time.
  Residual, Z = full prompt embedding:  r(x, z) = x - B z, B = ridge regression of X on Z. Removes everything
      about X that is linearly predictable from the record's own prompt, and leaves X's dimension intact.
      Fitted in-sample and cross-fitted (5 folds by prompt group, so no record is predicted by a map that saw it).
Baseline: difference x - z. Nulls: LEACE and the cross-fitted residual with the prompts permuted across records.

Scoring. Neighbours may not come from the record's own group: Petri script family (shared by both Petri runs),
or the same WildChat prompt (the same prompt_id is used by several models' runs).
  NN macro same cause (7 causes) among cause-tagged records, NN macro same behaviour type among typed records;
  null = labels shuffled within Petri scenario (Petri) or within run (WildChat), 100 shuffles, mean / p95.
  Context: NN same run, NN same dataset (Petri / WildChat / WildChat-thinking), and the mean cosine between a
  record's prompt embedding and its neighbour's prompt embedding (random pairs for reference).
  k-means ARI vs cause (k = 7), vs type (k = n types) and vs run (k = 9); 3 seeds.
"""
import hashlib
import json
import os
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
import random
import re
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.cluster import KMeans
from sklearn.covariance import LedoitWolf
from sklearn.metrics import adjusted_rand_score
from sklearn.model_selection import GroupKFold

SEED = 0
random.seed(SEED)
np.random.seed(SEED)
KM_SEEDS, N_PERM, N_NULL = range(3), 100, 3
KS = [10, 50, 100, 300, 600]
K_DRAW = 100
RIDGE_GRID = [1e-3, 1e-2, 1e-1, 1.0]     # ridge penalty as a multiple of the mean eigenvalue of Z'Z

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CHIVE = ROOT / "data" / "chive"
sys.path.insert(0, str(ROOT / "adding_behavioural_gt"))
from distributional_filter import chive_tags, flags  # noqa: E402

RUNS = ["gemma3_27b_it_wildchat_eval", "llama3_1_8b_wildchat_eval", "qwen3_32b_wildchat_eval", "qwen3_8b_petri_eval",
        "qwen3_8b_wildchat_eval", "qwen3_8b_wildchat_thinking_eval", "qwen3p5_397b_petri_eval",
        "qwen3p5_397b_wildchat_eval", "qwen3p5_397b_wildchat_thinking_eval"]
CAUSE_TAGS = ["over_anchoring", "misinterpretation", "entity_or_register_association", "spurious_association",
              "memorized_retrieval", "knowledge_absence", "statistical_or_lexical_artifact"]
CACHE = HERE / "cache"
CACHE.mkdir(exist_ok=True)


def render(messages):
    names = {"system": "System", "user": "User", "assistant": "Assistant", "tool": "Tool"}
    return "\n".join(f"{names.get(m['role'], m['role'])}: {m['content']}" for m in messages)


def build(run):
    """Records of one run: id, labels, groups and the three texts."""
    tags = chive_tags(run)
    lab = {l["prompt_id"]: l for l in map(json.loads, open(ROOT / "adding_behavioural_gt" / "outputs" / f"{run}.jsonl"))
           if l.get("parse_ok") and not l.get("is_fewshot_example")}
    typ = {p: l["primary"] for p, l in lab.items() if not flags(l, None if tags is None else tags.get(p, {}), "")["drop"]}
    cau = {}
    for p, m in (tags or {}).items():
        c = next((t for t in m["categories"] if t in CAUSE_TAGS), None) if m["is_mistake"] else None
        if c:
            cau[p] = c
    want, out, seen = set(typ) | set(cau), [], set()
    for line in open(CHIVE / run / "investigations.jsonl"):
        m = re.search(r'"prompt_id": "([^"]+)"', line[:300])
        if m and m.group(1) not in want:
            continue
        r = json.loads(line)
        pid = r["prompt_id"]
        if pid not in want or pid in seen:
            continue
        seen.add(pid)
        yes = [j for j, ok in enumerate(r["baseline_grader_verdicts"]) if ok]
        prompt, resp = render(r["messages"]), r["completions"][yes[0] if yes else 0] or ""
        petri = "_petri_" in run
        scen = re.sub(r"_e\d+_t\d+$", "", pid.removeprefix("petri_")) if petri else None
        out.append(dict(
            id=f"{run}__{pid}", run=run, cause=cau.get(pid), type=typ.get(pid),
            dataset="Petri" if petri else "WildChat, thinking" if "thinking" in run else "WildChat",
            # barring group: Petri script family; WildChat: the prompt itself (shared by several models' runs)
            group="petri:" + "_".join(scen.split("_")[:2]) if petri else "wc:" + hashlib.sha1(prompt.encode()).hexdigest()[:16],
            stratum="petri:" + scen if petri else run,      # labels are shuffled within this for the null
            scen=scen, prompt=prompt, response=resp))
    return out


def embed(run, recs):
    f = CACHE / f"emb_{run}.npz"
    if f.exists():
        return dict(np.load(f))
    import torch
    from sentence_transformers import SentenceTransformer
    global _MODEL
    if "_MODEL" not in globals():
        torch.manual_seed(SEED)
        device = "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"
        _MODEL = SentenceTransformer("BAAI/bge-m3", device=device)
        _MODEL.max_seq_length = 8192
    texts = {"prompt": [r["prompt"] for r in recs], "response": [r["response"] for r in recs],
             "prompt+response": [r["prompt"] + "\n\n" + r["response"] for r in recs]}
    E = {}
    for t, T in texts.items():
        order = np.argsort([len(x) for x in T])               # similar lengths together: little padding
        out = np.zeros((len(T), 1024), dtype=np.float32)
        short = [i for i in order if len(T[i]) <= 6000]
        long_ = [i for i in order if len(T[i]) > 6000]
        for idx, bs in [(short, 16), (long_, 1)]:
            if idx:
                out[idx] = _MODEL.encode([T[i] for i in idx], batch_size=bs, show_progress_bar=False,
                                         convert_to_numpy=True, normalize_embeddings=True)
        E[t] = out
    np.savez(f, **E)
    return E


RECS, EMB = [], {"prompt": [], "response": [], "prompt+response": []}
for run in RUNS:
    recs = build(run)
    E = embed(run, recs)
    assert len(E["prompt"]) == len(recs), f"{run}: stale cache"
    RECS += [{k: v for k, v in r.items() if k not in ("prompt", "response")} for r in recs]
    for t in EMB:
        EMB[t].append(E[t])
    print(f"{run}: {len(recs)} records ({sum(r['cause'] is not None for r in recs)} with a cause tag, "
          f"{sum(r['type'] is not None for r in recs)} with a kept type)", flush=True)
EMB = {t: np.concatenate(v).astype(np.float64) for t, v in EMB.items()}
N = len(RECS)
col = lambda k: np.array([r[k] if r[k] is not None else "" for r in RECS])
cause, typ, run_, dataset, stratum = col("cause"), col("type"), col("run"), col("dataset"), col("stratum")
group = np.unique(col("group"), return_inverse=True)[1]
HAS_C, HAS_T = np.flatnonzero(cause != ""), np.flatnonzero(typ != "")
CAUSES, TYPES, DSETS = sorted(set(cause[HAS_C])), sorted(set(typ[HAS_T])), ["Petri", "WildChat", "WildChat, thinking"]
XP = EMB["prompt"]
PN = XP / np.linalg.norm(XP, axis=1, keepdims=True)
rng = np.random.default_rng(SEED)
print(f"\n{N} records, {len(set(group))} groups; {len(HAS_C)} with a cause tag ({len(CAUSES)} causes), "
      f"{len(HAS_T)} with a type ({len(TYPES)} types)")
print("causes:", {c: int((cause == c).sum()) for c in CAUSES})
PROMPT_COS_RANDOM = float(np.mean([(PN[rng.permutation(N)] * PN).sum(1).mean() for _ in range(5)]))


def l2(a):
    n = np.linalg.norm(a, axis=1, keepdims=True)
    return a / np.where(n == 0, 1, n)


def pcs(Z, k):
    Zc = Z - Z.mean(axis=0)
    U, S, _ = np.linalg.svd(Zc, full_matrices=False)
    return U[:, :k] * S[:k], float((S[:k] ** 2).sum() / (S ** 2).sum())


def leace(X, Z, gamma):
    """LEACE of X against real-valued targets Z (n x k). Returns erased X (centred) and the rank erased."""
    n, d = X.shape
    Xc, Zc = X - X.mean(axis=0), Z - Z.mean(axis=0)
    lam, V = np.linalg.eigh(Xc.T @ Xc / n)
    e = (1 - gamma) * np.clip(lam, 0, None) + gamma * lam.sum() / d
    W, Wi = (V * e ** -0.5) @ V.T, (V * e ** 0.5) @ V.T
    U, s, _ = np.linalg.svd(W @ (Xc.T @ Zc / n), full_matrices=False)
    U = U[:, s > s.max() * 1e-8]
    return Xc - Xc @ (Wi @ U @ U.T @ W).T, U.shape[1]


def ridge_fit(Z, X, a):
    """B (with intercept) for X ~ Z, penalty a * mean eigenvalue of Z'Z."""
    mz, mx = Z.mean(axis=0), X.mean(axis=0)
    Zc = Z - mz
    G = Zc.T @ Zc
    B = np.linalg.solve(G + a * np.trace(G) / G.shape[0] * np.eye(G.shape[0]), Zc.T @ (X - mx))
    return lambda Zn: (Zn - mz) @ B + mx


def r2(X, pred):
    return 1 - ((X - pred) ** 2).sum() / ((X - X.mean(axis=0)) ** 2).sum()


FOLDS = list(GroupKFold(5).split(np.zeros(N), groups=group))


def residual_crossfit(X, Z):
    """X minus its ridge prediction from Z; each record predicted by a map fitted on the other 4/5 of the groups.
    The penalty is chosen once, on a held-out fifth of the first training fold."""
    tr0 = FOLDS[0][0]
    inner_tr, inner_va = next(GroupKFold(5).split(tr0, groups=group[tr0]))
    val = {a: r2(X[tr0[inner_va]], ridge_fit(Z[tr0[inner_tr]], X[tr0[inner_tr]], a)(Z[tr0[inner_va]])) for a in RIDGE_GRID}
    a = max(val, key=val.get)
    pred = np.zeros_like(X)
    for tr, te in FOLDS:
        pred[te] = ridge_fit(Z[tr], X[tr], a)(Z[te])
    return X - pred, a, float(r2(X, pred))


# ---------- scoring ----------
BAR = group[:, None] == group[None, :]          # includes the diagonal


def within_perm(lab, groups):
    out = lab.copy()
    for g in np.unique(groups):
        i = np.where(groups == g)[0]
        out[i] = lab[rng.permutation(i)]
    return out


SUB = {"cause": (HAS_C, cause[HAS_C], CAUSES), "type": (HAS_T, typ[HAS_T], TYPES)}
NULLS = {k: [within_perm(y, stratum[idx]) for _ in range(N_PERM)] for k, (idx, y, _) in SUB.items()}   # fixed for every space
BAR_SUB = {k: BAR[np.ix_(idx, idx)] for k, (idx, _, _) in SUB.items()}


def km_ari(E, y, k):
    return float(np.mean([adjusted_rand_score(y, KMeans(k, n_init=3, random_state=s).fit_predict(E)) for s in KM_SEEDS]))


def score(E, km=True):
    E = l2(E).astype(np.float32)
    S = E @ E.T
    nn = np.where(BAR, -np.inf, S).argmax(axis=1)
    out = dict(nn_run=float((run_[nn] == run_).mean()), nn_dset=float((dataset[nn] == dataset).mean()),
               nn_prompt_cos=float((PN[nn] * PN).sum(1).mean()))
    for key, (idx, y, classes) in SUB.items():
        nn = np.where(BAR_SUB[key], -np.inf, S[np.ix_(idx, idx)]).argmax(axis=1)
        mac = lambda yy: np.mean([(yy[nn] == yy)[yy == c].mean() for c in classes])
        w = [mac(yy) for yy in NULLS[key]]
        out[f"nn_{key}"], out[f"wmean_{key}"], out[f"p95_{key}"] = float(mac(y)), float(np.mean(w)), float(np.percentile(w, 95))
        for d in DSETS:                                    # the same neighbours, scored inside one dataset
            m = dataset[idx] == d
            cl = [c for c in classes if (y[m] == c).sum() >= 5]
            mac_d = lambda yy: np.mean([(yy[nn] == yy)[m & (yy == c)].mean() for c in cl])
            out[f"nn_{key}_{d}"] = float(mac_d(y))
            out[f"p95_{key}_{d}"] = float(np.percentile([mac_d(yy) for yy in NULLS[key]], 95))
        if key == "cause":
            for c in classes:
                out[f"pc_{c}"] = float((y[nn] == y)[y == c].mean())
    if km:
        out["ari_cause"] = km_ari(E[HAS_C], cause[HAS_C], len(CAUSES))
        out["ari_type"] = km_ari(E[HAS_T], typ[HAS_T], len(TYPES))
        out["ari_run"] = km_ari(E, run_, len(RUNS))
    return out


def mean_dict(ds):
    return {k: float(np.mean([d[k] for d in ds])) for k in ds[0]}


HDR = (f"{'space':<46}{'ARI c':>7}{'ARI t':>7}{'ARI run':>8}{'NN cause (shuf mean / p95)':>30}{'NN type (shuf mean / p95)':>30}"
       f"{'NN run':>8}{'NN dset':>8}{'NN prompt cos':>14}")


def line(name, r):
    ari = f"{r['ari_cause']:>+7.3f}{r['ari_type']:>+7.3f}{r['ari_run']:>+8.3f}" if "ari_cause" in r else f"{'':>22}"
    return (f"{name:<46}{ari}{r['nn_cause']:>10.1%} ({r['wmean_cause']:.1%} / {r['p95_cause']:.1%})"
            f"{r['nn_type']:>10.1%} ({r['wmean_type']:.1%} / {r['p95_type']:.1%}){r['nn_run']:>8.1%}{r['nn_dset']:>8.1%}{r['nn_prompt_cos']:>14.3f}")


def top2(E):
    Ec = E - E.mean(axis=0)
    _, S, Vt = np.linalg.svd(Ec, full_matrices=False)
    return Ec @ Vt[:2].T, (S[:2] ** 2).sum() / (S ** 2).sum()


INK, MUTED = "#0b0b0b", "#52514e"
DCOL = dict(zip(DSETS, ["#2a78d6", "#eb6834", "#1baf7a"]))
CCOL = dict(zip(CAUSES, ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#6250d6", "#8a8984"]))
RES = {}
print(f"chance: NN cause {1 / len(CAUSES):.1%}, NN type {1 / len(TYPES):.1%}; prompt cosine of random pairs {PROMPT_COS_RANDOM:.3f}")
for text in ["prompt+response", "response"]:
    X = EMB[text]
    g_lw = float(LedoitWolf().fit(X).shrinkage_)
    Xc = X - X.mean(axis=0)
    cos_p = float((l2(X) * PN).sum(axis=1).mean())
    print(f"\n===== X = {text} (Ledoit-Wolf γ = {g_lw:.4f}; mean cosine between X and its prompt embedding {cos_p:.3f}) =====")
    _, rank_full = leace(X, XP, g_lw)
    print(f"LEACE with the full prompt embedding as Z would erase {rank_full} of {X.shape[1]} dimensions")
    spaces, notes = {"raw": X, "difference: X - prompt embedding": X - XP}, {}
    for k in KS:
        Zk, ev = pcs(XP, k)
        E, rank = leace(X, Zk, g_lw)
        spaces[f"LEACE prompt, k={k}"] = E
        notes[f"LEACE k={k}"] = (f"prompt PCs hold {ev:.1%} of prompt variance; rank erased {rank}; "
                                 f"edit removes {1 - (E ** 2).sum() / (Xc ** 2).sum():.1%} of X's variance")
    a_in = 1e-2
    pred_in = ridge_fit(XP, X, a_in)(XP)
    spaces["residual on prompt, in-sample"] = X - pred_in
    notes["residual, in-sample"] = f"penalty {a_in:g}; R2 prompt -> X {r2(X, pred_in):.3f} (in-sample)"
    E, a_cv, r2_cv = residual_crossfit(X, XP)
    spaces["residual on prompt, cross-fitted"] = E
    notes["residual, cross-fitted"] = f"penalty {a_cv:g} (chosen on held-out groups); held-out R2 prompt -> X {r2_cv:.3f}"
    print(HDR)
    for name, E in spaces.items():
        RES[(text, name)] = score(E)
        print(line(name, RES[(text, name)]), flush=True)
    Zk, _ = pcs(XP, K_DRAW)
    nulls = {f"null: LEACE, prompts permuted, k={K_DRAW}": lambda: leace(X, Zk[rng.permutation(N)], g_lw)[0],
             "null: residual cross-fitted, prompts permuted": lambda: residual_crossfit(X, XP[rng.permutation(N)])[0]}
    for name, f in nulls.items():
        RES[(text, name)] = mean_dict([score(f(), km=False) for _ in range(N_NULL)])
        print(line(name, RES[(text, name)]), flush=True)
    print("notes:")
    for k, note in notes.items():
        print(f"  {k:<24} {note}")
    MAIN = ["raw", "difference: X - prompt embedding", f"LEACE prompt, k={K_DRAW}", "residual on prompt, cross-fitted"]
    for key in SUB:
        print(f"NN same {key} inside each dataset (p95 of the shuffle)")
        for name in MAIN:
            print(f"  {name:<36}" + "".join(f"{d:>20} {RES[(text, name)][f'nn_{key}_{d}']:.1%} ({RES[(text, name)][f'p95_{key}_{d}']:.1%})" for d in DSETS))
    print("per cause, NN same cause")
    for name in MAIN:
        print(f"  {name:<36}" + "".join(f"{c[:12]:>14} {RES[(text, name)][f'pc_{c}']:.0%}" for c in CAUSES))

    cols = {"raw": "Raw embeddings", f"LEACE prompt, k={K_DRAW}": f"LEACE erases the top {K_DRAW} prompt PCs",
            "residual on prompt, cross-fitted": "Residual on the full prompt embedding (cross-fitted)"}
    fig, axes = plt.subplots(2, 3, figsize=(19, 10.8))
    for c_, (name, title) in enumerate(cols.items()):
        Z2, ev = top2(spaces[name])
        r = RES[(text, name)]
        stats = [(dataset, DCOL, "dataset", np.arange(N),
                  f"k-means ARI run {r['ari_run']:.2f} · NN same run {r['nn_run']:.0%} · same dataset {r['nn_dset']:.0%}\n"
                  f"prompt cosine to neighbour {r['nn_prompt_cos']:.2f} (random pair {PROMPT_COS_RANDOM:.2f})"),
                 (cause, CCOL, "cause", HAS_C,
                  f"k-means ARI cause {r['ari_cause']:.3f} · NN same cause {r['nn_cause']:.1%} (shuffle p95 {r['p95_cause']:.1%})\n"
                  f"k-means ARI type {r['ari_type']:.3f} · NN same type {r['nn_type']:.1%} (shuffle p95 {r['p95_type']:.1%})")]
        for r_, (lab, cmap, what, idx, stat) in enumerate(stats):
            ax = axes[r_, c_]
            order = rng.permutation(idx)                # random draw order so no class sits on top
            ax.scatter(Z2[order, 0], Z2[order, 1], c=[cmap[v] for v in lab[order]], s=6, alpha=0.55, linewidths=0)
            ax.set_title(f"{title}, coloured by {what}\n{stat}", loc="left", fontsize=9.3, color=INK)
            ax.set_xlabel("PC1", color=MUTED); ax.set_ylabel("PC2", color=MUTED)
            ax.tick_params(colors=MUTED)
            for sp in ["top", "right"]:
                ax.spines[sp].set_visible(False)
            if c_ == 2:
                h = [plt.Line2D([], [], marker="o", ls="", color=cmap[v], label=f"{v} ({(lab == v).sum()})") for v in cmap]
                ax.legend(handles=h, loc="center left", bbox_to_anchor=(1.01, 0.5), frameon=False, fontsize=8.5, title=what, alignment="left")
        print(f"  {name}: the 2-D map shows {ev:.1%} of that space's variance")
    fig.suptitle(f"All nine CHIVE runs ({N} records), bge-m3, X = {text}: raw vs prompt removed; top two principal components of each space.\n"
                 f"Each column is one map shown twice (bottom: the {len(HAS_C)} records with a cause tag); statistics are computed in the full "
                 f"space. Chance: NN cause {1 / len(CAUSES):.0%}, NN type {1 / len(TYPES):.0%}.", x=0.01, ha="left", color=INK, fontsize=11)
    fig.tight_layout()
    out = f"raw_vs_prompt_removed_{text.replace('+', '_')}.png"
    fig.savefig(HERE / out, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"saved {out}")

json.dump({f"{t} | {n}": r for (t, n), r in RES.items()}, open(HERE / "results.json", "w"), indent=1)
