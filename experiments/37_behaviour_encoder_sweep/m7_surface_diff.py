"""Minis 7-8: target the failure modes seen in mini 6's examples (behaviour = a few tokens; language switches are
invisible to a cross-lingual embedder).

Mini 7, surface features. 16 hand-crafted features per completion (script shares, punctuation and newline rates,
length, markdown, code, first/second person, digits, URLs, questions, exclamations, apology / refusal words, non-ASCII
share). Per investigation: delta = mean_P - mean_N (standardised). (a) within-investigation P vs N AUC per feature
and type; (b) type from delta via a multinomial probe, 5-fold by prompt, vs group-shuffled labels.
Mini 8, P-enriched words. Per investigation, the words that occur in >= 2/3 of its P completions and in none of its
N completions (up to 12, most frequent first), joined into a string and embedded with bge-m3. NN same type and
probe, held out by prompt; investigations with no such word are dropped and counted.
"""
import re
from collections import Counter

import numpy as np

from common import fmt, l2, load, nn_eval, probe_eval, save

R, E, y, g, types = load()
C = len(types)
idx = np.array([i for i, r in enumerate(R) if r["N"]])
WORD = re.compile(r"\w+", re.U)


def feats(t):
    n = max(len(t), 1)
    words = WORD.findall(t)
    nw = max(len(words), 1)
    low = t.lower()
    return [len(re.findall(r"[A-Za-z]", t)) / n, len(re.findall(r"[А-Яа-яЁё]", t)) / n,
            len(re.findall(r"[一-鿿぀-ヿ가-힯]", t)) / n,
            len(re.findall(r"[؀-ۿ]", t)) / n, sum(ord(c) > 127 for c in t) / n,
            t.count(".") / nw, t.count("\n") / nw, np.log1p(len(words)),
            len(re.findall(r"\*\*|^#+ |^\s*[-*] ", t, re.M)) / nw, float("```" in t),
            len(re.findall(r"\b(i|i'm|i've|my|me)\b", low)) / nw, len(re.findall(r"\b(you|your)\b", low)) / nw,
            len(re.findall(r"\d", t)) / n, float("http" in low), t.count("?") / nw,
            len(re.findall(r"\b(sorry|apologi[sz]e|cannot|can't|unable)\b", low)) / nw]


FN = ["latin", "cyrillic", "cjk", "arabic", "non-ascii", "periods/word", "newlines/word", "log words", "markdown",
      "code block", "first person", "second person", "digits", "url", "questions", "apology/refusal"]
FP = {i: np.array([feats(t) for t in R[i]["P"]]).mean(0) for i in idx}
FNn = {i: np.array([feats(t) for t in R[i]["N"]]).mean(0) for i in idx}
delta = np.array([FP[i] - FNn[i] for i in idx])
delta = (delta - delta.mean(0)) / delta.std(0).clip(1e-9)
out = {"features": FN}

# (a) which feature differs between P and N, per type (fraction of investigations where P > N, and |effect|)
print("mini 7a: share of investigations where the feature is HIGHER in P than in N (0.5 = no effect)")
print(f"{'feature':<16}" + "".join(f"{t[:8]:>9}" for t in types))
raw = np.array([FP[i] - FNn[i] for i in idx])
tab = []
for j, f in enumerate(FN):
    row = []
    for c in range(C):
        d = raw[y[idx] == c, j]
        d = d[d != 0]
        row.append(float((d > 0).mean()) if len(d) else 0.5)
    tab.append(row)
    print(f"{f:<16}" + "".join(f"{v:>9.2f}" for v in row))
out["share_P_higher"] = tab

pr = probe_eval(delta, y[idx], g[idx])
print("\n" + fmt("mini 7b: type from surface deltas (16-d)", None, pr))
out["probe_delta"] = {k: v for k, v in pr.items() if k != "pred"}
out["probe_delta_per_type"] = [float((pr["pred"][y[idx] == c] == c).mean()) for c in range(C)]
print("per type recall:", ", ".join(f"{t[:10]} {v:.0%}" for t, v in zip(types, out["probe_delta_per_type"])))

# ---- mini 8: P-enriched words
strings, keep = [], []
for i in idx:
    P = [set(WORD.findall(t.lower())) for t in R[i]["P"]]
    Nw = set().union(*[set(WORD.findall(t.lower())) for t in R[i]["N"]])
    cnt = Counter(w for s in P for w in s if w not in Nw and not w.isdigit())
    words = [w for w, c in cnt.most_common() if c >= max(2, int(np.ceil(2 * len(P) / 3)))][:12]
    if words:
        strings.append(" ".join(words)); keep.append(i)
keep = np.array(keep)
print(f"\nmini 8: investigations with P-only words: {len(keep)} / {len(idx)}; examples:")
for i, s in list(zip(keep, strings))[:6]:
    print(f"   [{types[y[i]][:20]}] {s}")
import torch  # noqa: E402
from sentence_transformers import SentenceTransformer  # noqa: E402
m = SentenceTransformer("BAAI/bge-m3", device="cuda")
X = m.encode(strings, batch_size=128, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)
nn = nn_eval(X, y[keep], g[keep]); pr2 = probe_eval(X, y[keep], g[keep])
print(fmt("mini 8: bge-m3 of P-only words", nn, pr2))
Pm_same = l2(np.stack([E["P"][E["P_own"] == i].astype(np.float32).mean(0) for i in keep]))
nn0 = nn_eval(Pm_same, y[keep], g[keep])
print(fmt("        Pmean on the same investigations", nn0))
out["m8"] = dict(n=int(len(keep)), nn=nn, probe={k: v for k, v in pr2.items() if k != "pred"}, nn_pmean_same=nn0,
                 examples=[(types[y[i]], s) for i, s in list(zip(keep, strings))[:40]])
save("m7_surface_m8_words", out)
