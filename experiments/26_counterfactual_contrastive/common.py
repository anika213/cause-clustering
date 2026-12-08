"""Shared helpers: load prepared investigations and build within-investigation triplets."""
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DERIVED = ROOT / "data" / "derived" / "26"
TRIPLETS_PER_INV = 10


def load(split=None):
    recs = [json.loads(l) for l in open(DERIVED / "investigations.jsonl")]
    return [r for r in recs if split is None or r["split"] == split]


def text_of(unit, j, variant):
    resp = unit["completions"][j]
    return resp if variant == "response" else unit["last_user"] + "\n\n" + resp


def triplets(recs, seed, variant="response", k=TRIPLETS_PER_INV):
    """Anchor: a completion showing the investigation's behaviour.
    Positive: another behaviour completion, from a DIFFERENT prompt version when one exists
              (so the pair shares behaviour but not the exact prompt).
    Negative: a non-behaviour completion from the SAME prompt version as the anchor when one exists
              ("same_prompt"), otherwise from another (minimally edited) version ("edited_prompt").
    Never crosses investigations."""
    rng = random.Random(seed)
    out = []
    for r in recs:
        U = r["units"]
        P = [(u, j) for u, unit in enumerate(U) for j, b in enumerate(unit["behaviour"]) if b]
        Nn = [(u, j) for u, unit in enumerate(U) for j, b in enumerate(unit["behaviour"]) if not b]
        for _ in range(k):
            a = rng.choice(P)
            pos_other = [p for p in P if p[0] != a[0]]
            pos = rng.choice(pos_other) if pos_other else rng.choice([p for p in P if p != a] or [a])
            neg_same = [n for n in Nn if n[0] == a[0]]
            neg, ntype = (rng.choice(neg_same), "same_prompt") if neg_same else (rng.choice(Nn), "edited_prompt")
            out.append(dict(investigation=r["prompt_id"], neg_type=ntype,
                            pos_type="other_prompt" if pos[0] != a[0] else "same_prompt",
                            anchor=text_of(U[a[0]], a[1], variant), positive=text_of(U[pos[0]], pos[1], variant),
                            negative=text_of(U[neg[0]], neg[1], variant),
                            units=(U[a[0]]["unit"], U[pos[0]]["unit"], U[neg[0]]["unit"])))
    return out
