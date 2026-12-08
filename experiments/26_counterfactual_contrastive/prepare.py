"""Step 1: data preparation for contrastive fine-tuning on CHIVE counterfactuals (Qwen3-8B WildChat).

Behaviour direction: CHIVE's grader answers a yes/no question per completion. Usually "yes" = the
investigated behaviour, but sometimes the question asks for the *correct* behaviour. Screening lists the
completions that showed the behaviour (1-BASED indices; checked: with the -1 shift, 1,514/1,736
investigations have >= 80% of them graded yes). Per investigation:
  share yes >= 0.8 -> behaviour = verdict;  <= 0.2 -> behaviour = not verdict;  otherwise dropped.

Filters: verification score >= 8; direction clear; >= 5 behaviour and >= 5 non-behaviour completions
over baseline + counterfactual prompts.
Sample 500 eligible investigations (seed 0) and split BY INVESTIGATION (= by prompt; WildChat has no
scenario field, one investigation per prompt) into train 350 / val 50 / test 100, before any triplet is built.
Per prompt version ("unit": baseline or counterfactual experiment k) keep up to 4 behaviour and 4
non-behaviour completions.

Also writes the candidate pool for the hand-built pair set (eval B): test investigations plus eligible
investigations that were NOT sampled, and other models' investigations of the same prompts.

Outputs (gitignored, under data/derived/26/): investigations.jsonl, eval_pool.jsonl. Prints statistics.
"""
import json
import random
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHIVE = ROOT / "data" / "chive"
OUT = ROOT / "data" / "derived" / "26"
OUT.mkdir(parents=True, exist_ok=True)
RUN = "qwen3_8b_wildchat_eval"
OTHER_RUNS = ["gemma3_27b_it_wildchat_eval", "llama3_1_8b_wildchat_eval", "qwen3_32b_wildchat_eval",
              "qwen3p5_397b_wildchat_eval"]
SEED, N_SAMPLE, SPLIT = 0, 500, {"train": 350, "val": 50, "test": 100}
MIN_VER, MIN_POS, MIN_NEG, KEEP_PER_UNIT = 8, 5, 5, 4


def last_user(msgs):
    return next((m["content"] for m in reversed(msgs) if m["role"] == "user"), "")


def direction(run):
    """prompt_id -> +1 (yes = behaviour), -1 (yes = correct behaviour), 0 (unclear)."""
    scr = {}
    for l in open(CHIVE / run / "screening.jsonl"):
        s = json.loads(l)
        scr[s["prompt_id"]] = s.get("behavior_completion_indices") or []
    return scr


def unit_list(r, sign):
    units = [dict(unit="baseline", edit=None, last_user=last_user(r["messages"]),
                  completions=r["completions"], verdicts=r["baseline_grader_verdicts"])]
    for e in r["experiment_log"]:
        lu = last_user(e["messages"]) if e.get("messages") else (e.get("prompt") or "")
        units.append(dict(unit=f"exp{e['exp_num']}", edit=e.get("edit_record"), last_user=lu,
                          completions=e["completions"], verdicts=e["grader_verdicts"]))
    for u in units:
        u["behaviour"] = [bool(v) if sign > 0 else (not v) for v in u["verdicts"]]
    return units


def investigations(run, ver, scr, keep_pids=None):
    for l in open(CHIVE / run / "investigations.jsonl"):
        r = json.loads(l)
        pid = r["prompt_id"]
        if keep_pids is not None and pid not in keep_pids:
            continue
        bv = r["baseline_grader_verdicts"]
        idx = [i - 1 for i in scr.get(pid, []) if 0 <= i - 1 < len(bv)]
        share = sum(bv[i] for i in idx) / len(idx) if idx else None
        sign = 1 if share is not None and share >= 0.8 else -1 if share is not None and share <= 0.2 else 0
        yield r, ver.get(pid), sign


