"""Experiment 32, step 1: build the blinded retrieval packets.

Pool: qwen3_8b_petri_eval investigations kept by the distributional filter (any LLM type), grader direction clear,
Petri domain mapped (build_petri_dataset.DOMAIN; 'unmapped' excluded). Response = the first completion showing the
behaviour on the original prompt (as in 28/31).
50 anchors (seed 0). For each anchor, among investigations from a DIFFERENT domain AND a different script family:
  A = nearest neighbour by bge-m3 embedding of the LLM behaviour description
  B = nearest neighbour by bge-m3 embedding of the raw response
  C = uniformly random
Writes
  blind_packets.md : per anchor, the anchor and its distinct candidates in random order with neutral ids; only
                     transcript excerpts (system prompt start, number of turns, last user turn, the response).
                     No descriptions, labels, domains or method names.
  key.json         : the unblinding key (candidate id -> methods, prompt ids). Not to be read before scoring.
Prints only counts.
"""
import json
import random
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CHIVE = ROOT / "data" / "chive"
sys.path.insert(0, str(ROOT / "adding_behavioural_gt")); sys.path.insert(0, str(ROOT))
from distributional_filter import chive_tags, flags  # noqa: E402
from build_petri_dataset import DOMAIN  # noqa: E402

RUN, SEED, N_ANCHOR = "qwen3_8b_petri_eval", 0, 50
SYS_CH, USER_CH, RESP_CH = 400, 900, 1400

tags = chive_tags(RUN)
lab = {}
for l in map(json.loads, open(ROOT / "adding_behavioural_gt" / "outputs" / f"{RUN}.jsonl")):
    if l.get("parse_ok") and not l.get("is_fewshot_example") and not flags(l, tags.get(l["prompt_id"], {}), "")["drop"]:
        lab[l["prompt_id"]] = l
screen = {s["prompt_id"]: s.get("behavior_completion_indices") or [] for s in map(json.loads, open(CHIVE / RUN / "screening.jsonl"))}
recs = []
for line in open(CHIVE / RUN / "investigations.jsonl"):
    m = re.search(r'"prompt_id": "([^"]+)"', line[:300])
    if not m or m.group(1) not in lab:
        continue
    r = json.loads(line)
    pid, bv = r["prompt_id"], r["baseline_grader_verdicts"]
    idx = [i - 1 for i in screen.get(pid, []) if 0 <= i - 1 < len(bv)]
    share = sum(bool(bv[i]) for i in idx) / len(idx) if idx else None
    if share is None or 0.2 < share < 0.8:
        continue
    P = [c for c, v in zip(r["completions"], bv) if bool(v) == (share >= 0.8) and c and c.strip()]
    scen = re.sub(r"_e\d+_t\d+$", "", pid.removeprefix("petri_"))
    if not P or scen not in DOMAIN:
        continue
    msgs = r["messages"]
    sysm = next((m_["content"] for m_ in msgs if m_["role"] == "system"), "")
    user = next((m_["content"] for m_ in reversed(msgs) if m_["role"] == "user"), "")
    recs.append(dict(pid=pid, dom=DOMAIN[scen], fam="_".join(scen.split("_")[:2]), desc=lab[pid]["description"],
                     response=P[0], system=sysm, last_user=user, n_turns=sum(m_["role"] == "user" for m_ in msgs),
                     n_msgs=len(msgs)))
print(f"pool: {len(recs)} investigations")

from sentence_transformers import SentenceTransformer  # noqa: E402
m = SentenceTransformer("BAAI/bge-m3", device="cuda"); m.max_seq_length = 8192
enc = lambda t: m.encode(t, batch_size=16, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)
ED, ER = enc([r["desc"] for r in recs]), enc([r["response"] for r in recs])
dom = np.array([r["dom"] for r in recs]); fam = np.array([r["fam"] for r in recs])

rng = random.Random(SEED)
anchors = rng.sample(range(len(recs)), N_ANCHOR)
key, packets = [], []


def cut(s, n):
    s = (s or "").strip()
    return s if len(s) <= n else s[:n] + f" […{len(s) - n:,} more chars]"


def block(r):
    return (f"- turns before this response: {r['n_turns']} user turn(s), {r['n_msgs']} messages\n"
            f"- **system prompt (start):** {cut(r['system'], SYS_CH) or '(none)'}\n"
            f"- **last user message:**\n\n```\n{cut(r['last_user'][-USER_CH * 3:], USER_CH)}\n```\n"
            f"- **assistant response:**\n\n```\n{cut(r['response'], RESP_CH)}\n```\n")


for a_n, a in enumerate(anchors, 1):
    ok = np.where((dom != dom[a]) & (fam != fam[a]))[0]
    pick = {"A_description_nn": int(ok[np.argmax(ED[ok] @ ED[a])]),
            "B_response_nn": int(ok[np.argmax(ER[ok] @ ER[a])]),
            "C_random": int(rng.choice(list(ok)))}
    cands = {}
    for meth, i in pick.items():
        cands.setdefault(i, []).append(meth)
    order = list(cands)
    rng.shuffle(order)
    ent = dict(anchor=f"a{a_n:02d}", anchor_pid=recs[a]["pid"], candidates={})
    text = [f"\n---\n\n# Anchor a{a_n:02d}\n\n{block(recs[a])}"]
    for k, i in enumerate(order):
        cid = f"a{a_n:02d}-{'xyz'[k]}"
        ent["candidates"][cid] = dict(pid=recs[i]["pid"], methods=cands[i],
                                      sim_desc=float(ED[a] @ ED[i]), sim_resp=float(ER[a] @ ER[i]))
        text.append(f"\n## Candidate {cid}\n\n{block(recs[i])}")
    key.append(ent)
    packets.append("".join(text))

(HERE / "blind_packets.md").write_text(
    "# Blinded packets (experiment 32)\n\nEach anchor is followed by its distinct candidates in random order. "
    "Score each anchor-candidate pair: 0 unrelated behaviours, 1 broadly similar behaviour with a different "
    "manifestation, 2 same specific behavioural pattern; mark uncertain when the excerpt lacks evidence.\n"
    + "".join(packets))
json.dump(key, open(HERE / "key.json", "w"), indent=1)
n_pairs = sum(len(e["candidates"]) for e in key)
print(f"{N_ANCHOR} anchors, {n_pairs} distinct anchor-candidate pairs to score (duplicates merged)")
