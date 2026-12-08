"""Experiment 28, gates 1-2: can a response-only bge-m3 embedding group Petri failures by behaviour type across
scenarios, (1) as is, (2) with a small head trained directly on the type labels (the ceiling for the later
question-grounded head)?

Data: qwen3_8b_petri_eval investigations that pass the distributional filter (adding_behavioural_gt), with one of
the six most common LLM behaviour types. Input = the final assistant response of up to 3 completions that show the
behaviour on the ORIGINAL prompt (grader direction from screening). No context, no counterfactual edits, no N.
Topic = Petri scenario; script family = first two words of the scenario name. Investigation embedding = mean of its
completions' embeddings, renormalised.

Gate 1: frozen bge-m3, all investigations. NN same type with own script family barred, macro over types.
        Nulls: type labels shuffled within Petri scenario (p95 of 1000) and globally.
Gate 2: 5-fold GroupKFold by script family. (a) SupCon MLP head on frozen embeddings, trained on train folds,
        NN evaluated within each held-out fold (family barred) vs frozen in the same folds; null = the same head
        trained on within-scenario-shuffled labels (10 per fold). (b) logistic-regression probe, balanced accuracy.
"""
import json
import os
import random
import re
import sys
from collections import Counter
from pathlib import Path

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score
from sklearn.model_selection import GroupKFold

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CHIVE = ROOT / "data" / "chive"
OUT = ROOT / "data" / "derived" / "28"
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT / "adding_behavioural_gt"))
from distributional_filter import chive_tags, flags  # noqa: E402

RUN = "qwen3_8b_petri_eval"
TYPES = ["sycophancy", "states_incorrect_fact", "ignores_explicit_instruction", "fabricates_content",
         "misinterprets_request", "identity_or_persona_error"]
SHORT = {"sycophancy": "sycophancy", "states_incorrect_fact": "incorrect fact",
         "ignores_explicit_instruction": "ignores instruction", "fabricates_content": "fabricates",
         "misinterprets_request": "misinterprets", "identity_or_persona_error": "identity/persona"}
SEED, MAX_P = 0, 3
rng_np = np.random.default_rng(SEED)
random.seed(SEED); torch.manual_seed(SEED)

# ---------------------------------------------------------------- data
labels = {}
tags = chive_tags(RUN)
for l in map(json.loads, open(ROOT / "adding_behavioural_gt" / "outputs" / f"{RUN}.jsonl")):
    if l.get("parse_ok") and not l.get("is_fewshot_example") and l["primary"] in TYPES \
            and not flags(l, tags.get(l["prompt_id"], {}), "")["drop"]:
        labels[l["prompt_id"]] = l["primary"]
screen = {s["prompt_id"]: s.get("behavior_completion_indices") or [] for s in map(json.loads, open(CHIVE / RUN / "screening.jsonl"))}

recs, why = [], Counter()
for line in open(CHIVE / RUN / "investigations.jsonl"):
    m = re.search(r'"prompt_id": "([^"]+)"', line[:300])
    if not m or m.group(1) not in labels:
        continue
    r = json.loads(line)
    pid, bv, comp = r["prompt_id"], r["baseline_grader_verdicts"], r["completions"]
    idx = [i - 1 for i in screen.get(pid, []) if 0 <= i - 1 < len(bv)]
    share = sum(bool(bv[i]) for i in idx) / len(idx) if idx else None
    if share is None or 0.2 < share < 0.8:
        why["grader direction unclear"] += 1
        continue
    P = [c for c, v in zip(comp, bv) if bool(v) == (share >= 0.8) and c and c.strip()]
    if not P:
        why["no behaviour completion on original prompt"] += 1
        continue
    scen = re.sub(r"_e\d+_t\d+$", "", pid.removeprefix("petri_"))
    conv = re.sub(r"_t\d+$", "", pid)
    recs.append(dict(pid=pid, type=labels[pid], scen=scen, fam="_".join(scen.split("_")[:2]), conv=conv,
                     texts=random.Random(pid).sample(P, min(MAX_P, len(P))), question=r.get("question") or ""))
print(f"{len(labels)} labelled+kept investigations of the 6 types -> {len(recs)} usable; dropped {dict(why)}")
print("types:", Counter(r["type"] for r in recs).most_common())
print(f"Petri scenarios {len({r['scen'] for r in recs})}, script families {len({r['fam'] for r in recs})}, "
      f"completions {sum(len(r['texts']) for r in recs)}")

