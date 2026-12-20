"""Shared helpers for experiment 21: load pairs and activations, script-family folds, cause directions."""
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "18_qwen_activations"))
from qwen_common import LAYERS, labels, load_records  # noqa: E402,F401

CAUSES = ["over_anchoring", "misinterpretation", "entity_or_register_association",
          "statistical_or_lexical_artifact"]
SHORT = {"over_anchoring": "over-anchoring", "misinterpretation": "misinterpretation",
         "entity_or_register_association": "entity/register", "statistical_or_lexical_artifact": "stat. artifact"}
N_FOLDS = 5


def load():
    R = load_records()
    L = labels(R)
    P = [json.loads(l) for l in open(HERE / "pairs.jsonl")]
    z = np.load(HERE / "cache" / "cf_acts.npz")
    assert z["done"].all(), "extract.py has not finished"
    orig = np.load(HERE.parent / "18_qwen_activations" / "cache" / "acts.npz")["last_prompt"].copy()
    fix = np.load(HERE / "cache" / "orig_fix.npz")   # 5 originals whose turns 18 rebuilt wrongly
    orig[fix["idx"]] = fix["acts"]
    return R, L, P, z["acts"], orig


def pair_diffs(P, cf, orig, li):
    """d = h(prompt with more failure) - h(prompt with less failure), at layer index li. [pairs, 4096]"""
    rec = np.array([p["rec"] for p in P])
    sign = np.sign([p["delta"] for p in P])[:, None]
    return sign * (orig[rec, li].astype(np.float32) - cf[:, li].astype(np.float32))


def load_inert():
    IP = [json.loads(l) for l in open(HERE / "inert_pairs.jsonl")]
    z = np.load(HERE / "cache" / "inert_acts.npz")
    assert z["done"].all(), "extract_inert.py has not finished"
    return IP, z["acts"]


def corrected_diffs(P, cf, IP, ia, li):
    """d = sign * (h(inert edit) - h(effective edit)): both prompts were rewritten by the investigator, so the
    'was edited' signal cancels and what is left is the difference in failure. Only pairs whose finding has an
    inert edit. Returns (kept pair mask, [kept pairs, 4096])."""
    inert = {}
    for j, p in enumerate(IP):
        inert.setdefault(p["rec"], []).append(ia[j, li].astype(np.float32))
    inert = {k: np.mean(v, 0) for k, v in inert.items()}
    keep = np.array([p["rec"] in inert for p in P])
    sign = np.sign([p["delta"] for p in P])
    D = np.stack([sign[j] * (inert[P[j]["rec"]] - cf[j, li].astype(np.float32)) for j in np.where(keep)[0]])
    return keep, D


def finding_means(P, D, n_rec):
    """Average each finding's pair differences. Returns (finding indices, [findings, 4096])."""
    rec = np.array([p["rec"] for p in P])
    ids = np.unique(rec)
    return ids, np.stack([D[rec == i].mean(0) for i in ids])


def family_folds(fam, seed=0):
    """Assign script families to N_FOLDS folds of roughly equal size (largest family first)."""
    rng = np.random.default_rng(seed)
    fams, counts = np.unique(fam, return_counts=True)
    order = sorted(rng.permutation(len(fams)), key=lambda j: -counts[j])
    size = np.zeros(N_FOLDS)
    fold_of = {}
    for j in order:
        k = int(np.argmin(size))
        fold_of[fams[j]] = k
        size[k] += counts[j]
    return np.array([fold_of[f] for f in fam])


def unit(v):
    return v / np.linalg.norm(v)


def directions(Dbar, cause, train):
    """Directions fitted on training findings only.
    generic: unit mean of all difference vectors; shift = mean projection on it.
    per cause: unit mean of that cause's difference vectors; shift = mean projection on it."""
    out = {}
    g = Dbar[train].mean(0)
    out["generic"] = (unit(g), float((Dbar[train] @ unit(g)).mean()))
    for c in CAUSES:
        m = train & (cause == c)
        v = unit(Dbar[m].mean(0))
        out[c] = (v, float((Dbar[m] @ v).mean()))
    return out
