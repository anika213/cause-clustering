"""Mini 9: instruction-following embedder (Qwen3-Embedding-0.6B) on (user request, response) pairs.

Input text: "User request: <last user turn, last 1500 chars>\n\nAssistant response: <first 2000 chars>", for the first
P completion and (genre control) the first N completion of the same investigation. Instructions:
  none      no instruction
  failure   "Given a user request and an AI assistant's response, represent how the response fails the request
             (e.g. wrong language, invented facts, ignored instruction, misread request), ignoring the topic"
  topic     "Represent the topic and subject matter of this conversation"   (positive control: should raise genre)
Metrics as everywhere in 37 (NN same type, other prompts only; held-out probe), on P and on N.
Note: a second embedder, used here only because the question is whether an instruction can steer the embedding.
"""
import os

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
import numpy as np
from sentence_transformers import SentenceTransformer

from common import fmt, load, nn_eval, probe_eval, save

R, E, y, g, types = load()
idx = np.array([i for i, r in enumerate(R) if r["N"]])
INS = {"none": None,
       "failure": "Given a user request and an AI assistant's response, represent how the response fails the request "
                  "(e.g. wrong language, invented facts, ignored instruction, misread request), ignoring the topic",
       "topic": "Represent the topic and subject matter of this conversation"}
m = SentenceTransformer("Qwen/Qwen3-Embedding-0.6B", device="cuda", model_kwargs={"torch_dtype": "bfloat16"})
m.max_seq_length = 1024


def pair(i, resp):
    return f"User request: {R[i]['user'][-1500:]}\n\nAssistant response: {resp[:2000]}"


textsP = [pair(i, R[i]["P"][0]) for i in idx]
textsN = [pair(i, R[i]["N"][0]) for i in idx]
out = {}
for name, ins in INS.items():
    pre = "" if ins is None else f"Instruct: {ins}\nQuery: "
    XP = m.encode([pre + t for t in textsP], batch_size=32, normalize_embeddings=True, show_progress_bar=False)
    XN = m.encode([pre + t for t in textsN], batch_size=32, normalize_embeddings=True, show_progress_bar=False)
    res = {}
    for part, X in (("P", XP), ("N", XN)):
        nn = nn_eval(X, y[idx], g[idx]); pr = probe_eval(X, y[idx], g[idx], n_null=2)
        res[part] = dict(nn=nn, probe={k: v for k, v in pr.items() if k != "pred"})
        print(fmt(f"Qwen3-Emb [{name}] {part}", nn, pr), flush=True)
    out[name] = res
save("m9_instruct", out)