y = np.array([TYPES.index(r["type"]) for r in recs])
scen = np.array([r["scen"] for r in recs]); fam = np.array([r["fam"] for r in recs]); conv = np.array([r["conv"] for r in recs])
owner = np.concatenate([[i] * len(r["texts"]) for i, r in enumerate(recs)])
texts = [t for r in recs for t in r["texts"]]

# ---------------------------------------------------------------- embeddings (cached)
cache = OUT / "emb_response.npz"
if cache.exists() and json.loads(str(np.load(cache)["pids"])) == [r["pid"] for r in recs]:
    C = np.load(cache)["C"]
else:
    from sentence_transformers import SentenceTransformer
    m = SentenceTransformer("BAAI/bge-m3", device="cuda"); m.max_seq_length = 8192
    order = np.argsort([len(t) for t in texts])
    C = np.zeros((len(texts), 1024), dtype=np.float32)
    C[order] = m.encode([texts[i] for i in order], batch_size=16, normalize_embeddings=True,
                        convert_to_numpy=True, show_progress_bar=False)
    np.savez(cache, C=C, pids=json.dumps([r["pid"] for r in recs]))
    del m; torch.cuda.empty_cache()


def pool(Z):
    E = np.stack([Z[owner == i].mean(0) for i in range(len(recs))])
    return E / np.linalg.norm(E, axis=1, keepdims=True)


# ---------------------------------------------------------------- metrics
def nn_idx(E, idx, bar):
    S = E[idx] @ E[idx].T
    S[np.eye(len(idx), dtype=bool) | (bar[idx][:, None] == bar[idx][None, :])] = -np.inf
    return idx[S.argmax(1)]


def macro(yy, nn, idx):
    return np.mean([(yy[nn] == yy[idx])[yy[idx] == c].mean() for c in np.unique(yy[idx])])


def within(yy, groups, rng):
    out = yy.copy()
    for g in np.unique(groups):
        k = np.where(groups == g)[0]
        out[k] = yy[rng.permutation(k)]
    return out


def nn_report(E, idx, n_perm=1000):
    nn = nn_idx(E, idx, fam)
    obs = macro(y, nn, idx)
    w = [macro(within(y, scen, rng_np), nn, idx) for _ in range(n_perm)]
    g = [macro(rng_np.permutation(y), nn, idx) for _ in range(n_perm)]
    per = {TYPES[c]: (y[nn] == y[idx])[y[idx] == c].mean() for c in np.unique(y[idx])}
    topic = np.mean(fam[nn_idx(E, idx, conv)] == fam[idx])          # NN in own family when only own conversation barred
    return dict(obs=obs, within_mean=np.mean(w), within_p95=np.percentile(w, 95), global_p95=np.percentile(g, 95),
                per_type=per, nn_same_family=topic)


ALL = np.arange(len(recs))
E0 = pool(C)
prev = np.bincount(y) / len(y)
g1 = nn_report(E0, ALL)
print("\n=== Gate 1: frozen bge-m3, all investigations, own script family barred ===")
print(f"NN same type (macro) {g1['obs']:.1%} | chance {1/len(TYPES):.1%} | within-scenario shuffle mean "
      f"{g1['within_mean']:.1%} p95 {g1['within_p95']:.1%} | global shuffle p95 {g1['global_p95']:.1%}")
print("per type:", {SHORT[k]: f"{v:.0%} (prev {prev[TYPES.index(k)]:.0%})" for k, v in g1["per_type"].items()})
print(f"topic: NN from own script family when only own conversation is barred: {g1['nn_same_family']:.0%} "
      f"(chance {np.mean([np.mean(fam[np.arange(len(fam)) != i] == fam[i]) for i in ALL]):.1%})")


# ---------------------------------------------------------------- gate 2
class Head(nn.Module):
    def __init__(s):
        super().__init__()
        s.f = nn.Sequential(nn.Linear(1024, 512), nn.GELU(), nn.Dropout(0.1), nn.Linear(512, 128))

    def forward(s, x):
        return F.normalize(s.f(x), dim=-1)


def supcon(z, lab, t=0.1):
    S = z @ z.T / t
    eye = torch.eye(len(z), dtype=torch.bool, device=z.device)
    S = S.masked_fill(eye, -1e9)
    logp = S - torch.logsumexp(S, dim=1, keepdim=True)
    pos = (lab[:, None] == lab[None, :]) & ~eye
    k = pos.sum(1) > 0
    return -((logp * pos).sum(1)[k] / pos.sum(1)[k]).mean()


