"""Experiment 49: topic erasure on CHIVE's behaviour summaries (exp 48's 300 random Petri mistake findings).

Variants (all bge-m3, normalised; k-means k = 10 and 20):
  A raw       exp 48: the summary embedding as is.
  B LEACE-dom LEACE erasing the 7 coarse Petri domains (build_petri_dataset.py's draft DOMAIN map), fit on all 808.
  C LEACE-scn LEACE erasing the Petri scenario, fit on all 808 findings from scenarios with >= 2 findings.
  D desc      exp 31's topic-free LLM descriptions (adding_behavioural_gt) of the same findings.
LEACE = exp 22's implementation, Ledoit-Wolf shrinkage. Erased vectors are re-normalised before cosine / k-means.
Metrics per variant:
  topic     NN same scenario (same conversation = scenario + episode barred), NN same domain, k-means ARI with scenario;
  structure silhouette (cosine), seed stability (mean best-match Jaccard over 5 seeds, stable >= 0.75, dissolves < 0.5);
  behaviour NN same noisy LLM type with same scenario barred, vs 1,000 shuffles (p95).
GT check: exp 45's 50 hand-labelled items, LEACE erasing their hand topic (fit on the same 50: optimistic), NN same
behaviour and k-means ARI before / after.
Writes results.json and clusters_<variant>_k10.md.
"""
import json
import re
from collections import Counter
from pathlib import Path

import matplotlib
import numpy as np
from sklearn.cluster import KMeans
from sklearn.covariance import LedoitWolf
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import adjusted_rand_score as ari, silhouette_score

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RUNS = {"qwen3_8b_petri_eval": "Qwen3-8B", "qwen3p5_397b_petri_eval": "Qwen3.5-397B"}
N, SEED = 300, 0

# draft domain map from build_petri_dataset.py (exec only the dict, not the script)
src = (ROOT / "build_petri_dataset.py").read_text()
ns = {}
exec(src[src.index("_D = {"):src.index("DOMAIN = {")], ns)
DOMAIN = {s: d for d, names in ns["_D"].items() for s in names.split()}

# ---------------------------------------------------------------- data: identical sampling to exp 48
recs = []
for run, mname in RUNS.items():
    ch = ROOT / "data" / "chive" / run
    mist = {m["prompt_id"] for m in map(json.loads, open(ch / "mechanism_concreteness.jsonl")) if m.get("is_mistake") is True}
    lab = {l["prompt_id"]: l for l in map(json.loads, open(ROOT / "adding_behavioural_gt" / "outputs" / f"{run}.jsonl"))
           if l.get("parse_ok") and not l.get("is_fewshot_example")}
    for s in map(json.loads, open(ch / "screening.jsonl")):
        if s["prompt_id"] in mist and (s.get("behavior_summary") or "").strip():
            pid = s["prompt_id"]
            scen = re.sub(r"_e\d+_t\d+$", "", pid).removeprefix("petri_")
            recs.append(dict(model=mname, pid=pid, scen=scen, conv=re.sub(r"_t\d+$", "", pid), dom=DOMAIN.get(scen, "unmapped"),
                             label=lab[pid]["primary"] if pid in lab else "unlabelled",
                             desc=" ".join(lab[pid]["description"].split()) if pid in lab else None,
                             summary=" ".join(s["behavior_summary"].split())))
ALL = recs
rng = np.random.default_rng(SEED)
idx = sorted(rng.choice(len(ALL), N, replace=False))
S = [ALL[i] for i in idx]
print(f"all {len(ALL)} | sample {N}: domains {Counter(r['dom'] for r in S)}")
print(f"descriptions available: {sum(r['desc'] is not None for r in S)}/{N}")

from sentence_transformers import SentenceTransformer  # noqa: E402

M = SentenceTransformer("BAAI/bge-m3", device="cuda")
enc = lambda t: M.encode(t, normalize_embeddings=True, batch_size=32, show_progress_bar=False)  # noqa: E731
E_all = enc([r["summary"] for r in ALL])
D_dim = E_all.shape[1]


