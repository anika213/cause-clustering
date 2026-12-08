"""Step 3: fine-tune all-MiniLM-L6-v2 with a cosine triplet loss on within-investigation triplets.

L = max(0, d(a, p) - d(a, n) + margin), d = 1 - cos; margin 0.2, lr 2e-5 (AdamW, 10% linear warmup then
linear decay), batch 32, up to 3 epochs. The epoch is chosen by triplet accuracy on the VAL investigations
(never on the hand-built pair set). Plain PyTorch loop (no `datasets`/`accelerate` dependency).

Usage: python train.py response   |   python train.py context   (context = last user turn + response)
Writes the model to data/derived/26/model_<variant>/ and triplet statistics + examples to this folder.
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

from common import DERIVED, load, triplets

VARIANT = sys.argv[1] if len(sys.argv) > 1 else "response"
SEED, MARGIN, BATCH = 0, 0.2, 32
LR = float(sys.argv[2]) if len(sys.argv) > 2 else 2e-5          # diagnostics only: 1e-4
MAXLEN = int(sys.argv[3]) if len(sys.argv) > 3 else 256          # diagnostics only: 512
EPOCHS = int(sys.argv[4]) if len(sys.argv) > 4 else 3
TAG = VARIANT + ("" if (LR, MAXLEN, EPOCHS) == (2e-5, 256, 3) else f"_lr{LR:g}_len{MAXLEN}_ep{EPOCHS}")
HERE = Path(__file__).resolve().parent
random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)
DEV = "cuda"

train_t = triplets(load("train"), seed=SEED, variant=VARIANT)
val_t = triplets(load("val"), seed=SEED + 1, variant=VARIANT)
model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device=DEV)
model.max_seq_length = MAXLEN
tok = model.tokenizer

# ---------- statistics and examples ----------
lens = np.array([len(tok(t[x], add_special_tokens=True)["input_ids"]) for t in train_t[:1000]
                 for x in ("anchor", "positive", "negative")])
stats = dict(variant=VARIANT, n_train=len(train_t), n_val=len(val_t),
             neg_type=Counter(t["neg_type"] for t in train_t), pos_type=Counter(t["pos_type"] for t in train_t),
             max_seq_length=model.max_seq_length, median_tokens=int(np.median(lens)),
             truncated_share=float((lens > model.max_seq_length).mean()))
print(json.dumps(stats, default=dict, indent=1))
json.dump(dict(stats=stats, examples=[{k: (v[:600] if isinstance(v, str) else v) for k, v in t.items()}
                                      for t in random.Random(SEED).sample(train_t, 5)]),
          open(HERE / f"triplets_{TAG}.json", "w"), indent=1, default=dict)

# ---------- training ----------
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
out_dir = DERIVED / f"model_{TAG}"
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
        loss.backward()
        opt.step()
        sched.step()
        opt.zero_grad()
        losses.append(loss.item())
    acc = triplet_acc(val_t)
    log.append(dict(epoch=ep, train_loss=float(np.mean(losses)), val_triplet_acc=acc))
    print(f"epoch {ep}: train loss {np.mean(losses):.4f}, val triplet accuracy {acc:.3f}", flush=True)
    if acc > best[0]:
        best = (acc, ep)
        model.save(str(out_dir))
train_acc = triplet_acc(train_t[:1000])
print(f"train triplet accuracy (last epoch, first 1000 train triplets): {train_acc:.3f}")
print(f"kept epoch {best[1]} (val triplet accuracy {best[0]:.3f}) -> {out_dir}")
json.dump(dict(lr=LR, max_seq_length=MAXLEN, epochs=EPOCHS, log=log, kept_epoch=best[1], kept_val_acc=best[0],
               last_epoch_train_acc=train_acc), open(HERE / f"train_log_{TAG}.json", "w"), indent=1)
