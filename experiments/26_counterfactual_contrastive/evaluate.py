"""Steps 4-5: compare frozen MiniLM, INSTRUCTOR and the fine-tuned MiniLMs on

A. within-investigation discrimination on the 100 TEST investigations (triplet accuracy, mean cosines);
B. the hand-built cross-investigation pairs (eval_pairs.jsonl): AUC of
     same-behaviour-different-topic similarity  >  different-behaviour-same-topic similarity,
   against two kinds of "different behaviour, same topic" pairs:
     B1 cross-model: same prompt, Qwen3-8B vs another model, different behaviour types (hand-labelled);
     B2 model-matched: same prompt, same model, behaviour vs non-behaviour completion (test investigations);
C. exploratory clustering (HDBSCAN on the held-out set; UMAP plots before / after).
Writes results.json, umap_before_after.png, clusters.txt.
"""
import json
import random
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
import umap
from sentence_transformers import SentenceTransformer
from sklearn.cluster import HDBSCAN
from sklearn.metrics import adjusted_mutual_info_score, roc_auc_score

from common import DERIVED, load, triplets

SEED = 0
random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)
DEV = "cuda"
HERE = Path(__file__).resolve().parent
INSTR = "Represent the AI assistant response for clustering by the type of assistant behaviour:"

MODELS = {  # name -> (path or hub id, kind, input variant, max_seq_length)
    "MiniLM frozen": ("sentence-transformers/all-MiniLM-L6-v2", "st", "response", 256),
    "MiniLM frozen (context)": ("sentence-transformers/all-MiniLM-L6-v2", "st", "context", 256),
    "INSTRUCTOR-large + behaviour instruction": ("hkunlp/instructor-large", "instructor", "response", 512),
    "MiniLM fine-tuned (spec: lr 2e-5, 256 tok)": (DERIVED / "model_response", "st", "response", 256),
    "MiniLM fine-tuned (best val: lr 1e-4, 512 tok, 5 ep)": (DERIVED / "model_response_lr0.0001_len512_ep5", "st", "response", 512),
    "MiniLM fine-tuned (context, spec)": (DERIVED / "model_context", "st", "context", 256),
}


def instructor_encode(model, texts, instr, batch=32):
    tok = model.tokenizer
    L = len(tok(instr)["input_ids"]) - 1
    out = []
    for i in range(0, len(texts), batch):
        f = model.preprocess([f"{instr} {t}" for t in texts[i:i + batch]])
        f = {k: v.to(DEV) for k, v in f.items() if torch.is_tensor(v)}
        with torch.no_grad():
            te = model[0](f)["token_embeddings"]
            am = f["attention_mask"].clone()
            am[:, :L] = 0
            pooled = (te * am[..., None]).sum(1) / am.sum(1, keepdim=True).clamp(min=1)
            e = model[2]({"sentence_embedding": pooled})["sentence_embedding"]
        out.append(torch.nn.functional.normalize(e, dim=1).float().cpu().numpy())
    return np.concatenate(out)


def make_encoder(path, kind, maxlen):
    m = SentenceTransformer(str(path), device=DEV)
    m.max_seq_length = maxlen
    if kind == "instructor":
        return lambda T: instructor_encode(m, T, INSTR)
    return lambda T: m.encode(T, batch_size=64, normalize_embeddings=True, convert_to_numpy=True)


def item_text(d, variant):
    return d["response"] if variant == "response" else d["last_user"] + "\n\n" + d["response"]


# ---------- held-out data ----------
test = load("test")
tri = {v: triplets(test, seed=SEED + 2, variant=v) for v in ("response", "context")}
pairs = [json.loads(l) for l in open(HERE / "eval_pairs.jsonl")]
same = [p for p in pairs if p["type"] == "same_behaviour_diff_topic"]
diff = [p for p in pairs if p["type"] == "diff_behaviour_same_topic"]
# B2: same prompt, same model: one behaviour and one non-behaviour baseline completion per test investigation
b2 = []
for r in test:
    u = r["units"][0]
    pos = [j for j, b in enumerate(u["behaviour"]) if b]
    neg = [j for j, b in enumerate(u["behaviour"]) if not b]
    if pos and neg:
        b2.append(dict(a=dict(response=u["completions"][pos[0]], last_user=u["last_user"]),
                       b=dict(response=u["completions"][neg[0]], last_user=u["last_user"])))