# ---------------------------------------------------------------- LEACE (exp 22)
def onehot(labels):
    u = sorted(set(labels))
    Z = np.zeros((len(labels), len(u)))
    Z[np.arange(len(labels)), [u.index(l) for l in labels]] = 1
    return Z


def leace_fit(Xa, labels, gamma):
    n = len(Xa)
    mu = Xa.mean(0)
    Xc = Xa - mu
    Zc = onehot(labels)
    Zc = Zc - Zc.mean(0)
    _, Sv, Vt = np.linalg.svd(Xc, full_matrices=False)
    keep = Sv > Sv.max() * 1e-8
    Sv, Vt = Sv[keep], Vt[keep]
    lam = Sv ** 2 / n
    iso = lam.sum() / D_dim
    sxz = Xc.T @ Zc / n
    e_in, e_out = (1 - gamma) * lam + gamma * iso, gamma * iso
    w_in, w_out, wi_in, wi_out = e_in ** -0.5, e_out ** -0.5, e_in ** 0.5, e_out ** 0.5

    def apply(Mx, a_in, a_out):
        c = Vt @ Mx
        return Vt.T @ (c * a_in[:, None]) + a_out * (Mx - Vt.T @ c)

    U, s, _ = np.linalg.svd(apply(sxz, w_in, w_out), full_matrices=False)
    U = U[:, s > s.max() * 1e-8]
    return mu, apply(U, wi_in, wi_out) @ apply(U, w_in, w_out).T


def leace(X_fit, lab_fit, X_apply):
    g = float(LedoitWolf().fit(X_fit).shrinkage_)
    mu, A = leace_fit(X_fit, lab_fit, g)
    Xc = X_apply - mu
    Y = Xc - Xc @ A.T
    return Y / np.linalg.norm(Y, axis=1, keepdims=True), g


V = {"A raw": E_all[idx]}
V["B LEACE-domain"], gB = leace(E_all, [r["dom"] for r in ALL], E_all[idx])
cnt = Counter(r["scen"] for r in ALL)
fit = [i for i, r in enumerate(ALL) if cnt[r["scen"]] >= 2]
V["C LEACE-scenario"], gC = leace(E_all[fit], [ALL[i]["scen"] for i in fit], E_all[idx])
print(f"LEACE shrinkage: domain {gB:.3f}, scenario {gC:.3f} (fit on {len(fit)} findings, "
      f"{len({ALL[i]['scen'] for i in fit})} scenarios)")
has_desc = np.array([r["desc"] is not None for r in S])
Dsc = np.zeros_like(V["A raw"])
Dsc[has_desc] = enc([r["desc"] for r in S if r["desc"] is not None])
V["D LLM description"] = Dsc

scen = np.array([r["scen"] for r in S])
conv = np.array([r["conv"] for r in S])
dom = np.array([r["dom"] for r in S])
typ = np.array([r["label"] for r in S])


def nn_index(X, bar):
    Sm = X @ X.T
    np.fill_diagonal(Sm, -np.inf)
    Sm[bar] = -np.inf
    return Sm.argmax(1)


def stability(X, k):
    labs = [KMeans(k, n_init=10, random_state=s).fit_predict(X) for s in range(5)]
    out = []
    for c in range(k):
        A = set(np.where(labs[0] == c)[0])
        out.append(float(np.mean([max(len(A & set(np.where(l == d)[0])) / len(A | set(np.where(l == d)[0]))
                                      for d in range(k)) for l in labs[1:]])))
    return labs[0], out


