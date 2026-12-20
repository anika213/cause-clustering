"""Experiment 36: does 26's fine-tuning result survive a scale check, is there a cross-investigation behaviour signal
in P - N difference vectors, and does contrastive fine-tuning with CROSS-investigation positives find it?

Data: 26's 500 Qwen3-8B WildChat investigations (data/derived/26/investigations.jsonl; same splits), response text only.
Labels: the LLM primary behaviour type (adding_behavioural_gt, Qwen2.5-32B), for investigations kept by the distributional
filter (as in 33/34). Steps 1-2 use the 4 types with >= 10 test investigations.

Step 0  scale check. 27's block contrast (within - between cosine) for MiniLM before / after 26's best-val fine-tune on
        the 100 test investigations, also divided by the SD of that investigation's off-diagonal cosines (scale-free).
Step 1  difference vectors, frozen bge-m3, all labelled investigations (no training). Per investigation:
          P-mean  = normalised mean embedding of its behaviour (P) completions;
          P-N     = normalised mean over prompt versions with both P and N of (mean P - mean N).
        NN same type (one vector per investigation, cosine), macro over types, vs a 1,000-shuffle null.
Step 2  cross-investigation triplets, MiniLM (26's loss and settings). Per training investigation A, 10 triplets:
          anchor = a P completion of A; positive = a P completion of another training investigation of the same type;
          negative alternates: an N completion from the anchor's prompt version (same topic, no behaviour) /
                               a P completion of an investigation of a different type.
        Configs: 26's spec (lr 2e-5, 256 tok, 3 ep; primary) and 26's best (lr 1e-4, 512 tok, 5 ep); each also with
        training types shuffled across investigations (null). Epoch chosen by val cross-investigation triplet accuracy.
        Test (held-out investigations): NN same type at investigation level (P-mean) and completion level (each P
        completion vs P completions of OTHER investigations), macro over types, vs shuffle null; the same on train
        (memorisation check); 27's block contrast on the 100 test investigations.
Writes results.json, nn_same_type.png; models and embedding caches to data/derived/36/.
"""
import glob
import json
import os
import random
import sys
from collections import Counter
from pathlib import Path

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
from sentence_transformers import SentenceTransformer
from sentence_transformers.losses import TripletDistanceMetric, TripletLoss

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
D26, OUT = ROOT / "data" / "derived" / "26", ROOT / "data" / "derived" / "36"
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT / "adding_behavioural_gt"))
from distributional_filter import chive_tags, flags  # noqa: E402

SEED, N_NULL, RUN, MIN_TEST = 0, 1000, "qwen3_8b_wildchat_eval", 10
random.seed(SEED); np.random.seed(SEED); torch.manual_seed(SEED)
DEV = "cuda"
INV = [json.loads(l) for l in open(D26 / "investigations.jsonl")]
R = {}  # results

# ------------------------------------------------------------------ labels
tags = chive_tags(RUN)
lab = {l["prompt_id"]: l["primary"] for l in map(json.loads, open(ROOT / "adding_behavioural_gt" / "outputs" / f"{RUN}.jsonl"))
       if l.get("parse_ok") and not l.get("is_fewshot_example")
       and not flags(l, None if tags is None else tags.get(l["prompt_id"], {}), "")["drop"]}
test_counts = Counter(lab[r["prompt_id"]] for r in INV if r["split"] == "test" and r["prompt_id"] in lab)
TYPES = sorted(t for t, c in test_counts.items() if c >= MIN_TEST)
L = {r["prompt_id"]: lab[r["prompt_id"]] for r in INV if lab.get(r["prompt_id"]) in TYPES}
split_counts = {s: dict(Counter(L[r["prompt_id"]] for r in INV if r["split"] == s and r["prompt_id"] in L))
                for s in ("train", "val", "test")}
print("types:", TYPES)
print("labelled investigations by split:", split_counts)
R["types"], R["labelled_by_split"] = TYPES, split_counts


def comps(r):
    """flat list of (text, behaviour, unit index)"""
    return [(t, bool(b), u) for u, x in enumerate(r["units"]) for t, b in zip(x["completions"], x["behaviour"])]