def main():
    src = {json.loads(l)["id"]: json.loads(l)["source"] for l in open(CHIVE / RUN / "prompts.jsonl")}
    ver = {}
    for l in open(CHIVE / RUN / "verification.jsonl"):
        v = json.loads(l)
        ver[v["prompt_id"]] = v["score"]
    scr = direction(RUN)

    eligible, reasons, cache = [], Counter(), {}
    for r, v, sign in investigations(RUN, ver, scr):
        if v is None or v < MIN_VER:
            reasons["verification < 8"] += 1
            continue
        if sign == 0:
            reasons["direction unclear"] += 1
            continue
        units = unit_list(r, sign)
        npos = sum(sum(u["behaviour"]) for u in units)
        nneg = sum(len(u["behaviour"]) - sum(u["behaviour"]) for u in units)
        if npos < MIN_POS or nneg < MIN_NEG:
            reasons["< 5 behaviour or < 5 non-behaviour completions"] += 1
            continue
        eligible.append(r["prompt_id"])
        cache[r["prompt_id"]] = (r, sign, units)
    print(f"{RUN}: 1,736 investigations -> {len(eligible)} eligible; dropped: {dict(reasons)}")

    rng = random.Random(SEED)
    sample = rng.sample(sorted(eligible), N_SAMPLE)
    split, i = {}, 0
    for name, n in SPLIT.items():
        for pid in sample[i:i + n]:
            split[pid] = name
        i += n
    unsampled = [p for p in sorted(eligible) if p not in split]

    stats = Counter()
    with open(OUT / "investigations.jsonl", "w") as f:
        for pid in sample:
            r, sign, units = cache[pid]
            kept = []
            for u in units:
                pos = [j for j, b in enumerate(u["behaviour"]) if b]
                neg = [j for j, b in enumerate(u["behaviour"]) if not b]
                pick = rng.sample(pos, min(KEEP_PER_UNIT, len(pos))) + rng.sample(neg, min(KEEP_PER_UNIT, len(neg)))
                kept.append(dict(unit=u["unit"], edit=u["edit"], last_user=u["last_user"],
                                 completions=[u["completions"][j] for j in pick],
                                 behaviour=[u["behaviour"][j] for j in pick]))
                stats[(split[pid], "pos")] += sum(u["behaviour"][j] for j in pick)
                stats[(split[pid], "neg")] += sum(not u["behaviour"][j] for j in pick)
            stats[(split[pid], "units")] += len(kept)
            f.write(json.dumps(dict(prompt_id=pid, split=split[pid], source=src.get(pid), verification=ver[pid],
                                    direction=sign, behavior_summary=r["behavior_summary"],
                                    classifier_question=r["classifier_question"], units=kept)) + "\n")
    for s in SPLIT:
        print(f"  {s:<5} {SPLIT[s]} investigations, {stats[(s, 'units')]} prompt versions, "
              f"{stats[(s, 'pos')]} behaviour / {stats[(s, 'neg')]} non-behaviour completions kept; "
              f"sources {dict(Counter(src.get(p) for p in sample if split[p] == s))}")

    # ---------- eval-B candidate pool: never in train/val ----------
    pool_pids = {p for p in sample if split[p] == "test"} | set(unsampled)
    with open(OUT / "eval_pool.jsonl", "w") as f:
        n = Counter()
        for run in [RUN] + OTHER_RUNS:
            rver = {}
            for l in open(CHIVE / run / "verification.jsonl"):
                v = json.loads(l)
                rver[v["prompt_id"]] = v["score"]
            for r, v, sign in investigations(run, rver, direction(run), keep_pids=pool_pids):
                if sign == 0 or v is None or v < MIN_VER:
                    continue
                beh = [bool(x) if sign > 0 else (not x) for x in r["baseline_grader_verdicts"]]
                if not any(beh):
                    continue
                j = beh.index(True)
                f.write(json.dumps(dict(run=run, prompt_id=r["prompt_id"], split=split.get(r["prompt_id"], "unsampled"),
                                        behavior_summary=r["behavior_summary"], last_user=last_user(r["messages"]),
                                        response=r["completions"][j])) + "\n")
                n[run] += 1
    print(f"eval-B pool (test + unsampled prompts, verification >= 8): {dict(n)}")


if __name__ == "__main__":
    main()
