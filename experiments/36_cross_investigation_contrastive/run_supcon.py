"""Experiment 36, step 2b: supervised contrastive (SupCon) fine-tuning with cross-investigation positives.

Why: in step 2 (run.py) the triplet loss collapsed (train loss -> exactly the margin 0.2, every distance equal) and
val accuracy never beat the frozen model, so the kept models were the frozen ones.
Here: MiniLM (all-MiniLM-L6-v2, 256 tokens), SupCon loss (temperature 0.1). Each batch = 48 different training
investigations (12 per type), one random behaviour (P) completion each; every same-type item in the batch is a positive,
so positives are always from other investigations. 50 batches per epoch, 3 epochs, lr 2e-5 (AdamW, 10% warmup, linear
decay); the last epoch is kept (no selection). Control: the same with types shuffled across training investigations.
Evaluation identical to run.py. Appends to results.json under "step2b".
"""
import json
import os
import random
from collections import Counter
from pathlib import Path

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
import numpy as np
import torch
import torch.nn.functional as F
from sentence_transformers import SentenceTransformer

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
D26, OUT = ROOT / "data" / "derived" / "26", ROOT / "data" / "derived" / "36"
SEED, N_NULL, DEV = 0, 1000, "cuda"
PER_TYPE, BATCHES, EPOCHS, LR, TAU, MAXLEN = 12, 50, 3, 2e-5, 0.1, 256
INV = [json.loads(l) for l in open(D26 / "investigations.jsonl")]
R = json.load(open(HERE / "results.json"))
TYPES = R["types"]

import sys  # noqa: E402
sys.path.insert(0, str(ROOT / "adding_behavioural_gt"))
from distributional_filter import chive_tags, flags  # noqa: E402
RUN = "qwen3_8b_wildchat_eval"
tags = chive_tags(RUN)
lab = {l["prompt_id"]: l["primary"] for l in map(json.loads, open(ROOT / "adding_behavioural_gt" / "outputs" / f"{RUN}.jsonl"))
       if l.get("parse_ok") and not l.get("is_fewshot_example")
       and not flags(l, None if tags is None else tags.get(l["prompt_id"], {}), "")["drop"]}
L = {r["prompt_id"]: lab[r["prompt_id"]] for r in INV if lab.get(r["prompt_id"]) in TYPES}


def comps(r):
    return [(t, bool(b), u) for u, x in enumerate(r["units"]) for t, b in zip(x["completions"], x["behaviour"])]


def l2(x):
    return x / np.linalg.norm(x, axis=-1, keepdims=True).clip(1e-9)


def contrast(S, labels):
    n = len(labels)
    off = ~np.eye(n, dtype=bool)
    same = (labels[:, None] == labels[None, :]) & off
    diff = labels[:, None] != labels[None, :]
    return S[same].mean() - S[diff].mean() if same.any() and diff.any() else np.nan


def block(Es, recs):
    rows = []
    for E, r in zip(Es, recs):
        c = comps(r)
        P = np.array([b for _, b, _ in c]).astype(int); U = np.array([u for _, _, u in c])
        S = E @ E.T
        keep = np.isin(U, [u for u in np.unique(U) if (U == u).sum() >= 2])
        sd = S[~np.eye(len(c), dtype=bool)].std()
        rows.append((contrast(S, P), contrast(S[np.ix_(keep, keep)], U[keep]), sd))
    a = np.array(rows, float); a = a[~np.isnan(a).any(1)]
    return dict(n=len(a), ver_gt_beh=float(np.mean(a[:, 1] > a[:, 0])), med_beh=float(np.median(a[:, 0])),
                med_ver=float(np.median(a[:, 1])), med_beh_sd=float(np.median(a[:, 0] / a[:, 2])),
                med_ver_sd=float(np.median(a[:, 1] / a[:, 2])), med_sd=float(np.median(a[:, 2])))


def nn_macro(X, y, groups=None):
    S = X @ X.T
    np.fill_diagonal(S, -np.inf)
    if groups is not None:
        S[groups[:, None] == groups[None, :]] = -np.inf
    nn = S.argmax(1)

    def macro(yy):
        return float(np.mean([(yy[nn] == yy)[yy == t].mean() for t in np.unique(yy)]))

    rng = np.random.default_rng(SEED)
    if groups is None:
        null = np.array([macro(rng.permutation(y)) for _ in range(N_NULL)])
    else:
        ug, gi = np.unique(groups, return_inverse=True)
        gl = np.array([y[gi == g][0] for g in range(len(ug))])
        null = np.array([macro(rng.permutation(gl)[gi]) for _ in range(N_NULL)])
    return dict(nn=macro(y), null_mean=float(null.mean()), null_p95=float(np.percentile(null, 95)),
                chance=float(np.mean([(y == t).mean() for t in np.unique(y)])),
                per_type={t: float((y[nn] == y)[y == t].mean()) for t in np.unique(y)}, n=int(len(y)))