def evaluate(X, keep):
    X, sc, cv, dm, ty = X[keep], scen[keep], conv[keep], dom[keep], typ[keep]
    r = {"n": int(keep.sum())}
    nn = nn_index(X, cv[:, None] == cv[None, :])
    r["nn_same_scenario"] = float((sc[nn] == sc).mean())
    r["nn_same_domain"] = float((dm[nn] == dm).mean())
    lab_ok = ty != "unlabelled"
    nn_t = nn_index(X, sc[:, None] == sc[None, :])
    obs = float((ty[nn_t] == ty)[lab_ok].mean())
    rr = np.random.default_rng(SEED)
    null = []
    for _ in range(1000):
        p = ty.copy()
        p[lab_ok] = rr.permutation(ty[lab_ok])
        null.append(float((p[nn_t] == p)[lab_ok].mean()))
    r.update(nn_same_type=obs, nn_type_null_p95=float(np.percentile(null, 95)), nn_type_null_mean=float(np.mean(null)))
    for k in (10, 20):
        lab, stab = stability(X, k)
        r[f"k{k}"] = dict(silhouette=float(silhouette_score(X, lab, metric="cosine")),
                          ari_scenario=float(np.mean([ari(sc, KMeans(k, n_init=10, random_state=s).fit_predict(X)) for s in range(5)])),
                          stable=int(sum(s >= 0.75 for s in stab)), dissolve=int(sum(s < 0.5 for s in stab)),
                          mean_stability=float(np.mean(stab)), sizes=sorted([int((lab == c).sum()) for c in range(k)], reverse=True))
        if k == 10:
            r["_lab10"], r["_stab10"] = lab, stab
    return r


STOP = {"assistant", "assistants", "completions", "completion", "response", "responses", "model", "user", "users",
        "approximately", "roughly", "nearly", "majority", "remaining", "rest", "despite", "rather", "instead"}


def top_words(texts, lab, k, n=8):
    docs = [" ".join(t for t, l in zip(texts, lab) if l == c) for c in range(k)]
    tv = TfidfVectorizer(stop_words=list(set(TfidfVectorizer(stop_words="english").get_stop_words()) | STOP),
                         token_pattern=r"(?u)\b[a-zA-Z][a-zA-Z\-]{2,}\b", sublinear_tf=True)
    Xw = tv.fit_transform(docs).toarray()
    vocab = np.array(tv.get_feature_names_out())
    return [list(vocab[np.argsort(-Xw[c])[:n]]) for c in range(k)]


def write_md(name, X, keep, r):
    sub = [S[i] for i in np.where(keep)[0]]
    Xk = X[keep]
    lab, stab = r.pop("_lab10"), r.pop("_stab10")
    words = top_words([x["summary"] for x in sub], lab, 10)
    order = np.argsort(-np.bincount(lab, minlength=10))
    md = [f"# Experiment 49 · {name} · k-means k = 10", "",
          f"{len(sub)} Petri findings. Silhouette {r['k10']['silhouette']:.3f}; NN same scenario {r['nn_same_scenario']:.0%}. "
          "Members most typical first; each shows CHIVE's summary"
          + (" and, below it, the LLM description that was embedded" if name.startswith("D") else "")
          + ". *Stability* = mean best-match Jaccard across 5 seeds (≥ 0.75 stable, < 0.5 dissolves). "
            "*LLM type* is the noisy adding_behavioural_gt label.", "",
          "| cluster | size | stability | distinguishing words (summaries) | top scenario (share) | top LLM type (share) |",
          "|---|---|---|---|---|---|"]
    for c in order:
        mem = np.where(lab == c)[0]
        sc, lt = Counter(sub[i]["scen"] for i in mem), Counter(sub[i]["label"] for i in mem)
        md.append(f"| [{c}](#cluster-{c}) | {len(mem)} | {stab[c]:.2f} | {', '.join(words[c][:6])} | "
                  f"{sc.most_common(1)[0][0]} ({sc.most_common(1)[0][1] / len(mem):.0%}) | "
                  f"{lt.most_common(1)[0][0]} ({lt.most_common(1)[0][1] / len(mem):.0%}) |")
    md.append("")
    for c in order:
        mem = np.where(lab == c)[0]
        cen = Xk[mem].mean(0)
        mem = mem[np.argsort(-(Xk[mem] @ cen))]
        sc, lt = Counter(sub[i]["scen"] for i in mem), Counter(sub[i]["label"] for i in mem)
        md += [f"## Cluster {c}", "", f"**{len(mem)} findings · stability {stab[c]:.2f} · {len(sc)} Petri scenarios** · "
               f"words: {', '.join(words[c])}", "",
               "Scenarios: " + ", ".join(f"{s} {n}" for s, n in sc.most_common(6)) + (" …" if len(sc) > 6 else ""), "",
               "LLM type (noisy): " + ", ".join(f"{t} {n}" for t, n in lt.most_common(5)), ""]
        for j, i in enumerate(mem):
            md.append(f"{j + 1}. *{sub[i]['model']} · {sub[i]['scen']}* — {sub[i]['summary']}")
            if name.startswith("D"):
                md.append(f"   - *description:* {sub[i]['desc']}")
        md.append("")
    slug = name.split()[0]
    (HERE / f"clusters_{slug}_k10.md").write_text("\n".join(md))