def embed(model_id, maxlen, recs, tag):
    cache = OUT / f"emb_{tag}.npz"
    texts = [t for r in recs for t, _, _ in comps(r)]
    if cache.exists():
        z = np.load(cache)
        if len(z["E"]) == len(texts):
            return z["E"]
    m = SentenceTransformer(str(model_id), device=DEV)
    m.max_seq_length = maxlen
    E = m.encode(texts, batch_size=64, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)
    del m; torch.cuda.empty_cache()
    np.savez(cache, E=E.astype(np.float32))
    return E


def split_by_inv(E, recs):
    out, i = [], 0
    for r in recs:
        n = len(comps(r)); out.append(E[i:i + n]); i += n
    return out


def l2(x):
    return x / np.linalg.norm(x, axis=-1, keepdims=True).clip(1e-9)


def contrast(S, labels):  # as in 27
    n = len(labels)
    off = ~np.eye(n, dtype=bool)
    same = (labels[:, None] == labels[None, :]) & off
    diff = labels[:, None] != labels[None, :]
    return S[same].mean() - S[diff].mean() if same.any() and diff.any() else np.nan


def block(Es, recs):
    """27's block contrast per investigation, raw and divided by the SD of off-diagonal cosines."""
    rows = []
    for E, r in zip(Es, recs):
        c = comps(r)
        P = np.array([b for _, b, _ in c]).astype(int); U = np.array([u for _, _, u in c])
        S = E @ E.T
        keep = np.isin(U, [u for u in np.unique(U) if (U == u).sum() >= 2])
        sd = S[~np.eye(len(c), dtype=bool)].std()
        rows.append((contrast(S, P), contrast(S[np.ix_(keep, keep)], U[keep]), sd))
    a = np.array(rows, float)
    a = a[~np.isnan(a).any(1)]
    return dict(n=len(a), ver_gt_beh=float(np.mean(a[:, 1] > a[:, 0])),
                med_beh=float(np.median(a[:, 0])), med_ver=float(np.median(a[:, 1])),
                med_beh_sd=float(np.median(a[:, 0] / a[:, 2])), med_ver_sd=float(np.median(a[:, 1] / a[:, 2])),
                med_sd=float(np.median(a[:, 2])))


def nn_macro(X, y, groups=None):
    """NN (cosine) same label, macro over labels; neighbours from the same group barred. Shuffle null permutes
    labels across groups (whole investigations)."""
    S = X @ X.T
    np.fill_diagonal(S, -np.inf)
    if groups is not None:
        S[groups[:, None] == groups[None, :]] = -np.inf
    nn = S.argmax(1)

    def macro(yy):
        return float(np.mean([(yy[nn] == yy)[yy == t].mean() for t in np.unique(yy)]))

    obs = macro(y)
    rng = np.random.default_rng(SEED)
    if groups is None:
        null = np.array([macro(rng.permutation(y)) for _ in range(N_NULL)])
    else:
        ug, gi = np.unique(groups, return_inverse=True)
        gl = np.array([y[gi == g][0] for g in range(len(ug))])
        null = np.array([macro(rng.permutation(gl)[gi]) for _ in range(N_NULL)])
    per = {t: float((y[nn] == y)[y == t].mean()) for t in np.unique(y)}
    return dict(nn=obs, null_mean=float(null.mean()), null_p95=float(np.percentile(null, 95)),
                chance=float(np.mean([(y == t).mean() for t in np.unique(y)])), per_type=per, n=int(len(y)))


