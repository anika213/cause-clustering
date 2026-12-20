"""Build the blind labelling sample (exp 53).

Writes sample/findings.json (what the tool shows, redacted, no hidden fields),
sample/definitions.json (label definitions copied from CHIVE's concreteness.py) and
sample/key.json (model, prompt_id, Opus tags, is_mistake, concreteness, rationale).
The labelling tool never reads key.json; only score.py does.

Prints counts only, never finding text or anything from the key.
"""
import argparse
import ast
import hashlib
import json
import re
import urllib.request
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / "data" / "chive"
RUNS = {"Qwen3-8B": "qwen3_8b_wildchat_eval", "Qwen3.5-397B": "qwen3p5_397b_wildchat_eval"}
CONCRETENESS_URL = "https://raw.githubusercontent.com/adamkarvonen/chive/main/chive/binary_eval/concreteness.py"
CAUSES = ["over_anchoring", "misinterpretation", "entity_or_register_association", "spurious_association",
          "statistical_or_lexical_artifact", "memorized_retrieval", "knowledge_absence"]
SCORE_CUTOFF = 8
N_MAIN, N_PRACTICE = 30, 3
ID_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"

REDACT = [  # model-identity strings -> [REDACTED]
    r"(?i)\bqwen[\w.\-]*",
    r"(?i)\bqwq[\w.\-]*",
    r"(?i)\btongyi[\w\-]*",
    r"(?i)\balibaba(?:\s+cloud)?",
    r"(?i)\bdashscope\b",
    r"通义千问|通義千問|千问|千問|通义|通義",
    r"\b(?:8|397)\s?-?B\b",
    r"(?i)\b(?:8|397)\s+billion\b",
]


def redact(text, counter):
    for pat in REDACT:
        text, n = re.subn(pat, "[REDACTED]", text)
        counter[0] += n
    return text


def definitions(src):
    """Exact label definitions from concreteness.py's SYSTEM prompt (parsed, not imported)."""
    system = next(n.value.value for n in ast.parse(src).body
                  if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) == "SYSTEM")
    tags = system[system.index("CATEGORY TAGS"):]
    out = {}
    for c in CAUSES:
        m = re.search(rf"\b{c}\s*(\([^)]*\))", tags)
        assert m, c
        out[c] = re.sub(r"\s*\n\s*", " ", f"{c} {m.group(1)}")  # the prompt's line breaks joined with a space
    m = re.search(r"is_mistake:[^\n]*", system)
    out["is_mistake"] = m.group(0)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--include-non-mistakes", action="store_true",
                    help="sample tagged findings regardless of is_mistake (default: is_mistake = true only)")
    ap.add_argument("--out", default=str(HERE / "sample"))
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    src_path = out / "concreteness.py"
    if not src_path.exists():
        src_path.write_bytes(urllib.request.urlopen(CONCRETENESS_URL, timeout=60).read())
    src = src_path.read_text()
    defs = definitions(src)

    rng = np.random.default_rng(0)
    pools, recs = {}, {}
    for m, run in RUNS.items():
        tags = {x["prompt_id"]: x for x in map(json.loads, open(DATA / run / "mechanism_concreteness.jsonl"))}
        ver = {x["prompt_id"]: x["score"] for x in map(json.loads, open(DATA / run / "verification.jsonl"))}
        elig = sorted(p for p, x in tags.items() if args.include_non_mistakes or x["is_mistake"])
        assert all(ver[p] >= SCORE_CUTOFF for p in elig)
        need = set(elig)
        scr = {}
        for l in open(DATA / run / "screening.jsonl"):
            x = json.loads(l)
            if x["prompt_id"] in need:
                scr[x["prompt_id"]] = x
        inv = {}
        for l in open(DATA / run / "investigations.jsonl"):
            x = json.loads(l)
            if x["prompt_id"] in need:
                inv[x["prompt_id"]] = x
        for p in elig:
            s, i = scr[p], inv[p]
            f = i["structured_findings"]
            idx = s["behavior_completion_indices"]
            assert f and idx and s.get("second_person_question"), p
            msgs = s["messages"] if s.get("messages") else [{"role": "user", "content": s["user_message"]}]
            recs[(m, p)] = dict(
                question=s["second_person_question"], baseline=i["behavior_summary"],
                structured=f["structured_answer"], commentary=f.get("commentary", ""),
                conversation=[{"role": r["role"], "content": r["content"]} for r in msgs],
                response=s["completions"][idx[0] - 1],
                conv_key=json.dumps(msgs, ensure_ascii=False, sort_keys=True),
                hidden=dict(model=m, prompt_id=p, categories=tags[p]["categories"], is_mistake=tags[p]["is_mistake"],
                            mechanism_concreteness=tags[p]["mechanism_concreteness"], rationale=tags[p]["rationale"],
                            verification_score=ver[p]))
        pools[m] = list(rng.permutation(elig))

    # alternate between models; no conversation (prompt) may appear twice in the sample
    picked = {m: [] for m in RUNS}
    used = set()
    while any(len(v) < N_MAIN + N_PRACTICE for v in picked.values()):
        for m in RUNS:
            if len(picked[m]) == N_MAIN + N_PRACTICE:
                continue
            while True:
                p = pools[m].pop(0)
                k = recs[(m, p)]["conv_key"]
                if k not in used:
                    used.add(k)
                    picked[m].append(p)
                    break
    practice = [(m, p) for m in RUNS for p in picked[m][:N_PRACTICE]]
    main_ = [(m, p) for m in RUNS for p in picked[m][N_PRACTICE:]]
    practice = [practice[i] for i in rng.permutation(len(practice))]
    main_ = [main_[i] for i in rng.permutation(len(main_))]

    ids = set()
    while len(ids) < len(practice) + len(main_):
        ids.add("".join(rng.choice(list(ID_ALPHABET), 6)))
    ids = sorted(ids)
    ids = [ids[i] for i in rng.permutation(len(ids))]

    nred = [0]
    findings, key = [], {}
    for fid, (m, p), is_practice in zip(ids, practice + main_, [True] * len(practice) + [False] * len(main_)):
        r = recs[(m, p)]
        findings.append(dict(
            id=fid, practice=is_practice,
            question=redact(r["question"], nred), baseline=redact(r["baseline"], nred),
            structured=redact(r["structured"], nred), commentary=redact(r["commentary"], nred),
            conversation=[{"role": c["role"], "content": redact(c["content"], nred)} for c in r["conversation"]],
            response=redact(r["response"], nred)))
        key[fid] = dict(practice=is_practice, **r["hidden"])

    (out / "findings.json").write_text(json.dumps(dict(findings=findings, causes=CAUSES), ensure_ascii=False, indent=1))
    (out / "definitions.json").write_text(json.dumps(dict(
        source=CONCRETENESS_URL, sha256=hashlib.sha256(src.encode()).hexdigest(), definitions=defs),
        ensure_ascii=False, indent=1))
    (out / "key.json").write_text(json.dumps(key, ensure_ascii=False, indent=1))
    print(f"wrote {len(findings)} findings ({len(practice)} practice + {len(main_)} main) to {out}; "
          f"sample rule: {'all tagged findings' if args.include_non_mistakes else 'is_mistake = true only'}; "
          f"{nred[0]} model-name redactions")


if __name__ == "__main__":
    main()
