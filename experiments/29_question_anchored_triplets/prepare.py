"""Step 1: attach the investigator QUESTION to experiment 26's 500 investigations (same split, same completions).

The question is CHIVE's `question` field ("Why does the model ...?"), written by the investigator before any
counterfactual experiments. It is used only as the training anchor; at inference only completions are embedded.
Writes data/derived/29/questions.json (prompt_id -> question) and prints how many investigations have prompt
versions containing both behaviour (P) and non-behaviour (N) completions, which same-prompt triplets need.
"""
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
D26, OUT = ROOT / "data" / "derived" / "26", ROOT / "data" / "derived" / "29"
OUT.mkdir(parents=True, exist_ok=True)
RUN = "qwen3_8b_wildchat_eval"  # experiment 26's run

recs = [json.loads(l) for l in open(D26 / "investigations.jsonl")]
want = {r["prompt_id"] for r in recs}
q = {}
for line in open(ROOT / "data" / "chive" / RUN / "investigations.jsonl"):
    m = re.search(r'"prompt_id": "([^"]+)"', line[:300])
    if m and m.group(1) in want:
        r = json.loads(line)
        q[r["prompt_id"]] = r.get("question") or ""
assert set(q) == want and all(q.values()), "missing questions"
json.dump(q, open(OUT / "questions.json", "w"), indent=1)

for split in ("train", "val", "test"):
    rs = [r for r in recs if r["split"] == split]
    mixed = [sum(1 for u in r["units"] if any(u["behaviour"]) and not all(u["behaviour"])) for r in rs]
    print(f"{split}: {len(rs)} investigations; with >= 1 prompt version holding both P and N: "
          f"{sum(m > 0 for m in mixed)}; mixed versions per investigation (median) {sorted(mixed)[len(mixed)//2]}")
print("\nexample questions:")
for r in recs[:4]:
    print(" -", q[r["prompt_id"]][:200])