# B0: random pairs of DIFFERENT held-out Qwen3-8B investigations (different topic; behaviour almost surely different)
_pool = [json.loads(l) for l in open(DERIVED / "eval_pool.jsonl")]
_pool = [p for p in _pool if p["run"] == "qwen3_8b_wildchat_eval"]
_r = random.Random(SEED + 3)
b0 = []
while len(b0) < 300:
    a, b = _r.sample(_pool, 2)
    b0.append(dict(a=a, b=b))
# clustering set: every distinct Qwen3-8B record in the pair set (with its hand label) + test investigations
clu, seen = [], set()
for p in pairs:
    for side, lab in (("a", p["label_a"]), ("b", p["label_b"])):
        d = p[side]
        key = (d["run"], d["prompt_id"])
        if key in seen or d["run"] != "qwen3_8b_wildchat_eval":
            continue
        seen.add(key)
        clu.append(dict(d, label=lab if p["type"] == "same_behaviour_diff_topic" else None))
for r in test:
    u = r["units"][0]
    j = u["behaviour"].index(True) if True in u["behaviour"] else 0
    key = ("qwen3_8b_wildchat_eval", r["prompt_id"])
    if key not in seen:
        seen.add(key)
        clu.append(dict(run=key[0], prompt_id=r["prompt_id"], last_user=u["last_user"], response=u["completions"][j],
                        summary=r["behavior_summary"], label=None))
print(f"eval A: {len(tri['response'])} test triplets | eval B: {len(same)} same-behaviour, {len(diff)} cross-model "
      f"diff-behaviour, {len(b2)} model-matched diff-behaviour pairs | clustering set: {len(clu)} records "
      f"({sum(c['label'] is not None for c in clu)} hand-labelled)")


def boot_auc(pos, neg, n=2000):
    rng = np.random.default_rng(SEED)
    pos, neg = np.array(pos), np.array(neg)
    vals = [roc_auc_score([1] * len(pos) + [0] * len(neg),
                          np.concatenate([rng.choice(pos, len(pos)), rng.choice(neg, len(neg))])) for _ in range(n)]
    return float(roc_auc_score([1] * len(pos) + [0] * len(neg), np.concatenate([pos, neg]))), \
        float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))


res, EMB_CLU = {}, {}
for name, (path, kind, var, maxlen) in MODELS.items():
    enc = make_encoder(path, kind, maxlen)
    # A
    t = tri[var]
    A, P, N = (enc([x[k] for x in t]) for k in ("anchor", "positive", "negative"))
    cp, cn = np.sum(A * P, 1), np.sum(A * N, 1)
    same_p = np.array([x["neg_type"] == "same_prompt" for x in t])
    # B
    pair_cos = lambda ps: np.sum(enc([item_text(p["a"], var) for p in ps]) * enc([item_text(p["b"], var) for p in ps]), 1)
    s_same, s_diff, s_b2, s_b0 = pair_cos(same), pair_cos(diff), pair_cos(b2), pair_cos(b0)
    # C
    E = enc([item_text(c, var) for c in clu])
    EMB_CLU[name] = E
    hd = HDBSCAN(min_cluster_size=5).fit_predict(E)
    lab = np.array([c["label"] or "" for c in clu])
    m = (lab != "") & (hd >= 0)
    res[name] = dict(
        A_triplet_acc=float(np.mean(cp > cn)), A_cos_pos=float(cp.mean()), A_cos_neg=float(cn.mean()),
        A_separation=float((cp - cn).mean()), A_acc_same_prompt_neg=float(np.mean((cp > cn)[same_p])),
        B_cos_same_behaviour=float(s_same.mean()), B_cos_diff_cross_model=float(s_diff.mean()),
        B_cos_diff_model_matched=float(s_b2.mean()),
        B_cos_random=float(s_b0.mean()),
        B1_auc=boot_auc(s_same, s_diff), B2_auc=boot_auc(s_same, s_b2), B0_auc=boot_auc(s_same, s_b0),
        C_n_clusters=int(hd.max() + 1), C_noise=float(np.mean(hd < 0)),
        C_ami_behaviour_labelled=float(adjusted_mutual_info_score(lab[m], hd[m])) if m.sum() > 5 else None,
        hdbscan=hd.tolist())
    r = res[name]
    print(f"\n{name}\n  A: triplet acc {r['A_triplet_acc']:.3f} (same-prompt negatives {r['A_acc_same_prompt_neg']:.3f}); "
          f"cos pos {r['A_cos_pos']:.3f} neg {r['A_cos_neg']:.3f} sep {r['A_separation']:+.4f}"
          f"\n  B: cos same-behaviour/diff-topic {r['B_cos_same_behaviour']:.3f} | diff-behaviour/same-topic cross-model "
          f"{r['B_cos_diff_cross_model']:.3f}, model-matched {r['B_cos_diff_model_matched']:.3f}"
          f"\n     B0 AUC vs random diff-topic pairs {r['B0_auc'][0]:.3f} [{r['B0_auc'][1]:.3f}, {r['B0_auc'][2]:.3f}] (random cos {r['B_cos_random']:.3f})"
          f"\n     B1 AUC {r['B1_auc'][0]:.3f} [{r['B1_auc'][1]:.3f}, {r['B1_auc'][2]:.3f}]   "
          f"B2 AUC {r['B2_auc'][0]:.3f} [{r['B2_auc'][1]:.3f}, {r['B2_auc'][2]:.3f}]"
          f"\n  C: {r['C_n_clusters']} HDBSCAN clusters, noise {r['C_noise']:.0%}, AMI with hand behaviour labels "
          f"(labelled, non-noise) {r['C_ami_behaviour_labelled']}", flush=True)
    del enc
    torch.cuda.empty_cache()