# ------------------------------------------------------------------ step 0: scale check
print("\n== step 0: scale check (100 test investigations)")
TEST_ALL = [r for r in INV if r["split"] == "test"]
MINILM = ("sentence-transformers/all-MiniLM-L6-v2", 256)
FT26 = (D26 / "model_response_lr0.0001_len512_ep5", 512)
R["step0"] = {}
for tag, (mid, ml) in {"minilm_frozen": MINILM, "ft26_bestval": FT26}.items():
    Es = split_by_inv(embed(mid, ml, TEST_ALL, f"test_{tag}"), TEST_ALL)
    b = block(Es, TEST_ALL)
    # cross-investigation baseline similarity: mean cosine between investigation centroids' members (sampled)
    rng = np.random.default_rng(SEED)
    pairs = [(rng.integers(len(Es)), rng.integers(len(Es))) for _ in range(4000)]
    cross = [float(Es[i][rng.integers(len(Es[i]))] @ Es[j][rng.integers(len(Es[j]))]) for i, j in pairs if i != j]
    b["cross_investigation_cos"] = float(np.mean(cross))
    R["step0"][tag] = b
    print(f"  {tag}: version>behaviour {b['ver_gt_beh']:.0%}; median raw beh {b['med_beh']:+.3f} ver {b['med_ver']:+.3f}; "
          f"/SD beh {b['med_beh_sd']:+.2f} ver {b['med_ver_sd']:+.2f}; within-inv SD {b['med_sd']:.3f}; "
          f"cross-inv cos {b['cross_investigation_cos']:.3f}")

# ------------------------------------------------------------------ step 1: difference vectors (bge-m3, frozen)
print("\n== step 1: P - N difference vectors, frozen bge-m3, all labelled investigations")
LAB = [r for r in INV if r["prompt_id"] in L]
Es = split_by_inv(embed("BAAI/bge-m3", 8192, LAB, "lab_bge"), LAB)
pmean, diff, ok = [], [], []
for E, r in zip(Es, LAB):
    c = comps(r)
    P = np.array([b for _, b, _ in c]); U = np.array([u for _, _, u in c])
    ds = [E[(U == u) & P].mean(0) - E[(U == u) & ~P].mean(0) for u in np.unique(U)
          if ((U == u) & P).any() and ((U == u) & ~P).any()]
    pmean.append(l2(E[P].mean(0)) if P.any() else np.zeros(E.shape[1]))
    diff.append(l2(np.mean(ds, 0)) if ds else np.zeros(E.shape[1]))
    ok.append(bool(ds) and P.any())
ok = np.array(ok)
y1 = np.array([L[r["prompt_id"]] for r in LAB])[ok]
R["step1"] = {"n_investigations": int(ok.sum()),
              "P-mean": nn_macro(np.array(pmean)[ok], y1), "P-N": nn_macro(np.array(diff)[ok], y1)}
for k in ("P-mean", "P-N"):
    x = R["step1"][k]
    print(f"  {k:<7} NN same type {x['nn']:.1%} (null {x['null_mean']:.1%}, p95 {x['null_p95']:.1%}; chance "
          f"{x['chance']:.1%}; n {x['n']}) per type " + ", ".join(f"{t[:12]} {v:.0%}" for t, v in x["per_type"].items()))


# ------------------------------------------------------------------ step 2: cross-investigation contrastive
def xtriplets(recs, labels, seed, k=10):
    rng = random.Random(seed)
    byt = {}
    for r in recs:
        byt.setdefault(labels[r["prompt_id"]], []).append(r)
    out = []
    for r in recs:
        t = labels[r["prompt_id"]]
        c = comps(r)
        P = [x for x in c if x[1]]
        if not P or len(byt[t]) < 2:
            continue
        others_same = [o for o in byt[t] if o is not r]
        others_diff = [o for tt, rs in byt.items() if tt != t for o in rs]
        for i in range(k):
            a = rng.choice(P)
            b = rng.choice(others_same)
            pos = rng.choice([x for x in comps(b) if x[1]] or [rng.choice(comps(b))])
            if i % 2 == 0:
                negs = [x for x in c if not x[1] and x[2] == a[2]] or [x for x in c if not x[1]]
                kind = "same_topic_no_behaviour"
            else:
                negs = []
                kind = "other_type"
            if not negs:
                o = rng.choice(others_diff)
                negs = [x for x in comps(o) if x[1]] or comps(o)
                kind = "other_type"
            neg = rng.choice(negs)
            out.append(dict(anchor=a[0], positive=pos[0], negative=neg[0], kind=kind))
    return out