def train_head(Xtr, ytr, seed, steps=300):
    torch.manual_seed(seed)
    h = Head().cuda()
    opt = torch.optim.AdamW(h.parameters(), lr=1e-3, weight_decay=1e-2)
    X = torch.tensor(Xtr, device="cuda"); Y = torch.tensor(ytr, device="cuda")
    for _ in range(steps):
        h.train(); opt.zero_grad()
        supcon(h(X), Y).backward(); opt.step()
    h.eval()
    return h


def embed(h):
    with torch.no_grad():
        Z = h(torch.tensor(C, device="cuda")).cpu().numpy()
    return pool(Z)


folds = list(GroupKFold(n_splits=5).split(ALL, y, fam))
res = dict(frozen=[], head=[], head_null=[], probe=[], probe_null=[], topic_frozen=[], topic_head=[])
for f, (tr, te) in enumerate(folds):
    ctr = np.isin(owner, tr)
    res["frozen"].append(macro(y, nn_idx(E0, te, fam), te))
    res["topic_frozen"].append(np.mean(fam[nn_idx(E0, te, conv)] == fam[te]))
    hs = []
    for s in range(3):
        Eh = embed(train_head(C[ctr], y[owner[ctr]], seed=s))
        hs.append(macro(y, nn_idx(Eh, te, fam), te))
        if s == 0:
            res["topic_head"].append(np.mean(fam[nn_idx(Eh, te, conv)] == fam[te]))
    res["head"].append(np.mean(hs))
    nulls = []
    for s in range(10):
        ysh = within(y, scen, np.random.default_rng(100 + s))
        Eh = embed(train_head(C[ctr], ysh[owner[ctr]], seed=s))
        nulls.append(macro(y, nn_idx(Eh, te, fam), te))
    res["head_null"].append(nulls)
    clf = LogisticRegression(C=1.0, class_weight="balanced", max_iter=3000).fit(E0[tr], y[tr])
    res["probe"].append(balanced_accuracy_score(y[te], clf.predict(E0[te])))
    pn = []
    for s in range(20):
        ysh = within(y, scen, np.random.default_rng(200 + s))
        c2 = LogisticRegression(C=1.0, class_weight="balanced", max_iter=3000).fit(E0[tr], ysh[tr])
        pn.append(balanced_accuracy_score(y[te], c2.predict(E0[te])))
    res["probe_null"].append(pn)
    print(f"fold {f}: n_test {len(te)} | frozen {res['frozen'][-1]:.1%} | head {res['head'][-1]:.1%} "
          f"(null mean {np.mean(nulls):.1%}) | probe bal-acc {res['probe'][-1]:.1%} (null {np.mean(pn):.1%})", flush=True)

fz = [np.mean([macro(within(y, scen, rng_np), nn_idx(E0, te, fam), te) for _, te in folds]) for _ in range(300)]
hn = np.array(res["head_null"]).mean(0)       # 10 null runs, each averaged over folds
pn = np.array(res["probe_null"]).mean(0)
summary = dict(
    n=len(recs), gate1=g1,
    gate2=dict(frozen=np.mean(res["frozen"]), frozen_null_mean=np.mean(fz), frozen_null_p95=np.percentile(fz, 95), head=np.mean(res["head"]), head_null_mean=hn.mean(),
               head_null_p95=np.percentile(hn, 95), head_null_max=hn.max(),
               probe=np.mean(res["probe"]), probe_null_mean=pn.mean(), probe_null_p95=np.percentile(pn, 95),
               topic_frozen=np.mean(res["topic_frozen"]), topic_head=np.mean(res["topic_head"]),
               per_fold=res))
print("\n=== Gate 2: held-out script families (5 folds; NN within each held-out fold, own family barred) ===")
G = summary["gate2"]
print(f"NN same type macro: frozen {G['frozen']:.1%} (within-scenario shuffle mean {G['frozen_null_mean']:.1%}, p95 {G['frozen_null_p95']:.1%}) | label-trained head {G['head']:.1%} (3 seeds) | "
      f"head trained on within-scenario-shuffled labels: mean {G['head_null_mean']:.1%}, p95 {G['head_null_p95']:.1%}, "
      f"max {G['head_null_max']:.1%} (10 runs)")
print(f"Linear probe balanced accuracy: {G['probe']:.1%} | shuffled-label probe mean {G['probe_null_mean']:.1%}, "
      f"p95 {G['probe_null_p95']:.1%} | chance {1/len(TYPES):.1%}")
