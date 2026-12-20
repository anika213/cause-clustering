"""36's cPCA on all nine CHIVE runs (35's 9,561 records and embeddings), with the prompt as the background.

36 used a labelled background: C_total - alpha * C_between, with C_between from domain or Petri-scenario means.
WildChat has no domain or scenario labels, so the background here is the records' own prompts (as 23, and the
counterpart of 35's prompt erasure). Project the centred embeddings of X onto the top-k eigenvectors of
    C_X - alpha * C_prompt
where C_X is the covariance of the X embeddings (prompt + response, or response) and C_prompt the covariance of
the full 1,024-dim prompt embeddings (no reduction to top PCs: cPCA only needs the covariance matrix).
alpha = 0 is plain PCA; larger alpha penalises directions along which prompts vary. No labels in the fit.
Main tables: k = 5 and alpha in ALPHAS, as 36. Sensitivity: k in KS (NN statistics only).

Null: cPCA only uses the two covariance matrices, never which prompt belongs to which record, so permuting
prompts changes nothing. Instead the prompt covariance is rotated by a random orthogonal matrix (same
eigenvalues, random directions), 3 draws.
Scoring exactly as 35 (same groups barred, same shuffles): NN macro same cause / same behaviour type against
labels shuffled within Petri scenario or WildChat run, reported twice: with nothing barred (plus the share of
those neighbours that come from the record's own group, i.e. the same WildChat prompt or Petri script family) and
with the own group barred; NN same run; prompt cosine to the neighbour; k-means ARI.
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
from sklearn.metrics import adjusted_rand_score

SEED = 0
random.seed(SEED)
np.random.seed(SEED)
KM_SEEDS, N_PERM, N_NULL = range(3), 100, 3
ALPHAS = [0.0, 0.5, 1.0, 2.0, 5.0, 20.0]
K_MAIN, KS = 5, [3, 5, 20, 50]
A_MAP = 2.0     # alpha drawn in the maps, as 36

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


EMB35 = ROOT / "experiments" / "35_prompt_erasure_all_chive" / "cache"
META = CACHE / "records.jsonl"

if META.exists():
    RECS = [json.loads(l) for l in open(META)]
else:
    RECS = [{k: v for k, v in r.items() if k not in ("prompt", "response")} for run in RUNS for r in build(run)]
    with open(META, "w") as f:
        for r in RECS:
            f.write(json.dumps(r) + "\n")
EMB = {"prompt": [], "response": [], "prompt+response": []}
for run in RUNS:
    E = np.load(EMB35 / f"emb_{run}.npz")          # written by 35 (bge-m3, full length), same record order
    assert len(E["prompt"]) == sum(r["run"] == run for r in RECS), f"{run}: cache does not match the records"
    for t in EMB:
        EMB[t].append(E[t])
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


def eig_desc(M):
    w, V = np.linalg.eigh(M)
    o = np.argsort(w)[::-1]
    return w[o], V[:, o].T


def cov(X):
    Xc = X - X.mean(axis=0)
    return Xc.T @ Xc / len(X)


# ---------- scoring (as 35) ----------
BAR = group[:, None] == group[None, :]          # includes the diagonal


def within_perm(lab, groups):
    out = lab.copy()
    for g in np.unique(groups):
        i = np.where(groups == g)[0]
        out[i] = lab[rng.permutation(i)]
    return out


SUB = {"cause": (HAS_C, cause[HAS_C], CAUSES), "type": (HAS_T, typ[HAS_T], TYPES)}
NULLS = {k: [within_perm(y, stratum[idx]) for _ in range(N_PERM)] for k, (idx, y, _) in SUB.items()}   # same stream as 35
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
        Ss = S[np.ix_(idx, idx)]
        # nothing barred except the record itself: how often is the neighbour a near-copy (same group)?
        nn0 = np.where(np.eye(len(idx), dtype=bool), -np.inf, Ss).argmax(axis=1)
        mac0 = lambda yy: np.mean([(yy[nn0] == yy)[yy == c].mean() for c in classes])
        out[f"nn0_{key}"], out[f"p95_0_{key}"] = float(mac0(y)), float(np.percentile([mac0(yy) for yy in NULLS[key]], 95))
        out[f"samegroup_{key}"] = float((group[idx][nn0] == group[idx]).mean())
        nn = np.where(BAR_SUB[key], -np.inf, Ss).argmax(axis=1)
        mac = lambda yy: np.mean([(yy[nn] == yy)[yy == c].mean() for c in classes])
        w = [mac(yy) for yy in NULLS[key]]
        out[f"nn_{key}"], out[f"wmean_{key}"], out[f"p95_{key}"] = float(mac(y)), float(np.mean(w)), float(np.percentile(w, 95))
        for d in DSETS:                                    # the same neighbours, scored inside one dataset
            m = dataset[idx] == d
            cl = [c for c in classes if (y[m] == c).sum() >= 5]
            mac_d = lambda yy: np.mean([(yy[nn] == yy)[m & (yy == c)].mean() for c in cl])
            out[f"nn_{key}_{d}"] = float(mac_d(y))
            out[f"p95_{key}_{d}"] = float(np.percentile([mac_d(yy) for yy in NULLS[key]], 95))
    if km:
        out["ari_cause"] = km_ari(E[HAS_C], cause[HAS_C], len(CAUSES))
        out["ari_type"] = km_ari(E[HAS_T], typ[HAS_T], len(TYPES))
        out["ari_run"] = km_ari(E, run_, len(RUNS))
    return out


def mean_dict(ds):
    return {k: float(np.mean([d[k] for d in ds])) for k in ds[0]}


HEAD = ("| space | ARI cause | ARI type | ARI run | NN same cause, nothing barred (p95) | neighbour from same prompt / script family | "
        "NN same cause (shuffle mean / p95) | NN same type, nothing barred (p95) | neighbour from same prompt / script family | "
        "NN same type (shuffle mean / p95) | NN same run | prompt cosine to neighbour |\n|---|---|---|---|---|---|---|---|---|---|---|---|")


def row(name, r):
    a = lambda k: f"{r[k]:.3f}" if k in r else "–"
    return (f"| {name} | {a('ari_cause')} | {a('ari_type')} | {a('ari_run')} | {r['nn0_cause']:.1%} ({r['p95_0_cause']*100:.1f}) | {r['samegroup_cause']:.1%} | "
            f"{r['nn_cause']:.1%} ({r['wmean_cause']*100:.1f} / {r['p95_cause']*100:.1f}) | {r['nn0_type']:.1%} ({r['p95_0_type']*100:.1f}) | {r['samegroup_type']:.1%} | "
            f"{r['nn_type']:.1%} ({r['wmean_type']*100:.1f} / {r['p95_type']*100:.1f}) | {r['nn_run']:.0%} | {r['nn_prompt_cos']:.2f} |")


def top2(E):
    Ec = E - E.mean(axis=0)
    _, S, Vt = np.linalg.svd(Ec, full_matrices=False)
    return Ec @ Vt[:2].T, (S[:2] ** 2).sum() / (S ** 2).sum()


INK, MUTED = "#0b0b0b", "#52514e"
DCOL = dict(zip(DSETS, ["#2a78d6", "#eb6834", "#1baf7a"]))
CCOL = dict(zip(CAUSES, ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#6250d6", "#8a8984"]))
rng_plot = np.random.default_rng(SEED)
RES = {}
Cp = cov(XP)
print(f"chance: NN cause {1 / len(CAUSES):.1%}, NN type {1 / len(TYPES):.1%}; prompt cosine of random pairs {PROMPT_COS_RANDOM:.3f}")
for text in ["prompt+response", "response"]:
    X = EMB[text]
    Xc = X - X.mean(axis=0)
    Cx = cov(X)
    print(f"\n===== X = {text} (tr C_X = {np.trace(Cx):.3f}, tr C_prompt = {np.trace(Cp):.3f}) =====\n{HEAD}")
    RES[(text, "raw")] = score(X)
    print(row("raw", RES[(text, "raw")]), flush=True)
    spaces = {"raw": X}
    for a in ALPHAS:
        w, V = eig_desc(Cx - a * Cp)
        Vk = V[:K_MAIN]
        share = np.trace(Vk @ Cp @ Vk.T) / np.trace(Vk @ Cx @ Vk.T)
        name = f"cPCA prompt-bg, α = {a:g}, k = {K_MAIN}"
        RES[(text, name)] = score(Xc @ Vk.T)
        print(row(f"{name} (prompt var / X var in kept dirs {share:.2f}; {int((w > 0).sum())} positive eigenvalues)", RES[(text, name)]), flush=True)
        if a in (1.0, A_MAP):
            spaces[name] = Xc @ Vk.T
    for a in [1.0, 2.0, 5.0]:                       # null: prompt covariance rotated at random
        rs = []
        for _ in range(N_NULL):
            Q, _ = np.linalg.qr(rng.standard_normal(Cp.shape))
            rs.append(score(Xc @ eig_desc(Cx - a * Q @ Cp @ Q.T)[1][:K_MAIN].T, km=False))
        RES[(text, f"null rotated, α = {a:g}")] = mean_dict(rs)
        print(row(f"null: cPCA, rotated prompt covariance, α = {a:g}, k = {K_MAIN}", RES[(text, f"null rotated, α = {a:g}")]), flush=True)

    for key in SUB:
        print(f"\nNN same {key} inside each dataset (shuffle p95), k = {K_MAIN}")
        print("| space | " + " | ".join(DSETS) + " |\n|---|---|---|---|")
        for name in ["raw"] + [f"cPCA prompt-bg, α = {a:g}, k = {K_MAIN}" for a in ALPHAS]:
            r = RES[(text, name)]
            print(f"| {name} | " + " | ".join(f"{r[f'nn_{key}_{d}']:.1%} ({r[f'p95_{key}_{d}']*100:.1f})" for d in DSETS) + " |")

    for key, title in [("cause", "NN same cause (points above shuffle p95)"), ("type", "NN same type (points above shuffle p95)"),
                       ("ctx", "NN same run / prompt cosine to neighbour")]:
        print(f"\nk sensitivity, {text}: {title}")
        print("| k | " + " | ".join(f"α = {a:g}" for a in ALPHAS) + " |\n|---|" + "---|" * len(ALPHAS))
        for k in KS:
            cells = []
            for a in ALPHAS:
                if (text, a, k) not in RES:
                    RES[(text, a, k)] = score(Xc @ eig_desc(Cx - a * Cp)[1][:k].T, km=False)
                r = RES[(text, a, k)]
                cells.append(f"{r[f'nn_{key}']:.1%} ({(r[f'nn_{key}'] - r[f'p95_{key}']) * 100:+.1f})" if key != "ctx"
                             else f"{r['nn_run']:.0%} / {r['nn_prompt_cos']:.2f}")
            print(f"| {k} | " + " | ".join(cells) + " |", flush=True)

    fig, axes = plt.subplots(2, 3, figsize=(19, 10.8))
    for c_, (name, E) in enumerate(spaces.items()):
        Z2, ev = top2(E)
        r = RES[(text, name)]
        title = "Raw embeddings" if name == "raw" else "After " + name.replace("prompt-bg", "prompt background")
        stats = [(dataset, DCOL, "dataset", np.arange(N),
                  f"k-means ARI run {r['ari_run']:.2f} · NN same run {r['nn_run']:.0%} · same dataset {r['nn_dset']:.0%}\n"
                  f"prompt cosine to neighbour {r['nn_prompt_cos']:.2f} (random pair {PROMPT_COS_RANDOM:.2f})"),
                 (cause, CCOL, "cause", HAS_C,
                  f"k-means ARI cause {r['ari_cause']:.3f} · NN same cause {r['nn_cause']:.1%} (shuffle p95 {r['p95_cause']:.1%})\n"
                  f"k-means ARI type {r['ari_type']:.3f} · NN same type {r['nn_type']:.1%} (shuffle p95 {r['p95_type']:.1%})")]
        for r_, (lab, cmap, what, idx, stat) in enumerate(stats):
            ax = axes[r_, c_]
            order = rng_plot.permutation(idx)
            ax.scatter(Z2[order, 0], Z2[order, 1], c=[cmap[v] for v in lab[order]], s=6, alpha=0.55, linewidths=0)
            ax.set_title(f"{title}, coloured by {what}\n{stat}", loc="left", fontsize=9.3, color=INK)
            ax.set_xlabel("PC1", color=MUTED); ax.set_ylabel("PC2", color=MUTED)
            ax.tick_params(colors=MUTED)
            for sp in ["top", "right"]:
                ax.spines[sp].set_visible(False)
            if c_ == 2:
                h = [plt.Line2D([], [], marker="o", ls="", color=cmap[v], label=f"{v} ({(lab == v).sum()})") for v in cmap]
                ax.legend(handles=h, loc="center left", bbox_to_anchor=(1.01, 0.5), frameon=False, fontsize=8.5, title=what, alignment="left")
        print(f"  map, {name}: the 2-D map shows {ev:.1%} of that space's variance")
    fig.suptitle(f"All nine CHIVE runs ({N} records), bge-m3, X = {text}: raw vs cPCA with the prompt as background; top two principal "
                 f"components of each space.\nEach column is one map shown twice (bottom: the {len(HAS_C)} records with a cause tag); statistics "
                 f"are computed in the full space of that column. Chance: NN cause {1 / len(CAUSES):.0%}, NN type {1 / len(TYPES):.0%}.",
                 x=0.01, ha="left", color=INK, fontsize=11)
    fig.tight_layout()
    out = f"raw_vs_cpca_{text.replace('+', '_')}.png"
    fig.savefig(HERE / out, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"saved {out}")

json.dump({" | ".join(map(str, k)): r for k, r in RES.items()}, open(HERE / "results.json", "w"), indent=1)