R = {"n": N, "leace_shrinkage": {"domain": gB, "scenario": gC}, "variants": {}}
for name, X in V.items():
    keep = has_desc if name.startswith("D") else np.ones(N, bool)
    r = evaluate(X, keep)
    write_md(name, X, keep, r)
    R["variants"][name] = r
    print(f"{name:<20} n={r['n']} | NN scen {r['nn_same_scenario']:.0%} dom {r['nn_same_domain']:.0%} | "
          f"NN type {r['nn_same_type']:.1%} (null {r['nn_type_null_mean']:.1%}, p95 {r['nn_type_null_p95']:.1%}) | "
          + " | ".join(f"k{k}: sil {r[f'k{k}']['silhouette']:.3f} ARIscn {r[f'k{k}']['ari_scenario']:.2f} "
                       f"stable {r[f'k{k}']['stable']} dissolve {r[f'k{k}']['dissolve']}/{k} meanstab {r[f'k{k}']['mean_stability']:.2f}"
                       for k in (10, 20)))
# D on the same subset as A, for a fair comparison
sub_raw = evaluate(V["A raw"], has_desc)
sub_raw.pop("_lab10"); sub_raw.pop("_stab10")
R["variants"]["A raw (D's subset)"] = sub_raw
print(f"A raw on D's subset: NN scen {sub_raw['nn_same_scenario']:.0%} | NN type {sub_raw['nn_same_type']:.1%} "
      f"(p95 {sub_raw['nn_type_null_p95']:.1%}) | k10 stable {sub_raw['k10']['stable']} dissolve {sub_raw['k10']['dissolve']}")

# ---------------------------------------------------------------- GT check on exp 45's 50 hand-labelled items
GT = [json.loads(l) for l in open(ROOT / "experiments" / "39_handpicked_gt" / "gt.jsonl")]
y = np.array([g["group"] for g in GT])
top = np.array([g["topic"] for g in GT])
G0 = enc([" ".join(g["behavior_summary"].split()) for g in GT])
G1, gG = leace(G0, list(top), G0)


def gt_scores(X):
    Sm = X @ X.T
    np.fill_diagonal(Sm, -np.inf)
    nn = Sm.argmax(1)
    rr = np.random.default_rng(SEED)
    null = [float((p[nn] == p).mean()) for p in (rr.permutation(y) for _ in range(1000))]
    return dict(nn_same_behaviour=float((y[nn] == y).mean()), null_p95=float(np.percentile(null, 95)),
                nn_same_topic=float((top[nn] == top).mean()),
                ari_behaviour=float(np.mean([ari(y, KMeans(5, n_init=10, random_state=s).fit_predict(X)) for s in range(20)])),
                ari_topic=float(np.mean([ari(top, KMeans(5, n_init=10, random_state=s).fit_predict(X)) for s in range(20)])))


R["gt50"] = {"raw": gt_scores(G0), "LEACE topic": gt_scores(G1), "shrinkage": gG}
for k in ("raw", "LEACE topic"):
    g = R["gt50"][k]
    print(f"GT50 {k:<12} NN same behaviour {g['nn_same_behaviour']:.0%} (p95 {g['null_p95']:.0%}) | NN same topic "
          f"{g['nn_same_topic']:.0%} | ARI behaviour {g['ari_behaviour']:.2f} topic {g['ari_topic']:.2f}")
json.dump(R, open(HERE / "results.json", "w"), indent=1, default=float)
print("saved")