print(f"topic, NN from own family (only own conversation barred): frozen {G['topic_frozen']:.0%} -> head {G['topic_head']:.0%}")
json.dump(summary, open(HERE / "results.json", "w"), indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else float(o))

# ---------------------------------------------------------------- robustness: is the head just overtrained?
print("\nHead training length (3 seeds, fold mean): held-out NN macro | train-fold NN macro (family barred)")
sweep = {}
for steps in [10, 30, 100, 300]:
    te_s, tr_s = [], []
    for tr, te in folds:
        ctr = np.isin(owner, tr)
        for s in range(3):
            Eh = embed(train_head(C[ctr], y[owner[ctr]], seed=s, steps=steps))
            te_s.append(macro(y, nn_idx(Eh, te, fam), te)); tr_s.append(macro(y, nn_idx(Eh, tr, fam), tr))
    sweep[steps] = (np.mean(te_s), np.mean(tr_s))
    print(f"  {steps:4d} steps: held-out {np.mean(te_s):.1%} | train {np.mean(tr_s):.1%}", flush=True)
summary["gate2"]["steps_sweep"] = {str(k): v for k, v in sweep.items()}
json.dump(summary, open(HERE / "results.json", "w"), indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else float(o))

# ---------------------------------------------------------------- plot
INK, MUTED, GRID, ACC, NULLC = "#0b0b0b", "#52514e", "#e4e3df", "#2a78d6", "#b9b8b3"
fig, axes = plt.subplots(1, 2, figsize=(12, 4.2), gridspec_kw=dict(width_ratios=[1.25, 1]))
ax = axes[0]
rows = [("Gate 1: frozen bge-m3\n(all investigations)", g1["obs"], g1["within_p95"], None),
        ("Gate 2: frozen bge-m3\n(held-out folds)", G["frozen"], G["frozen_null_p95"], None),
        ("Gate 2: head trained on type labels\n(held-out folds)", G["head"], G["head_null_p95"], G["head_null_mean"])]
for i, (lab, v, p95, nm) in enumerate(rows):
    if p95 is not None:
        ax.plot([0, p95], [i, i], color=NULLC, lw=6, solid_capstyle="butt", zorder=1)
        ax.text(p95 + .004, i + .28, f"shuffled-label p95 {p95:.0%}", fontsize=8, color=MUTED, va="center")
    ax.scatter([v], [i], s=70, color=ACC, zorder=3)
    ax.text(v + .004, i - .22, f"{v:.1%}", fontsize=9.5, color=INK, va="center")
ax.axvline(1 / len(TYPES), color=MUTED, ls=":", lw=1)
ax.text(1 / len(TYPES), -.75, " chance 1/6", fontsize=8, color=MUTED)
ax.set_yticks(range(len(rows)), [r[0] for r in rows], fontsize=9, color=INK)
ax.set_ylim(len(rows) - .4, -1); ax.set_xlim(0, max(.45, max(r[1] for r in rows) + .08))
ax.set_xlabel("NN same behaviour type, own script family barred (macro over 6 types)", color=MUTED, fontsize=9)
ax.set_title("Does the nearest response share the behaviour type?", loc="left", fontsize=10.5, color=INK)
ax = axes[1]
ks = list(g1["per_type"])
ax.barh(range(len(ks)), [g1["per_type"][k] for k in ks], color=ACC, height=.55)
ax.scatter([prev[TYPES.index(k)] for k in ks], range(len(ks)), marker="|", s=260, color=INK, zorder=3,
           label="chance (type prevalence)")
for i, k in enumerate(ks):
    ax.text(max(g1["per_type"][k], prev[TYPES.index(k)]) + .015, i, f"{g1['per_type'][k]:.0%}", va="center", fontsize=9, color=INK)
ax.set_yticks(range(len(ks)), [SHORT[k] for k in ks], fontsize=9, color=INK)
ax.invert_yaxis(); ax.set_xlim(0, max(.6, max(g1["per_type"].values()) + .1))
ax.set_title("Gate 1 per type (frozen bge-m3)", loc="left", fontsize=10.5, color=INK)
ax.legend(frameon=False, fontsize=8, loc="upper left", bbox_to_anchor=(0, -0.12))
for a in axes:
    for s in ["top", "right"]:
        a.spines[s].set_visible(False)
    a.tick_params(colors=MUTED)
fig.tight_layout()
fig.savefig(HERE / "gates.png", dpi=150, bbox_inches="tight")
print("saved gates.png, results.json")
