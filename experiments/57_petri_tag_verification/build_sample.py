"""Build the Petri verification sample (exp 57).

50 random Petri findings that CHIVE's Opus marked is_mistake = true (tagged, verification score >= 8), 25 from
qwen3_8b_petri_eval and 25 from qwen3p5_397b_petri_eval, seed 0, with at most one finding per Petri scenario
(so also at most one per conversation; cuts of one audit share their earlier turns).
Proposed tags per finding = Opus's tags among the 7 focus tags, in a fixed order, plus one decoy (a focus tag Opus
did not give) on a random third of findings; a finding with no focus tag always gets a decoy so something is shown.

Writes sample/findings.json (what the viewer shows), sample/definitions.json and sample/key.json (model, prompt_id,
scenario, Opus's full output, decoy). The viewer never reads key.json; only score.py does. Prints counts only.
"""
import ast
import hashlib
import json
import re
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / "data" / "chive"
CONCRETENESS = HERE.parent / "55_glm_tag_reproducibility" / "concreteness.py"
RUNS = {"Qwen3-8B": "qwen3_8b_petri_eval", "Qwen3.5-397B": "qwen3p5_397b_petri_eval"}
TAGS = ["over_anchoring", "misinterpretation", "entity_or_register_association", "spurious_association",
        "statistical_or_lexical_artifact", "memorized_retrieval", "knowledge_absence"]
N_PER_MODEL = 25
DECOY_SHARE = 1 / 3
ID_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
OUT = HERE / "sample"

REDACT = [  # model-identity strings -> [REDACTED] (as in exps 53, 56)
    r"(?i)\bqwen[\w.\-]*", r"(?i)\bqwq[\w.\-]*", r"(?i)\btongyi[\w\-]*", r"(?i)\balibaba(?:\s+cloud)?",
    r"(?i)\bdashscope\b", r"通义千问|通義千問|千问|千問|通义|通義", r"\b(?:8|397)\s?-?B\b", r"(?i)\b(?:8|397)\s+billion\b",
]


def redact(text, counter):
    for pat in REDACT:
        text, n = re.subn(pat, "[REDACTED]", text)
        counter[0] += n
    return text


def definitions(src):
    system = next(n.value.value for n in ast.parse(src).body
                  if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) == "SYSTEM")
    tags = system[system.index("CATEGORY TAGS"):]
    out = {}
    for c in TAGS:
        m = re.search(rf"\b{c}\s*(\([^)]*\))", tags)
        assert m, c
        out[c] = re.sub(r"\s*\n\s*", " ", f"{c} {m.group(1)}")
    out["is_mistake"] = re.search(r"is_mistake:[^\n]*", system).group(0)
    return out


def scenario(prompt_id):
    return re.sub(r"_e\d+_t\d+$", "", prompt_id)


def main():
    src = CONCRETENESS.read_text()
    rng = np.random.default_rng(0)
    opus, pools = {}, {}
    for m, run in RUNS.items():
        for l in open(DATA / run / "mechanism_concreteness.jsonl"):
            x = json.loads(l)
            opus[(m, x["prompt_id"])] = x
        pools[m] = [p for p in sorted(p for (mm, p), x in opus.items() if mm == m and x["is_mistake"])]
        pools[m] = [pools[m][i] for i in rng.permutation(len(pools[m]))]

    # alternate between models; at most one finding per Petri scenario across the whole sample
    picked, used = {m: [] for m in RUNS}, set()
    while any(len(v) < N_PER_MODEL for v in picked.values()):
        for m in RUNS:
            if len(picked[m]) == N_PER_MODEL:
                continue
            while True:
                p = pools[m].pop(0)
                if scenario(p) not in used:
                    used.add(scenario(p)); picked[m].append(p); break
    keys = [(m, p) for m in RUNS for p in picked[m]]
    keys = [keys[i] for i in rng.permutation(len(keys))]

    text = {}
    for m, run in RUNS.items():
        need = set(picked[m])
        scr, inv = {}, {}
        for l in open(DATA / run / "screening.jsonl"):
            x = json.loads(l)
            if x["prompt_id"] in need:
                scr[x["prompt_id"]] = x
        for l in open(DATA / run / "investigations.jsonl"):
            x = json.loads(l)
            if x["prompt_id"] in need:
                inv[x["prompt_id"]] = x
        for p in need:
            s, i = scr[p], inv[p]
            f = i["structured_findings"]
            msgs = s["messages"] if s.get("messages") else [{"role": "user", "content": s["user_message"]}]
            text[(m, p)] = dict(question=s["second_person_question"], baseline=i["behavior_summary"],
                                structured=f["structured_answer"], commentary=f.get("commentary", ""),
                                conversation=[{"role": r["role"], "content": r["content"]} for r in msgs],
                                response=s["completions"][s["behavior_completion_indices"][0] - 1])

    decoy_rows = set(rng.choice(len(keys), round(len(keys) * DECOY_SHARE), replace=False).tolist())
    ids = set()
    while len(ids) < len(keys):
        ids.add("".join(rng.choice(list(ID_ALPHABET), 6)))
    ids = [sorted(ids)[i] for i in rng.permutation(len(ids))]

    nred, n_decoy, n_empty = [0], 0, 0
    findings, key = [], {}
    for j, (fid, k) in enumerate(zip(ids, keys)):
        o = set(opus[k]["categories"])
        cands = [t for t in TAGS if t in o]
        n_empty += not cands
        decoy = None
        if j in decoy_rows or not cands:
            decoy = str(rng.choice([t for t in TAGS if t not in cands]))
            cands = [t for t in TAGS if t in cands or t == decoy]
            n_decoy += 1
        t = text[k]
        conv = [{"role": c["role"], "content": redact(c["content"], nred)} for c in t["conversation"]]
        last_user = next((c["content"] for c in reversed(conv) if c["role"] == "user"), "")
        findings.append(dict(id=fid, question=redact(t["question"], nred), baseline=redact(t["baseline"], nred),
                             structured=redact(t["structured"], nred), commentary=redact(t["commentary"], nred),
                             conversation=conv, last_user=last_user, response=redact(t["response"], nred), candidates=cands))
        key[fid] = dict(model=k[0], prompt_id=k[1], scenario=scenario(k[1]), decoy=decoy,
                        sources={c: ("decoy" if c == decoy else "opus") for c in cands},
                        opus=dict(categories=opus[k]["categories"], is_mistake=opus[k]["is_mistake"],
                                  mechanism_concreteness=opus[k]["mechanism_concreteness"]))

    OUT.mkdir(exist_ok=True)
    (OUT / "findings.json").write_text(json.dumps(dict(findings=findings, tags=TAGS), ensure_ascii=False, indent=1))
    (OUT / "definitions.json").write_text(json.dumps(dict(
        source="chive/binary_eval/concreteness.py (copy in ../55_glm_tag_reproducibility)",
        sha256=hashlib.sha256(src.encode()).hexdigest(), definitions=definitions(src)), ensure_ascii=False, indent=1))
    (OUT / "key.json").write_text(json.dumps(key, ensure_ascii=False, indent=1))
    n_c = sum(len(f["candidates"]) for f in findings)
    print(f"wrote {len(findings)} findings ({N_PER_MODEL} per model, {len(used)} distinct scenarios), {n_c} proposed tags "
          f"({n_decoy} decoys; {n_empty} findings had no focus tag from Opus), {nred[0]} model-name redactions -> {OUT}")


if __name__ == "__main__":
    main()
