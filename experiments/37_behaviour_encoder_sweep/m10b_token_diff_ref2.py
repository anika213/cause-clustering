"""Mini 10b (= 10 with reference = tokens of N[1] AND N[2]; investigations with >= 3 N). Mini 10: token-level difference vectors (targets failure mode 1: the behaviour is a few tokens of a long answer).

bge-m3 token embeddings (last hidden state, normalised per token; max 512 tokens). Per investigation with >= 1 P and
>= 2 N completions, reference = N[1]:
  diff(P)  : the K tokens of P[0] with the lowest max-cosine to any token of the reference, mean-pooled (normalised)
  diff(N)  : the same for N[0] against the same reference                  (control: sampling noise and genre only)
K in {4, 16}. Evaluation as everywhere in 37: NN same type (other prompts only) and held-out probe, P vs control.
Also prints the selected tokens for a few investigations, to see what the method picks.
"""
import os

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
import numpy as np
import torch
from sentence_transformers import SentenceTransformer

from common import fmt, load, nn_eval, probe_eval, save

R, E, y, g, types = load()
idx = np.array([i for i, r in enumerate(R) if len(r["N"]) >= 3])
m = SentenceTransformer("BAAI/bge-m3", device="cuda")
m.max_seq_length = 512
m.half()
tok = m.tokenizer
KS = [4, 16]


def tokvecs(texts):
    out = m.encode(texts, batch_size=32, output_value="token_embeddings", convert_to_numpy=False, show_progress_bar=False)
    res = []
    for t, v in zip(texts, out):
        ids = tok(t, truncation=True, max_length=512)["input_ids"]
        v = torch.nn.functional.normalize(v.float(), dim=-1)
        res.append((v[1:-1], ids[1:-1]))   # drop <s> and </s>
    return res


def diff(a, ref, k):
    va, ida = a
    sim = (va @ ref[0].T).max(1).values
    kk = min(k, len(sim))
    sel = torch.topk(-sim, kk).indices
    return torch.nn.functional.normalize(va[sel].mean(0), dim=0).cpu().numpy(), [ida[j] for j in sel.tolist()]


vec = {(s, k): [] for s in ("P", "N") for k in KS}
examples = []
B = 256
for s0 in range(0, len(idx), B):
    chunk = idx[s0:s0 + B]
    TP = tokvecs([R[i]["P"][0] for i in chunk]); TN0 = tokvecs([R[i]["N"][0] for i in chunk])
    TN1 = tokvecs([R[i]["N"][1] for i in chunk]); TN2 = tokvecs([R[i]["N"][2] for i in chunk])
    TN1 = [(torch.cat([a[0], b[0]]), a[1] + b[1]) for a, b in zip(TN1, TN2)]
    for j, i in enumerate(chunk):
        for k in KS:
            dp, selp = diff(TP[j], TN1[j], k); dn, seln = diff(TN0[j], TN1[j], k)
            vec[("P", k)].append(dp); vec[("N", k)].append(dn)
            if k == 16 and len(examples) < 12 and i % 37 == 0:
                examples.append((types[y[i]], R[i]["description"], tok.decode(selp), tok.decode(seln)))
    print(f"  {min(s0 + B, len(idx))}/{len(idx)}", flush=True)

out = {"n": int(len(idx))}
for k in KS:
    for s in ("P", "N"):
        X = np.array(vec[(s, k)])
        nn = nn_eval(X, y[idx], g[idx]); pr = probe_eval(X, y[idx], g[idx], n_null=2)
        out[f"{s}_k{k}"] = dict(nn=nn, probe={kk: v for kk, v in pr.items() if kk != "pred"},
                                probe_per_type=[float((pr["pred"][y[idx] == c] == c).mean()) for c in range(len(types))])
        print(fmt(f"token diff K={k} {'P vs ref (behaviour)' if s == 'P' else 'N vs ref (control)'}", nn, pr), flush=True)
print("\nexamples (K=16): type | description | P-specific tokens | control N-specific tokens")
for t, d, p, q in examples:
    print(f"- [{t}] {d}\n    P: {p[:200]}\n    N: {q[:200]}")
out["examples"] = examples
save("m10b_token_diff_ref2", out)
