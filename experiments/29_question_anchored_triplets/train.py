"""Step 2: fine-tune all-MiniLM-L6-v2 with experiment 26's triplet loss, but with the investigator QUESTION as anchor.

Triplet (per investigation, 10 sampled, as in 26):
  anchor   = the investigator question ("Why does the model ...?")
  positive = a completion showing the behaviour (P)
  negative = a completion without it (N) from the SAME prompt version as the positive
             (only prompt versions holding both P and N are used, so prompt text is held fixed).
Loss, optimiser and selection exactly as 26: cosine triplet loss, margin 0.2, AdamW, 10% warmup + linear decay,
batch 32; the epoch is chosen by triplet accuracy on the VAL investigations' question-anchored triplets.
Inference never sees the question: evaluate.py embeds completions only.

Usage: python train.py [lr] [max_seq_length] [epochs]     defaults 2e-5 256 3 (26's spec run)
Writes data/derived/29/model_q[_lr.._len.._ep..]/ and train_log_*.json / triplets_*.json here.
"""
import json
import random
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import torch
from sentence_transformers import SentenceTransformer
from sentence_transformers.losses import TripletDistanceMetric, TripletLoss

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
D26, D29 = ROOT / "data" / "derived" / "26", ROOT / "data" / "derived" / "29"
SEED, MARGIN, BATCH, K = 0, 0.2, 32, 10
LR = float(sys.argv[1]) if len(sys.argv) > 1 else 2e-5
MAXLEN = int(sys.argv[2]) if len(sys.argv) > 2 else 256
EPOCHS = int(sys.argv[3]) if len(sys.argv) > 3 else 3
TAG = "q" + ("" if (LR, MAXLEN, EPOCHS) == (2e-5, 256, 3) else f"_lr{LR:g}_len{MAXLEN}_ep{EPOCHS}")
random.seed(SEED); np.random.seed(SEED); torch.manual_seed(SEED)
DEV = "cuda"
Q = json.load(open(D29 / "questions.json"))
RECS = [json.loads(l) for l in open(D26 / "investigations.jsonl")]


def triplets(split, seed):
    rng, out = random.Random(seed), []
    for r in (x for x in RECS if x["split"] == split):
        P = [(u, j) for u, unit in enumerate(r["units"]) if any(unit["behaviour"]) and not all(unit["behaviour"])
             for j, b in enumerate(unit["behaviour"]) if b]
        if not P:
            continue
        for _ in range(K):
            u, j = rng.choice(P)
            unit = r["units"][u]
            n = rng.choice([i for i, b in enumerate(unit["behaviour"]) if not b])
            out.append(dict(investigation=r["prompt_id"], unit=unit["unit"], anchor=Q[r["prompt_id"]],
                            positive=unit["completions"][j], negative=unit["completions"][n]))
    return out


train_t, val_t = triplets("train", SEED), triplets("val", SEED + 1)
model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device=DEV)
model.max_seq_length = MAXLEN
tok = model.tokenizer
lens = {x: np.array([len(tok(t[x])["input_ids"]) for t in train_t[:1000]]) for x in ("anchor", "positive")}
stats = dict(n_train=len(train_t), n_val=len(val_t), investigations_train=len({t["investigation"] for t in train_t}),
             versions=Counter(t["unit"] == "baseline" for t in train_t), max_seq_length=MAXLEN,
             median_tokens_question=int(np.median(lens["anchor"])), median_tokens_completion=int(np.median(lens["positive"])),
             truncated_completions=float((lens["positive"] > MAXLEN).mean()))
print(json.dumps(stats, default=dict, indent=1))
json.dump(dict(stats=stats, examples=[{k: (v[:500] if isinstance(v, str) else v) for k, v in t.items()}
                                      for t in random.Random(SEED).sample(train_t, 5)]),
          open(HERE / f"triplets_{TAG}.json", "w"), indent=1, default=dict)

loss_fn = TripletLoss(model, distance_metric=TripletDistanceMetric.COSINE, triplet_margin=MARGIN)
opt = torch.optim.AdamW(model.parameters(), lr=LR)
steps = EPOCHS * ((len(train_t) + BATCH - 1) // BATCH)
warm = int(0.1 * steps)
sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min((s + 1) / max(warm, 1), max(0.0, (steps - s) / max(steps - warm, 1))))


def feats(texts):
    f = model.preprocess(texts)
    return {k: v.to(DEV) for k, v in f.items() if torch.is_tensor(v)}


def triplet_acc(ts):
    model.eval()
    with torch.no_grad():
        E = {x: model.encode([t[x] for t in ts], batch_size=64, normalize_embeddings=True, convert_to_numpy=True)
             for x in ("anchor", "positive", "negative")}
    model.train()
    return float(np.mean(np.sum(E["anchor"] * E["positive"], 1) > np.sum(E["anchor"] * E["negative"], 1)))


best, log = (triplet_acc(val_t), 0), []
print(f"epoch 0 (frozen): val triplet accuracy {best[0]:.3f}")
out_dir = D29 / f"model_{TAG}"
model.save(str(out_dir))
rng = random.Random(SEED)
model.train()
for ep in range(1, EPOCHS + 1):
    order = list(range(len(train_t)))
    rng.shuffle(order)
    losses = []
    for i in range(0, len(order), BATCH):
        b = [train_t[j] for j in order[i:i + BATCH]]
        loss = loss_fn([feats([t[x] for t in b]) for x in ("anchor", "positive", "negative")], None)
        loss.backward(); opt.step(); sched.step(); opt.zero_grad()
        losses.append(loss.item())
    acc = triplet_acc(val_t)
    log.append(dict(epoch=ep, train_loss=float(np.mean(losses)), val_triplet_acc=acc))
    print(f"epoch {ep}: train loss {np.mean(losses):.4f}, val triplet accuracy {acc:.3f}", flush=True)
    if acc > best[0]:
        best = (acc, ep)
        model.save(str(out_dir))
train_acc = triplet_acc(train_t[:1000])
print(f"train triplet accuracy (last epoch): {train_acc:.3f}; kept epoch {best[1]} (val {best[0]:.3f}) -> {out_dir}")
json.dump(dict(lr=LR, max_seq_length=MAXLEN, epochs=EPOCHS, log=log, kept_epoch=best[1], kept_val_acc=best[0],
               last_epoch_train_acc=train_acc), open(HERE / f"train_log_{TAG}.json", "w"), indent=1)
