"""Build the human-verification sample (exp 56).

50 findings from exp 55's 200 (Opus is_mistake = true, Qwen WildChat, score >= 8), each with Opus (CHIVE) and
GLM 5.3 (exp 55) tags:
  - 25 random
  - 25 from the remaining 175 where Opus and GLM disagree on a focus tag or on is_mistake, sampled with weight
    1 + 2 * [disagree on statistical_or_lexical_artifact] + 2 * [GLM says not a mistake]
Candidate tags shown per finding = every focus tag Opus or GLM gave, in a fixed order, without saying who gave it,
plus one decoy (a focus tag neither gave) on a random third of findings. Display order is shuffled.

Writes sample/findings.json (what the viewer shows; no sources), sample/definitions.json and sample/key.json
(model, prompt_id, group, who gave each candidate, decoy flags, both taggers' full outputs). The viewer never
reads key.json; only score.py does. Prints counts only.
"""
import ast
import hashlib
import json
import re
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / "data" / "chive"
EXP55 = HERE.parent / "55_glm_tag_reproducibility"
EXP53_KEY = HERE.parent / "53_blind_labelling" / "sample" / "key.json"
RUNS = {"Qwen3-8B": "qwen3_8b_wildchat_eval", "Qwen3.5-397B": "qwen3p5_397b_wildchat_eval"}
TAGS = ["over_anchoring", "misinterpretation", "entity_or_register_association", "spurious_association",
        "statistical_or_lexical_artifact", "memorized_retrieval", "knowledge_absence"]
N_RANDOM, N_DISAGREE = 25, 25
DECOY_SHARE = 1 / 3
ID_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
OUT = HERE / "sample"

REDACT = [  # model-identity strings -> [REDACTED] (as in exp 53)
    r"(?i)\bqwen[\w.\-]*", r"(?i)\bqwq[\w.\-]*", r"(?i)\btongyi[\w\-]*", r"(?i)\balibaba(?:\s+cloud)?",
    r"(?i)\bdashscope\b", r"通义千问|通義千問|千问|千問|通义|通義", r"\b(?:8|397)\s?-?B\b", r"(?i)\b(?:8|397)\s+billion\b",
]


def redact(text, counter):
    for pat in REDACT:
        text, n = re.subn(pat, "[REDACTED]", text)
        counter[0] += n
    return text


def definitions(src):
    """Exact definitions from concreteness.py's SYSTEM prompt (line breaks joined with a space)."""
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


