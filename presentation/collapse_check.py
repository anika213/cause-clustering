"""Put numbers on experiment 36's 'collapsed' cross-investigation triplet run.

Exp 36 kept the best-on-validation checkpoint, which was epoch 0 (= untrained MiniLM), so the collapsed weights were never
scored. Here: retrain the same config (26's spec: lr 2e-5, 256 tokens, 3 epochs, same triplets, seed 0) and keep the
LAST epoch. Then, for every row of the slide table:
  - NN same behaviour type, training and held-out investigations (exp 36's nn_macro, P-mean vectors, 1,000-shuffle null);
  - unrelated-pair cosine: mean cosine between completions from two DIFFERENT held-out investigations (4,000 random pairs).
    Collapse = everything maps to one point, so this goes towards 1;
  - for the triplet model: mean anchor-positive and anchor-negative cosine on the validation triplets.
Writes collapse_check.json; model to data/derived/36/model_spec_lastepoch.
"""
import json
import random
from pathlib import Path

import numpy as np
import torch
from sentence_transformers import SentenceTransformer
from sentence_transformers.losses import TripletDistanceMetric, TripletLoss

ROOT = Path(__file__).resolve().parents[1]
EXP = ROOT / "experiments" / "36_cross_investigation_contrastive"
src = (EXP / "run.py").read_text()
g = {"__file__": str(EXP / "run.py"), "__name__": "exp36"}
exec(src[:src.index("# ------------------------------------------------------------------ step 0")], g)
exec(src[src.index("def xtriplets"):src.index("def train(")], g)
HERE = Path(__file__).resolve().parent
OUT, INV, L, SEED, DEV = g["OUT"], g["INV"], g["L"], g["SEED"], g["DEV"]
comps, embed, split_by_inv, l2, nn_macro, xtriplets = (g[k] for k in
                                                       ("comps", "embed", "split_by_inv", "l2", "nn_macro", "xtriplets"))
random.seed(SEED); np.random.seed(SEED); torch.manual_seed(SEED)

TR = [r for r in INV if r["split"] == "train" and r["prompt_id"] in L]
VA = [r for r in INV if r["split"] == "val" and r["prompt_id"] in L]
TE = [r for r in INV if r["split"] == "test" and r["prompt_id"] in L]
tr, va = xtriplets(TR, L, SEED), xtriplets(VA, L, SEED + 1)
OUT_M = OUT / "model_spec_lastepoch"
R = {}


def trip_cos(model, ts):
    model.eval()
    with torch.no_grad():
        E = {x: model.encode([t[x] for t in ts], batch_size=64, normalize_embeddings=True) for x in ("anchor", "positive", "negative")}
    ap, an = np.sum(E["anchor"] * E["positive"], 1), np.sum(E["anchor"] * E["negative"], 1)
    return dict(anchor_pos=float(ap.mean()), anchor_neg=float(an.mean()), acc=float(np.mean(ap > an)))


# ------------------------------------------------------------------ retrain, keep last epoch
model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device=DEV)
model.max_seq_length = 256
R["triplets_before"] = trip_cos(model, va)
if not (OUT_M / "model.safetensors").exists():
    loss_fn = TripletLoss(model, distance_metric=TripletDistanceMetric.COSINE, triplet_margin=0.2)
    opt = torch.optim.AdamW(model.parameters(), lr=2e-5)
    epochs = 3
    steps = epochs * ((len(tr) + 31) // 32); warm = int(0.1 * steps)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min((s + 1) / max(warm, 1), max(0.0, (steps - s) / max(steps - warm, 1))))

    def feats(texts):
        f = model.preprocess(texts)
        return {k: v.to(DEV) for k, v in f.items() if torch.is_tensor(v)}

    rng = random.Random(SEED); log = []
    for ep in range(1, epochs + 1):
        model.train()
        order = list(range(len(tr))); rng.shuffle(order); losses = []
        for i in range(0, len(order), 32):
            b = [tr[j] for j in order[i:i + 32]]
            loss = loss_fn([feats([t[x] for t in b]) for x in ("anchor", "positive", "negative")], None)
            loss.backward(); opt.step(); sched.step(); opt.zero_grad(); losses.append(loss.item())
        log.append(dict(epoch=ep, train_loss=float(np.mean(losses)), **trip_cos(model, va)))
        print(log[-1])
    model.save(str(OUT_M))
    json.dump(log, open(OUT_M / "log.json", "w"), indent=1)
R["train_log"] = json.load(open(OUT_M / "log.json"))
model = SentenceTransformer(str(OUT_M), device=DEV)
R["triplets_after"] = trip_cos(model, va)
del model; torch.cuda.empty_cache()

# ------------------------------------------------------------------ score every table row
MODELS = {  # name: (model path, maxlen, cache-tag stem used by exp 36, or a new one)
    "MiniLM, no training": ("sentence-transformers/all-MiniLM-L6-v2", 256, "MiniLM_frozen"),
    "Within-investigation triplets (26)": (ROOT / "data/derived/26/model_response_lr0.0001_len512_ep5", 512,
                                           "26_fine-tune_within-investigation"),
    "Cross-investigation triplets (last epoch)": (OUT_M, 256, "spec_lastepoch"),
    "Cross-investigation SupCon": (OUT / "model_supcon_real", 256, "supcon_real"),
    "SupCon, shuffled types (control)": (OUT / "model_supcon_shuffled", 256, "supcon_shuffled"),
    "bge-m3, no training": ("BAAI/bge-m3", 8192, "bge-m3_frozen_reference"),
}
R["rows"] = {}
for name, (mid, ml, stem) in MODELS.items():
    row = {}
    for part, recs in (("train", TR), ("test", TE)):
        Es = split_by_inv(embed(mid, ml, recs, f"{part}_{stem}"), recs)
        y = np.array([L[r["prompt_id"]] for r in recs])
        Xi = np.array([l2(E[np.array([b for _, b, _ in comps(r)])].mean(0)) for E, r in zip(Es, recs)])
        row[f"{part}_inv"] = nn_macro(Xi, y)
        if part == "test":
            rng = np.random.default_rng(SEED)
            cs = []
            while len(cs) < 4000:
                i, j = rng.integers(len(Es), size=2)
                if i != j:
                    cs.append(float(Es[i][rng.integers(len(Es[i]))] @ Es[j][rng.integers(len(Es[j]))]))
            row["unrelated_cos"] = float(np.mean(cs))
    R["rows"][name] = row
    print(f"{name:<44} train {row['train_inv']['nn']:.1%} (p95 {row['train_inv']['null_p95']:.1%}) | held-out "
          f"{row['test_inv']['nn']:.1%} (p95 {row['test_inv']['null_p95']:.1%}) | unrelated cos {row['unrelated_cos']:.3f}")
print("triplets before:", R["triplets_before"], "\ntriplets after:", R["triplets_after"])
json.dump(R, open(HERE / "collapse_check.json", "w"), indent=1)