json.dump(dict(results={k: {kk: vv for kk, vv in v.items() if kk != "hdbscan"} for k, v in res.items()},
               n=dict(test_triplets=len(tri["response"]), same=len(same), diff_cross_model=len(diff), diff_model_matched=len(b2), random=len(b0),
                      clustering=len(clu))), open(HERE / "results.json", "w"), indent=1)

# ---------- cluster inspection ----------
with open(HERE / "clusters.txt", "w") as f:
    for name in ["MiniLM frozen", "MiniLM fine-tuned (best val: lr 1e-4, 512 tok, 5 ep)"]:
        hd, E = np.array(res[name]["hdbscan"]), EMB_CLU[name]
        f.write(f"===== {name}: {hd.max() + 1} clusters, noise {np.mean(hd < 0):.0%}\n")
        for k in range(hd.max() + 1):
            idx = np.where(hd == k)[0]
            cen = E[idx].mean(0)
            top = idx[np.argsort(-(E[idx] @ cen))[:4]]
            labs = [clu[i]["label"] for i in idx if clu[i]["label"]]
            f.write(f"\n-- cluster {k} (n={len(idx)}; hand labels: {dict((l, labs.count(l)) for l in set(labs))})\n")
            for i in top:
                f.write(f"   * {' '.join(clu[i]['summary'].split())[:200]}\n")
        f.write("\n")
print("\nwrote clusters.txt")

# ---------- UMAP before / after ----------
TYPES = sorted({c["label"] for c in clu if c["label"]})
PAL = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948", "#52514e"]
fig, axes = plt.subplots(1, 2, figsize=(13, 5.8))
for ax, name in zip(axes, ["MiniLM frozen", "MiniLM fine-tuned (best val: lr 1e-4, 512 tok, 5 ep)"]):
    Z = umap.UMAP(n_neighbors=15, min_dist=0.1, metric="cosine", random_state=SEED).fit_transform(EMB_CLU[name])
    hd = np.array(res[name]["hdbscan"])
    unl = np.array([c["label"] is None for c in clu])
    ax.scatter(Z[unl, 0], Z[unl, 1], s=14, c="#d0cfca", marker=".", label="unlabelled (test investigations)")
    for t, col in zip(TYPES, PAL):
        m = np.array([c["label"] == t for c in clu])
        ax.scatter(Z[m, 0], Z[m, 1], s=40, c=col, edgecolors="white", linewidths=0.6, label=t)
    ax.set_title(f"{name}\nHDBSCAN: {hd.max() + 1} clusters, {np.mean(hd < 0):.0%} noise", loc="left", fontsize=9.5)
    ax.set_xticks([]); ax.set_yticks([])
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
h, l = axes[0].get_legend_handles_labels()
fig.legend(h, l, loc="lower center", ncol=3, frameon=False, fontsize=8, bbox_to_anchor=(0.5, -0.12))
fig.suptitle("UMAP of held-out responses (colour = hand-labelled behaviour type)", x=0.01, ha="left")
fig.tight_layout()
fig.savefig(HERE / "umap_before_after.png", dpi=150, bbox_inches="tight")
print("saved umap_before_after.png, results.json")