def train(cfg_tag, lr, maxlen, epochs, labels_train):
    out_dir = OUT / f"model_{cfg_tag}"
    if (out_dir / "done.json").exists():
        return out_dir, json.load(open(out_dir / "done.json"))
    TR = [r for r in INV if r["split"] == "train" and r["prompt_id"] in L]
    VA = [r for r in INV if r["split"] == "val" and r["prompt_id"] in L]
    tr = xtriplets(TR, labels_train, SEED)
    va = xtriplets(VA, L, SEED + 1)
    model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device=DEV)
    model.max_seq_length = maxlen
    loss_fn = TripletLoss(model, distance_metric=TripletDistanceMetric.COSINE, triplet_margin=0.2)
    opt = torch.optim.AdamW(model.parameters(), lr=lr)
    steps = epochs * ((len(tr) + 31) // 32); warm = int(0.1 * steps)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min((s + 1) / max(warm, 1), max(0.0, (steps - s) / max(steps - warm, 1))))

    def feats(texts):
        f = model.preprocess(texts)
        return {k: v.to(DEV) for k, v in f.items() if torch.is_tensor(v)}

    def acc(ts):
        model.eval()
        with torch.no_grad():
            E = {x: model.encode([t[x] for t in ts], batch_size=64, normalize_embeddings=True) for x in ("anchor", "positive", "negative")}
        model.train()
        return float(np.mean(np.sum(E["anchor"] * E["positive"], 1) > np.sum(E["anchor"] * E["negative"], 1)))

    best = (acc(va), 0); log = [dict(epoch=0, val_acc=best[0])]
    model.save(str(out_dir))
    rng = random.Random(SEED); model.train()
    for ep in range(1, epochs + 1):
        order = list(range(len(tr))); rng.shuffle(order); losses = []
        for i in range(0, len(order), 32):
            b = [tr[j] for j in order[i:i + 32]]
            loss = loss_fn([feats([t[x] for t in b]) for x in ("anchor", "positive", "negative")], None)
            loss.backward(); opt.step(); sched.step(); opt.zero_grad(); losses.append(loss.item())
        a = acc(va)
        log.append(dict(epoch=ep, train_loss=float(np.mean(losses)), val_acc=a))
        if a > best[0]:
            best = (a, ep); model.save(str(out_dir))
    info = dict(lr=lr, maxlen=maxlen, epochs=epochs, n_train_triplets=len(tr), kinds=dict(Counter(t["kind"] for t in tr)),
                n_val_triplets=len(va), log=log, kept_epoch=best[1], kept_val_acc=best[0],
                last_epoch_train_acc=acc(tr[:1000]))
    json.dump(info, open(out_dir / "done.json", "w"), indent=1)
    del model; torch.cuda.empty_cache()
    return out_dir, info


print("\n== step 2: cross-investigation contrastive fine-tuning (MiniLM)")
TRL = [r["prompt_id"] for r in INV if r["split"] == "train" and r["prompt_id"] in L]
perm = np.random.default_rng(SEED).permutation(len(TRL))
L_shuf = dict(L); L_shuf.update({TRL[i]: L[TRL[j]] for i, j in enumerate(perm)})
CFGS = {"spec": (2e-5, 256, 3), "best26": (1e-4, 512, 5)}
MODELS = {"MiniLM frozen": MINILM, "26 fine-tune (within-investigation)": FT26}
R["step2_training"] = {}
for name, (lr, ml, ep) in CFGS.items():
    for shuf in (False, True):
        tag = f"{name}{'_shuffled' if shuf else ''}"
        d, info = train(tag, lr, ml, ep, L_shuf if shuf else L)
        R["step2_training"][tag] = info
        print(f"  trained {tag}: kept epoch {info['kept_epoch']} val acc {info['kept_val_acc']:.3f} "
              f"(frozen {info['log'][0]['val_acc']:.3f}); train acc {info['last_epoch_train_acc']:.3f}; triplets {info['kinds']}")
        MODELS[f"36 cross-inv, {name}" + (" (shuffled types)" if shuf else "")] = (d, ml)
MODELS["bge-m3 frozen (reference)"] = ("BAAI/bge-m3", 8192)

TE = [r for r in INV if r["split"] == "test" and r["prompt_id"] in L]
TRN = [r for r in INV if r["split"] == "train" and r["prompt_id"] in L]
R["step2_eval"] = {}
for name, (mid, ml) in MODELS.items():
    tag = name.replace(" ", "_").replace(",", "").replace("(", "").replace(")", "")
    res = {}
    for part, recs in (("test", TE), ("train", TRN)):
        Es = split_by_inv(embed(mid, ml, recs, f"{part}_{tag}"), recs)
        y = np.array([L[r["prompt_id"]] for r in recs])
        Xi = np.array([l2(E[np.array([b for _, b, _ in comps(r)])].mean(0)) for E, r in zip(Es, recs)])
        res[f"{part}_inv"] = nn_macro(Xi, y)
        if part == "test":
            Xc, yc, gc = [], [], []
            for k, (E, r) in enumerate(zip(Es, recs)):
                P = np.array([b for _, b, _ in comps(r)])
                Xc.append(E[P]); yc += [L[r["prompt_id"]]] * int(P.sum()); gc += [k] * int(P.sum())
            res["test_completion"] = nn_macro(np.concatenate(Xc), np.array(yc), np.array(gc))
    if name != "bge-m3 frozen (reference)":
        res["block_test100"] = block(split_by_inv(embed(mid, ml, TEST_ALL, f"test_{tag}_all"), TEST_ALL), TEST_ALL)
    R["step2_eval"][name] = res
    ti, tc, tr_ = res["test_inv"], res["test_completion"], res["train_inv"]
    bl = res.get("block_test100")
    print(f"  {name:<48} test inv {ti['nn']:.1%} (p95 {ti['null_p95']:.1%}) | test completion {tc['nn']:.1%} "
          f"(p95 {tc['null_p95']:.1%}) | train inv {tr_['nn']:.1%} (p95 {tr_['null_p95']:.1%})"
          + (f" | block ver>beh {bl['ver_gt_beh']:.0%}, med beh {bl['med_beh']:+.3f} ver {bl['med_ver']:+.3f}" if bl else ""))

json.dump(R, open(HERE / "results.json", "w"), indent=1)

# ------------------------------------------------------------------ figure
INK, MUTED, GRID, BLUE, GRAY = "#191919", "#666666", "#e4e3df", "#257de0", "#9c9c9c"
names = list(R["step2_eval"])
fig, axes = plt.subplots(1, 2, figsize=(13, 0.55 * len(names) + 1.8), sharey=True)
for ax, key, title in zip(axes, ("test_inv", "test_completion"),
                          ("Held-out investigations: NN same type\n(one vector per investigation)",
                           "Held-out completions: NN same type\n(neighbours from other investigations only)")):
    for i, n in enumerate(names):
        x = R["step2_eval"][n][key]
        col = BLUE if n.startswith("36") and "shuffled" not in n else GRAY
        ax.plot([x["null_mean"], x["null_p95"]], [i, i], color=GRID, lw=6, solid_capstyle="round", zorder=1)
        ax.scatter([x["nn"]], [i], s=90, color=col, edgecolor="white", lw=1.5, zorder=3)
        ax.text(x["nn"], i - 0.32, f"{x['nn']:.0%}", ha="center", fontsize=10, color=INK)
    ax.axvline(R["step2_eval"][names[0]][key]["chance"], color=MUTED, lw=1, ls=":")
    ax.set_title(title, loc="left", fontsize=11.5, color=INK)
    ax.set_xlabel("share whose nearest neighbour has the same behaviour type (macro over types)", fontsize=9.5, color=MUTED)
    ax.grid(axis="x", color=GRID, lw=0.6); ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
axes[0].set_yticks(range(len(names)), names, fontsize=10)
axes[0].invert_yaxis()
fig.text(0.01, 0.005, "Grey band = shuffled-label null (mean to p95); dotted line = chance. "
         f"{len(TE)} held-out investigations, types: {', '.join(TYPES)}.", color=MUTED, fontsize=8.5)
fig.tight_layout(rect=(0, 0.03, 1, 1))
fig.savefig(HERE / "nn_same_type.png", dpi=150)
print("saved results.json, nn_same_type.png")