def main():
    src = (EXP55 / "concreteness.py").read_text()
    keys = [tuple(k) for k in json.loads((EXP55 / "raw" / "sample.json").read_text())]
    assert len(keys) == 200
    sealed = {(v["model"], v["prompt_id"]) for v in json.loads(EXP53_KEY.read_text()).values()}
    assert not set(keys) & sealed
    opus = {(m, x["prompt_id"]): x for m, run in RUNS.items()
            for x in map(json.loads, open(DATA / run / "mechanism_concreteness.jsonl"))}
    glm = {}
    for line in open(EXP55 / "raw" / "glm_outputs.jsonl"):  # the full run appends to this file; skip a partial last line
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        glm[(r["model"], r["prompt_id"])] = r
    assert all(k in glm and glm[k]["valid"] for k in keys)

    def disagreement(k):
        o, g = set(opus[k]["categories"]), set(glm[k]["categories"])
        tag_dis = any((t in o) != (t in g) for t in TAGS)
        stat = ("statistical_or_lexical_artifact" in o) != ("statistical_or_lexical_artifact" in g)
        im = glm[k]["is_mistake"] is False
        return tag_dis or im, stat, im

    rng = np.random.default_rng(0)
    rand_idx = sorted(rng.choice(len(keys), N_RANDOM, replace=False))
    random_keys = [keys[i] for i in rand_idx]
    rest = [k for k in keys if k not in set(random_keys)]
    pool = [k for k in rest if disagreement(k)[0]]
    w = np.array([1 + 2 * disagreement(k)[1] + 2 * disagreement(k)[2] for k in pool], float)
    dis_keys = [pool[i] for i in rng.choice(len(pool), N_DISAGREE, replace=False, p=w / w.sum())]
    picked = [(k, "random") for k in random_keys] + [(k, "disagreement") for k in dis_keys]
    picked = [picked[i] for i in rng.permutation(len(picked))]

    # candidates + decoys
    decoy_rows = set(rng.choice(len(picked), round(len(picked) * DECOY_SHARE), replace=False).tolist())
    ids = set()
    while len(ids) < len(picked):
        ids.add("".join(rng.choice(list(ID_ALPHABET), 6)))
    ids = [sorted(ids)[i] for i in rng.permutation(len(ids))]

    # display text
    need = {m: {p for (mm, p), _ in picked if mm == m} for m in RUNS}
    text = {}
    for m, run in RUNS.items():
        scr, inv = {}, {}
        for l in open(DATA / run / "screening.jsonl"):
            x = json.loads(l)
            if x["prompt_id"] in need[m]:
                scr[x["prompt_id"]] = x
        for l in open(DATA / run / "investigations.jsonl"):
            x = json.loads(l)
            if x["prompt_id"] in need[m]:
                inv[x["prompt_id"]] = x
        for p in need[m]:
            s, i = scr[p], inv[p]
            f = i["structured_findings"]
            msgs = s["messages"] if s.get("messages") else [{"role": "user", "content": s["user_message"]}]
            text[(m, p)] = dict(question=s["second_person_question"], baseline=i["behavior_summary"],
                                structured=f["structured_answer"], commentary=f.get("commentary", ""),
                                conversation=[{"role": r["role"], "content": r["content"]} for r in msgs],
                                response=s["completions"][s["behavior_completion_indices"][0] - 1])

    nred = [0]
    findings, key = [], {}
    n_decoy = 0
    for j, (fid, (k, group)) in enumerate(zip(ids, picked)):
        o, g = set(opus[k]["categories"]), set(glm[k]["categories"])
        cands = [t for t in TAGS if t in o or t in g]
        decoy = None
        if j in decoy_rows or not cands:   # every finding shows at least one tag
            decoy = str(rng.choice([t for t in TAGS if t not in cands]))
            cands = [t for t in TAGS if t in cands or t == decoy]
            n_decoy += 1
        t = text[k]
        findings.append(dict(id=fid, question=redact(t["question"], nred), baseline=redact(t["baseline"], nred),
                             structured=redact(t["structured"], nred), commentary=redact(t["commentary"], nred),
                             conversation=[{"role": c["role"], "content": redact(c["content"], nred)} for c in t["conversation"]],
                             response=redact(t["response"], nred), candidates=cands))
        key[fid] = dict(model=k[0], prompt_id=k[1], group=group, decoy=decoy,
                        sources={c: ("decoy" if c == decoy else "both" if (c in o and c in g) else "opus" if c in o else "glm")
                                 for c in cands},
                        opus=dict(categories=opus[k]["categories"], is_mistake=opus[k]["is_mistake"]),
                        glm=dict(categories=glm[k]["categories"], is_mistake=glm[k]["is_mistake"]))

    OUT.mkdir(exist_ok=True)
    (OUT / "findings.json").write_text(json.dumps(dict(findings=findings, tags=TAGS), ensure_ascii=False, indent=1))
    (OUT / "definitions.json").write_text(json.dumps(dict(
        source="chive/binary_eval/concreteness.py (copy in ../55_glm_tag_reproducibility)",
        sha256=hashlib.sha256(src.encode()).hexdigest(), definitions=definitions(src)), ensure_ascii=False, indent=1))
    (OUT / "key.json").write_text(json.dumps(key, ensure_ascii=False, indent=1))
    n_c = sum(len(f["candidates"]) for f in findings)
    print(f"wrote {len(findings)} findings ({N_RANDOM} random + {N_DISAGREE} disagreement, shuffled; disagreement pool "
          f"{len(pool)}), {n_c} candidate tags to check ({n_decoy} decoys), {nred[0]} model-name redactions -> {OUT}")


if __name__ == "__main__":
    main()
