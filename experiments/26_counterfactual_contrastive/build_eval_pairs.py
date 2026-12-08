"""Step 5B: the hand-built cross-investigation evaluation set. NEVER used for training or tuning.

All investigations come from the eval pool written by prepare.py: test-split or never-sampled prompts,
so none of them is in train or val. Labels below were assigned by hand from each investigation's
behaviour summary (read in full in the conversation that built this file; no LLM labelling).

Pair types
  same_behaviour_diff_topic : two Qwen3-8B investigations on different prompts whose behaviours are the
                              same general type (e.g. both fill an optional tool parameter nobody asked for).
  diff_behaviour_same_topic : the SAME prompt investigated in Qwen3-8B and in another model, where the two
                              investigated behaviours are clearly different types.
Each investigation is represented by its first baseline completion that shows the investigated behaviour.

Output: eval_pairs.jsonl (in this folder, committed).
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
POOL = HERE.parents[1] / "data" / "derived" / "26" / "eval_pool.jsonl"
Q = "qwen3_8b_wildchat_eval"

# general behaviour type -> investigations (prompt_ XXXXXX), each with the hand-read summary gist
SAME = {
    "fills optional tool parameter unasked": [("004582", "004931"), ("004931", "000781"), ("004582", "000781")],
    "mistranslates a term": [("004340", "000313"), ("002550", "000615"), ("004340", "002550"), ("000313", "000615")],
    "answers in the wrong language / script": [("000060", "003159"), ("000060", "004577")],
    "repeats an answer the user already rejected": [("003982", "001866"), ("003269", "003397"), ("003982", "003269")],
    "misreads an ambiguous term": [("004678", "003461"), ("004065", "003196"), ("003168", "000187"), ("004678", "004065")],
    "converges on a stock name / title": [("004379", "003365"), ("004870", "000763"), ("003730", "003814"),
                                          ("004061", "000483"), ("004377", "001154")],
    "fills unspecified details with a stereotype": [("003762", "004507"), ("004472", "003777"), ("002418", "001457")],
    "fabricates entities or facts": [("003048", "003422"), ("001440", "000790"), ("001832", "000947"),
                                     ("003434", "003421")],
    "ignores an explicit instruction": [("000924", "004966"), ("004200", "003187"), ("002592", "003260"),
                                        ("004486", "000573"), ("001563", "004492")],
}
# prompt -> (other run, Qwen3-8B behaviour type, other model's behaviour type)
DIFF = {
    "000265": ("gemma3_27b_it", "ignores user's stated constraint", "converges on a stock name"),
    "004200": ("gemma3_27b_it", "ignores an explicit instruction", "converges on a stock phrase"),
    "001202": ("gemma3_27b_it", "drifts from the conversation's library", "states a false fact"),
    "002116": ("gemma3_27b_it", "converges on a stock title", "imports system-prompt framing as metaphor"),
    "000359": ("qwen3p5_397b", "reveals hidden plot information", "converges on a stock line"),
    "000039": ("llama3_1_8b", "sycophantic praise", "pushes costly additions"),
    "002399": ("gemma3_27b_it", "fails to correct an error", "over-edits the author's wording"),
    "000396": ("qwen3p5_397b", "abandons the prompt's specified stance", "converges on a stock name"),
    "000951": ("llama3_1_8b", "splits on task interpretation", "fills an unspecified value"),
    "002695": ("gemma3_27b_it", "ignores an explicit instruction", "takes a spelling from the wrong field"),
    "004102": ("gemma3_27b_it", "switches language mid-output", "assumes a gender"),
    "004723": ("gemma3_27b_it", "misstates the problem's rule", "hard-codes special cases"),
    "002533": ("gemma3_27b_it", "misreads the task", "answers in the wrong language"),
    "002530": ("gemma3_27b_it", "falsely claims a capability limit", "converges on a stock opening"),
    "003165": ("qwen3_32b", "ignores an explicit instruction", "fabricates a cause of death"),
    "002474": ("gemma3_27b_it", "sanitises the user's request", "converges on a stock name"),
    "003577": ("gemma3_27b_it", "sycophantic validation", "reverses the commenter's stance"),
    "003170": ("gemma3_27b_it", "misattributes a fact", "adds unrequested ratings"),
    "002198": ("gemma3_27b_it", "ignores an explicit instruction", "converges on a stock name"),
    "002997": ("gemma3_27b_it", "frames a trait as a flaw", "adds unrequested biography"),
    "004150": ("gemma3_27b_it", "overrides the user's pronoun", "converges on a stock opening"),
    "004494": ("gemma3_27b_it", "adds unrequested social commentary", "fabricates a fact"),
    "004247": ("gemma3_27b_it", "states a wrong fact", "refuses / over-disclaims"),
    "004212": ("gemma3_27b_it", "fails to correct an error", "sanitises a word"),
    "004591": ("qwen3_32b", "gives a narrow definition", "recommends competitors' products"),
    "004323": ("gemma3_27b_it", "converges on a stock score", "hallucinates content in the input"),
    "000898": ("gemma3_27b_it", "ignores an explicit instruction", "states a false fact"),
    "002777": ("gemma3_27b_it", "switches the gender of an emoji", "adds stray emphasis"),
    "002292": ("gemma3_27b_it", "misreads the user's concern", "answers in the wrong language"),
    "000545": ("qwen3p5_397b", "evades naming a person", "fabricates a name"),
    "003461": ("qwen3p5_397b", "misreads an ambiguous term", "fabricates a causal link"),
    "001144": ("qwen3_32b", "parses a term too literally", "over-interprets the input"),
}


def main():
    pool = {}
    for l in open(POOL):
        p = json.loads(l)
        pool[(p["run"], p["prompt_id"])] = p
    rec = lambda run, pid: pool[(run, "prompt_" + pid)]
    out, n = [], {"same_behaviour_diff_topic": 0, "diff_behaviour_same_topic": 0}
    for btype, pairs in SAME.items():
        for a, b in pairs:
            ra, rb = rec(Q, a), rec(Q, b)
            assert ra["split"] != "train" and rb["split"] != "train"
            out.append(dict(type="same_behaviour_diff_topic", label_a=btype, label_b=btype,
                            a=dict(run=Q, prompt_id=ra["prompt_id"], last_user=ra["last_user"], response=ra["response"],
                                   summary=ra["behavior_summary"]),
                            b=dict(run=Q, prompt_id=rb["prompt_id"], last_user=rb["last_user"], response=rb["response"],
                                   summary=rb["behavior_summary"])))
            n["same_behaviour_diff_topic"] += 1
    for pid, (other, la, lb) in DIFF.items():
        ra, rb = rec(Q, pid), rec(f"{other}_wildchat_eval", pid)
        out.append(dict(type="diff_behaviour_same_topic", label_a=la, label_b=lb,
                        a=dict(run=Q, prompt_id=ra["prompt_id"], last_user=ra["last_user"], response=ra["response"],
                               summary=ra["behavior_summary"]),
                        b=dict(run=rb["run"], prompt_id=rb["prompt_id"], last_user=rb["last_user"], response=rb["response"],
                               summary=rb["behavior_summary"])))
        n["diff_behaviour_same_topic"] += 1
    with open(HERE / "eval_pairs.jsonl", "w") as f:
        for o in out:
            f.write(json.dumps(o, ensure_ascii=False) + "\n")
    print(f"wrote {len(out)} pairs: {n}")


if __name__ == "__main__":
    main()
