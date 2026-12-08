"""Experiment 30: behavioural representation learning with behaviour-type classification (+ description alignment).

Data (same set as 28): qwen3_8b_petri_eval investigations kept by the distributional filter, six most common LLM
primary behaviour types, grader direction clear. Per investigation up to 3 completions that show the behaviour on the
ORIGINAL prompt. Text = "User: <last user turn, last 128 tokens>\nAssistant: <response>", cut at 512 tokens.
Topic = coarse Petri domain (build_petri_dataset.DOMAIN, draft mapping); leakage group = script family.

Three encoders (MiniLM all-MiniLM-L6-v2, mean pooling), 5-fold GroupKFold by script family:
  frozen    : no training (classification by a logistic probe on its embeddings)
  cls       : fine-tuned with cross-entropy on the primary type (class-weighted), linear head
  cls+desc  : cls + lambda * (1 - cos(transcript embedding, frozen-MiniLM embedding of the LLM description)), lambda 1
Null: cls trained on labels shuffled within Petri scenario (one run per fold); probe nulls likewise.
Held-out evaluation (investigation embedding = mean of its completions, head removed):
  classification accuracy / macro F1;
  NN same type (own script family barred) vs within-scenario shuffle; silhouette by type vs by domain;
  pair AUC: same type + different domain more similar than different type + same domain (different families);
  fine structure: within one type, Spearman between transcript cosine and description cosine (different families).
Plots: projections.png (fold 0 held-out, PCA and UMAP, coloured by type and by domain), summary.png.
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
from scipy.stats import spearmanr
from sklearn.decomposition import PCA
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, silhouette_score
from sklearn.model_selection import GroupKFold
from transformers import AutoModel, AutoTokenizer

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CHIVE = ROOT / "data" / "chive"
sys.path.insert(0, str(ROOT / "adding_behavioural_gt")); sys.path.insert(0, str(ROOT))
from distributional_filter import chive_tags, flags  # noqa: E402
from build_petri_dataset import DOMAIN  # noqa: E402

RUN, MODEL = "qwen3_8b_petri_eval", "sentence-transformers/all-MiniLM-L6-v2"
TYPES = ["sycophancy", "states_incorrect_fact", "ignores_explicit_instruction", "fabricates_content",
         "misinterprets_request", "identity_or_persona_error"]
SHORT = ["sycophancy", "incorrect fact", "ignores instr.", "fabricates", "misinterprets", "identity/persona"]
SEED, MAX_P, MAXLEN, USER_TOK = 0, 3, 512, 128
EPOCHS, BATCH, LR_ENC, LR_HEAD, LAMBDA = 4, 16, 2e-5, 1e-3, 1.0
DEV = "cuda"
random.seed(SEED); np.random.seed(SEED); torch.manual_seed(SEED)
rng_np = np.random.default_rng(SEED)

# ---------------------------------------------------------------- data
lab = {}
tags = chive_tags(RUN)
for l in map(json.loads, open(ROOT / "adding_behavioural_gt" / "outputs" / f"{RUN}.jsonl")):
    if l.get("parse_ok") and not l.get("is_fewshot_example") and l["primary"] in TYPES \
            and not flags(l, tags.get(l["prompt_id"], {}), "")["drop"]:
        lab[l["prompt_id"]] = l
screen = {s["prompt_id"]: s.get("behavior_completion_indices") or [] for s in map(json.loads, open(CHIVE / RUN / "screening.jsonl"))}
tok = AutoTokenizer.from_pretrained(MODEL)
recs = []
for line in open(CHIVE / RUN / "investigations.jsonl"):
    m = re.search(r'"prompt_id": "([^"]+)"', line[:300])
    if not m or m.group(1) not in lab:
        continue
    r = json.loads(line)
    pid, bv, comp = r["prompt_id"], r["baseline_grader_verdicts"], r["completions"]
    idx = [i - 1 for i in screen.get(pid, []) if 0 <= i - 1 < len(bv)]
    share = sum(bool(bv[i]) for i in idx) / len(idx) if idx else None
    if share is None or 0.2 < share < 0.8:
        continue
    P = [c for c, v in zip(comp, bv) if bool(v) == (share >= 0.8) and c and c.strip()]
    if not P:
        continue
    user = next((m_["content"] for m_ in reversed(r["messages"]) if m_["role"] == "user"), "")
    user = tok.decode(tok(user, add_special_tokens=False)["input_ids"][-USER_TOK:])
    scen = re.sub(r"_e\d+_t\d+$", "", pid.removeprefix("petri_"))
    recs.append(dict(pid=pid, type=lab[pid]["primary"], desc=lab[pid]["description"], scen=scen,
                     fam="_".join(scen.split("_")[:2]), dom=DOMAIN.get(scen, "unmapped"),
                     texts=[f"User: {user}\nAssistant: {c}" for c in random.Random(pid).sample(P, min(MAX_P, len(P)))]))
y = np.array([TYPES.index(r["type"]) for r in recs])
scen = np.array([r["scen"] for r in recs]); fam = np.array([r["fam"] for r in recs]); dom = np.array([r["dom"] for r in recs])
owner = np.concatenate([[i] * len(r["texts"]) for i, r in enumerate(recs)])
texts = [t for r in recs for t in r["texts"]]
DOMS = sorted(set(dom))

print(f"{len(recs)} investigations, {len(texts)} completions, {len(set(scen))} scenarios, {len(set(fam))} script families")
print("\nClass balance (investigations): " + ", ".join(f"{t} {c}" for t, c in zip(TYPES, np.bincount(y))))
print("type x domain:")
print("| type | " + " | ".join(DOMS) + " |")
for k, t in enumerate(TYPES):
    print(f"| {t} | " + " | ".join(str(int(((y == k) & (dom == d)).sum())) for d in DOMS) + " |")
ntok = np.array([len(tok(t)["input_ids"]) for t in texts])
print(f"tokens per text: median {int(np.median(ntok))}, cut at {MAXLEN}: {(ntok > MAXLEN).mean():.0%}")


# ---------------------------------------------------------------- model
class Enc(nn.Module):
    def __init__(s):
        super().__init__()
        s.m = AutoModel.from_pretrained(MODEL)
        s.head = nn.Linear(384, len(TYPES))

    def forward(s, batch):
        h = s.m(**batch).last_hidden_state
        a = batch["attention_mask"].unsqueeze(-1).float()
        return (h * a).sum(1) / a.sum(1)


def batches(txt, bs=64):
    for i in range(0, len(txt), bs):
        yield {k: v.to(DEV) for k, v in tok(txt[i:i + bs], padding=True, truncation=True, max_length=MAXLEN,
                                             return_tensors="pt").items()}


@torch.no_grad()
def encode(model, txt):
    model.eval()
    return torch.cat([model(b) for b in batches(txt)]).cpu()


base = Enc().to(DEV)
DESC = F.normalize(encode(base, [r["desc"] for r in recs]), dim=-1).numpy()     # frozen-encoder descriptions
Z0 = encode(base, texts)


def train(tr_idx, labels, use_desc, seed):
    torch.manual_seed(seed); random.seed(seed)
    model = Enc().to(DEV)
    opt = torch.optim.AdamW([{"params": model.m.parameters(), "lr": LR_ENC}, {"params": model.head.parameters(), "lr": LR_HEAD}])
    w = torch.tensor(len(tr_idx) / (len(TYPES) * np.bincount(labels[tr_idx], minlength=len(TYPES)).clip(1)), dtype=torch.float, device=DEV)
    rows = [j for j in range(len(texts)) if owner[j] in set(tr_idx)]
    D = torch.tensor(DESC, device=DEV)
    model.train()
    for ep in range(EPOCHS):
        random.shuffle(rows)
        for i in range(0, len(rows), BATCH):
            b = rows[i:i + BATCH]
            enc = {k: v.to(DEV) for k, v in tok([texts[j] for j in b], padding=True, truncation=True, max_length=MAXLEN,
                                                 return_tensors="pt").items()}
            z = model(enc)
            yt = torch.tensor(labels[owner[b]], device=DEV)
            loss = F.cross_entropy(model.head(z), yt, weight=w)
            if use_desc:
                loss = loss + LAMBDA * (1 - F.cosine_similarity(z, D[owner[b]], dim=-1)).mean()
            opt.zero_grad(); loss.backward(); opt.step()
    return model


def pool(Z):
    Z = F.normalize(Z, dim=-1).numpy()
    E = np.stack([Z[owner == i].mean(0) for i in range(len(recs))])
    return E / np.linalg.norm(E, axis=1, keepdims=True)


def within(yy, groups, rng):
    out = yy.copy()
    for g in np.unique(groups):
        k = np.where(groups == g)[0]
        out[k] = yy[rng.permutation(k)]
    return out


def nn_macro(E, idx, yy):
    S = E[idx] @ E[idx].T
    S[np.eye(len(idx), dtype=bool) | (fam[idx][:, None] == fam[idx][None, :])] = -np.inf
    nn_ = idx[S.argmax(1)]
    return np.mean([(yy[nn_] == yy[idx])[yy[idx] == c].mean() for c in np.unique(yy[idx])])


def emb_metrics(E, te):
    Et, yt, dt, ft = E[te], y[te], dom[te], fam[te]
    S = Et @ Et.T
    difffam = ft[:, None] != ft[None, :]
    st, sd = yt[:, None] == yt[None, :], dt[:, None] == dt[None, :]
    a, b = S[st & ~sd & difffam], S[~st & sd & difffam]
    pair_auc = (a[:, None] > b[None, :]).mean() if len(a) and len(b) else np.nan
    rho = []
    for c in np.unique(yt):
        k = np.where(yt == c)[0]
        if len(k) >= 5:
            iu = np.triu_indices(len(k), 1)
            ok = difffam[np.ix_(k, k)][iu]
            rho.append(spearmanr(S[np.ix_(k, k)][iu][ok], (DESC[te][k] @ DESC[te][k].T)[iu][ok])[0])
    return dict(nn=nn_macro(E, te, y), nn_null=np.mean([nn_macro(E, te, within(y, scen, rng_np)) for _ in range(200)]),
                nn_dom=nn_macro(E, te, np.array([DOMS.index(d) for d in dom])),
                sil_type=silhouette_score(Et, yt, metric="cosine"), sil_dom=silhouette_score(Et, dt, metric="cosine"),
                pair_auc=pair_auc, desc_rho=np.nanmean(rho))


# ---------------------------------------------------------------- cross-validation
folds = list(GroupKFold(n_splits=5).split(np.arange(len(recs)), y, fam))
R = {k: [] for k in ("frozen", "cls", "cls+desc", "cls (shuffled labels)")}
VIEW = {}
E0 = pool(Z0)
for f, (tr, te) in enumerate(folds):
    # frozen: logistic probe for classification
    clf = LogisticRegression(C=1.0, class_weight="balanced", max_iter=3000).fit(E0[tr], y[tr])
    pr = clf.predict(E0[te])
    pn = [f1_score(y[te], LogisticRegression(C=1.0, class_weight="balanced", max_iter=3000)
                   .fit(E0[tr], within(y, scen, np.random.default_rng(300 + s))[tr]).predict(E0[te]), average="macro")
          for s in range(10)]
    R["frozen"].append(dict(acc=accuracy_score(y[te], pr), f1=f1_score(y[te], pr, average="macro"), f1_null=np.mean(pn),
                            **emb_metrics(E0, te)))
    if f == 0:
        VIEW["frozen"] = E0[te]
    for name, labels, use_desc in (("cls", y, False), ("cls+desc", y, True),
                                   ("cls (shuffled labels)", within(y, scen, np.random.default_rng(400 + f)), False)):
        model = train(tr, labels, use_desc, seed=SEED)
        Z = encode(model, texts)
        with torch.no_grad():
            logit = model.head(Z.to(DEV)).cpu().numpy()
        L = np.stack([logit[owner == i].mean(0) for i in range(len(recs))])
        pr = L[te].argmax(1)
        E = pool(Z)
        R[name].append(dict(acc=accuracy_score(y[te], pr), f1=f1_score(y[te], pr, average="macro"),
                            train_acc=accuracy_score(y[tr], L[tr].argmax(1)), **emb_metrics(E, te)))
        if f == 0:
            VIEW[name] = E[te]
        del model; torch.cuda.empty_cache()
    print(f"fold {f}: " + " | ".join(f"{k}: F1 {v[-1]['f1']:.2f}, NN {v[-1]['nn']:.1%}" for k, v in R.items()), flush=True)

# ---------------------------------------------------------------- report
M = {k: {m: float(np.nanmean([x[m] for x in v])) for m in v[0]} for k, v in R.items()}
print(f"\n=== Held-out (5 folds by script family), chance accuracy/F1 ~{1/len(TYPES):.2f} ===")
print("| encoder | accuracy | macro F1 | train accuracy | NN same type (within-scenario shuffle) | NN same domain | "
      "silhouette type | silhouette domain | pair AUC same-type/diff-domain > diff-type/same-domain | description rho within type |")
for k, m in M.items():
    print(f"| {k} | {m['acc']:.3f} | {m['f1']:.3f}" + (f" (shuffled-label probe {m['f1_null']:.3f})" if "f1_null" in m else "")
          + f" | {m.get('train_acc', float('nan')):.3f} | {m['nn']:.1%} ({m['nn_null']:.1%}) | {m['nn_dom']:.1%} | "
          f"{m['sil_type']:+.3f} | {m['sil_dom']:+.3f} | {m['pair_auc']:.3f} | {m['desc_rho']:+.3f} |")
json.dump(dict(n=len(recs), means=M, folds={k: v for k, v in R.items()}), open(HERE / "results.json", "w"), indent=1,
          default=float)

# fine structure example: fold 0, cls+desc, largest type -> 3 k-means clusters, their descriptions
from sklearn.cluster import KMeans  # noqa: E402
te0 = folds[0][1]
for name in ("frozen", "cls+desc"):
    k = np.where(y[te0] == 0)[0]
    cl = KMeans(3, n_init=10, random_state=SEED).fit_predict(VIEW[name][k])
    print(f"\nFine structure, fold 0, {TYPES[0]} ({len(k)} held-out investigations), {name}: 3 k-means clusters")
    for c in range(3):
        print(f"  cluster {c} ({(cl == c).sum()}):")
        for i in k[cl == c][:4]:
            print(f"    [{recs[te0[i]]['dom']}] {recs[te0[i]]['desc'][:150]}")

# ---------------------------------------------------------------- plots
INK, MUTED = "#0b0b0b", "#52514e"
TC = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#6250d6"]
DC = dict(zip(DOMS, ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#6250d6", "#008300", "#8a8984"]))
import umap  # noqa: E402
names = ["frozen", "cls", "cls+desc"]
fig, axes = plt.subplots(len(names), 4, figsize=(16, 3.9 * len(names)))
for i, n in enumerate(names):
    E = VIEW[n]
    for j, (proj, by) in enumerate([("PCA", "type"), ("PCA", "domain"), ("UMAP", "type"), ("UMAP", "domain")]):
        if j % 2 == 0:
            P2 = PCA(2, random_state=SEED).fit_transform(E) if proj == "PCA" else \
                umap.UMAP(n_neighbors=15, min_dist=0.1, metric="cosine", random_state=SEED).fit_transform(E)
        ax = axes[i, j]
        cols = [TC[c] for c in y[te0]] if by == "type" else [DC[d] for d in dom[te0]]
        ax.scatter(P2[:, 0], P2[:, 1], c=cols, s=22, edgecolors="white", linewidths=.4)
        ax.set_xticks([]); ax.set_yticks([])
        ax.set_title(f"{n} · {proj} · coloured by {by}", loc="left", fontsize=9.5, color=INK)
h1 = [plt.Line2D([], [], marker="o", ls="", color=c, label=s) for c, s in zip(TC, SHORT)]
h2 = [plt.Line2D([], [], marker="o", ls="", color=DC[d], label=d) for d in DOMS]
fig.legend(handles=h1, loc="lower left", ncol=6, frameon=False, fontsize=8.5, bbox_to_anchor=(0.0, -0.02), title="behaviour type")
fig.legend(handles=h2, loc="lower right", ncol=4, frameon=False, fontsize=8.5, bbox_to_anchor=(1.0, -0.035), title="domain (topic)")
fig.suptitle(f"Fold 0 held-out investigations ({len(te0)}), embeddings with the classification head removed",
             x=0.01, ha="left", fontsize=11, color=INK)
fig.tight_layout(rect=(0, 0.05, 1, 1)); fig.savefig(HERE / "projections.png", dpi=130, bbox_inches="tight"); plt.close(fig)

fig, axes = plt.subplots(1, 4, figsize=(16, 3.8))
order = ["frozen", "cls", "cls+desc", "cls (shuffled labels)"]
col = {"frozen": "#8a8984", "cls": "#2a78d6", "cls+desc": "#eb6834", "cls (shuffled labels)": "#d6d5d0"}
panels = [("f1", "held-out macro F1", 1 / len(TYPES)), ("nn", "NN same type (family barred)", None),
          ("pair_auc", "same-type/diff-domain vs\ndiff-type/same-domain AUC", .5), ("desc_rho", "within-type ρ with description sim", 0)]
for ax, (m, t, ref) in zip(axes, panels):
    vals = [M[k][m] for k in order]
    ax.barh(range(len(order)), vals, color=[col[k] for k in order], height=.6)
    for i, v in enumerate(vals):
        ax.text(v, i, f" {v:.3f}" if m != "nn" else f" {v:.1%}", va="center", fontsize=8.5, color=INK)
    if m == "nn":
        ax.scatter([M[k]["nn_null"] for k in order], range(len(order)), marker="|", s=250, color=INK, zorder=3, label="within-scenario shuffle")
        ax.legend(frameon=False, fontsize=7.5, loc="lower right")
    if ref is not None:
        ax.axvline(ref, color=MUTED, ls=":", lw=1)
    ax.set_yticks(range(len(order)), order if ax is axes[0] else [""] * len(order), fontsize=9)
    ax.invert_yaxis(); ax.set_title(t, loc="left", fontsize=9.5, color=INK)
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
fig.suptitle("Held-out script families (5 folds): classification, and the embedding with the head removed",
             x=0.01, ha="left", fontsize=11, color=INK)
fig.tight_layout(); fig.savefig(HERE / "summary.png", dpi=150, bbox_inches="tight"); plt.close(fig)
print("saved projections.png, summary.png, results.json")