def encode(model, recs):
    texts = [t for r in recs for t, _, _ in comps(r)]
    E = model.encode(texts, batch_size=64, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)
    out, i = [], 0
    for r in recs:
        n = len(comps(r)); out.append(E[i:i + n]); i += n
    return out


def supcon(z, y):
    sim = z @ z.T / TAU
    n = len(y)
    self_mask = torch.eye(n, dtype=torch.bool, device=z.device)
    sim = sim.masked_fill(self_mask, -1e9)
    logp = sim - torch.logsumexp(sim, dim=1, keepdim=True)
    pos = (y[:, None] == y[None, :]) & ~self_mask
    return -(logp * pos).sum(1).div(pos.sum(1).clamp(min=1)).mean()


TR = [r for r in INV if r["split"] == "train" and r["prompt_id"] in L]
TE = [r for r in INV if r["split"] == "test" and r["prompt_id"] in L]
TEST_ALL = [r for r in INV if r["split"] == "test"]
perm = np.random.default_rng(SEED).permutation(len(TR))
L_shuf = dict(L); L_shuf.update({TR[i]["prompt_id"]: L[TR[j]["prompt_id"]] for i, j in enumerate(perm)})


def train(labels, tag):
    torch.manual_seed(SEED)
    rng = random.Random(SEED)
    byt = {t: [r for r in TR if labels[r["prompt_id"]] == t and any(b for _, b, _ in comps(r))] for t in TYPES}
    model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device=DEV)
    model.max_seq_length = MAXLEN
    opt = torch.optim.AdamW(model.parameters(), lr=LR)
    steps = EPOCHS * BATCHES; warm = int(0.1 * steps)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min((s + 1) / max(warm, 1), max(0.0, (steps - s) / max(steps - warm, 1))))
    tix = {t: i for i, t in enumerate(TYPES)}
    log = []
    model.train()
    for ep in range(EPOCHS):
        losses = []
        for _ in range(BATCHES):
            items = [(rng.choice([c for c in comps(r) if c[1]])[0], tix[t]) for t in TYPES for r in rng.sample(byt[t], PER_TYPE)]
            f = model.preprocess([x for x, _ in items])
            f = {k: v.to(DEV) for k, v in f.items() if torch.is_tensor(v)}
            z = F.normalize(model(f)["sentence_embedding"], dim=-1)
            loss = supcon(z, torch.tensor([y for _, y in items], device=DEV))
            loss.backward(); opt.step(); sched.step(); opt.zero_grad(); losses.append(loss.item())
        log.append(dict(epoch=ep + 1, loss_first=float(np.mean(losses[:5])), loss_last=float(np.mean(losses[-5:]))))
        print(f"  {tag} epoch {ep + 1}: loss {np.mean(losses[:5]):.3f} -> {np.mean(losses[-5:]):.3f}", flush=True)
    model.eval()
    model.save(str(OUT / f"model_supcon_{tag}"))
    return model, log


R["step2b"] = {"settings": dict(per_type=PER_TYPE, batches_per_epoch=BATCHES, epochs=EPOCHS, lr=LR, tau=TAU, maxlen=MAXLEN)}
for tag, labels in (("real", L), ("shuffled", L_shuf)):
    model, log = train(labels, tag)
    res = {"log": log}
    with torch.no_grad():
        for part, recs in (("test", TE), ("train", TR)):
            Es = encode(model, recs)
            y = np.array([L[r["prompt_id"]] for r in recs])
            Xi = np.array([l2(E[np.array([b for _, b, _ in comps(r)])].mean(0)) for E, r in zip(Es, recs)])
            res[f"{part}_inv"] = nn_macro(Xi, y)
            if part == "test":
                Xc, yc, gc = [], [], []
                for k, (E, r) in enumerate(zip(Es, recs)):
                    P = np.array([b for _, b, _ in comps(r)])
                    Xc.append(E[P]); yc += [L[r["prompt_id"]]] * int(P.sum()); gc += [k] * int(P.sum())
                res["test_completion"] = nn_macro(np.concatenate(Xc), np.array(yc), np.array(gc))
        res["block_test100"] = block(encode(model, TEST_ALL), TEST_ALL)
    R["step2b"][tag] = res
    ti, tc, tr, bl = res["test_inv"], res["test_completion"], res["train_inv"], res["block_test100"]
    print(f"  SupCon {tag:<9} test inv {ti['nn']:.1%} (p95 {ti['null_p95']:.1%}) | test completion {tc['nn']:.1%} "
          f"(p95 {tc['null_p95']:.1%}) | train inv {tr['nn']:.1%} (p95 {tr['null_p95']:.1%}) | block ver>beh "
          f"{bl['ver_gt_beh']:.0%}, med beh {bl['med_beh']:+.3f} ver {bl['med_ver']:+.3f} (/SD {bl['med_beh_sd']:+.2f} / "
          f"{bl['med_ver_sd']:+.2f})")
    del model; torch.cuda.empty_cache()
json.dump(R, open(HERE / "results.json", "w"), indent=1)
print("saved results.json")
