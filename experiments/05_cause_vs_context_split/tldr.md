# 05 · Splitting embeddings into cause and context

## Goal

Split each embedding into a **cause** part and a **context** part using only cause labels, never scenario labels. Test two ways of doing it on scenarios the method has never seen:

- **A. Remove context:** estimate a context subspace and project it out.
- **B. Keep cause:** estimate a cause subspace and keep only that. Everything orthogonal to it is the "everything else" (≈ context?) part.

## Setup

- **Data and embeddings:** same as 01 (60 toy records, all-mpnet-base-v2, `prompt + "\n\n" + response`, L2-normalised).
- **Evaluation: leave two scenarios out.**
  - Fit on 3 scenarios (36 records) and test on the other 2 (24 records = 2 scenarios × 6 causes × 2 variants). All 10 scenario pairs are folds.
  - The test set holds 2 scenarios, so context varies inside it. Holding out 1 scenario (as in 03) can't test context removal, because context is constant within a single scenario.
- **Methods** (fitted on training records and their cause labels only):

  | method | what it does | labels used |
  |---|---|---|
  | `raw` | nothing | none |
  | `oracle` | subtract each test scenario's mean (= 01) | test scenario labels (reference only) |
  | `A_remove_context` | centre training records on their cause mean; the top k PCs of what's left are the context subspace; project it out of test records | training causes |
  | `B_keep_cause` | LDA (Ledoit-Wolf shrinkage) on training causes; test records → its 5 discriminant directions | training causes |
  | `A_removed_part` | the part A projected out | training causes |
  | `B_remainder` | test record minus its projection onto the span of B's 5 directions | training causes |
  | `*_null_shuffled` | A or B fitted on shuffled cause labels (20 shuffles) | none |

- **k for A:** fixed in advance at k = 2 (3 training scenarios give about 2 context dimensions). The sweep over k = 1–30 is shown for diagnosis, not to pick the best k.
- **Metrics on the 24 test records:**
  - k-means ARI vs cause (k=6) and vs scenario (k=2), each averaged over 10 seeds (`n_init=10`).
  - 1-nearest-neighbour rate for same cause / same scenario. Chance: 3/23 = 13% and 11/23 = 48%.
  - All reported as mean ± sd over the 10 folds.
- **Run:** `python3 run.py` (needs the `cs159env` conda env; takes about 12 min, mostly the shuffled-label nulls). Writes `sweep_k.png`.

## Prompt

1. *Is there a way to get a context-agnostic split: a general "context" vector separated from the "cause", where cause can be specific (supervised)? If we can get "cause" out, then everything else would be context, does that work?*
2. *Build that.* Compare both directions (remove context vs keep cause) on held-out scenarios, with a shuffled-label null, and check whether the remainder is actually context.

## Results

| method | ARI cause | ARI scenario | NN same cause | NN same scenario |
|---|---|---|---|---|
| `raw` | 0.040 ± 0.03 | 0.815 | 25% | 93% |
| `oracle` *(uses scenario labels)* | *0.211 ± 0.07* | *−0.021* | *40%* | *43%* |
| `A_remove_context` (k=2) | 0.040 ± 0.02 | 0.823 | 27% | 94% |
| `A_null_shuffled` | 0.033 ± 0.02 | 0.823 | 25% | 94% |
| `B_keep_cause` | **0.144 ± 0.10** | 0.063 | **33%** | 56% |
| `B_null_shuffled` | 0.037 ± 0.02 | 0.115 | 18% | 63% |
| chance | 0 | 0 | 13% | 48% |

**Is the leftover part context?**

| part | ARI cause | ARI scenario | NN same cause | NN same scenario |
|---|---|---|---|---|
| `A_removed_part` (A's "context") | −0.032 | 0.049 | 9% | 60% |
| `B_remainder` (everything but B's cause part) | 0.033 | **0.826** | 23% | **94%** |

**A, sweep over k** (mean of 10 folds)

| k | ARI cause | null | NN cause | null | ARI scenario |
|---|---|---|---|---|---|
| 1 | 0.035 | 0.035 | 25% | 25% | 0.82 |
| 2 | 0.040 | 0.033 | 27% | 25% | 0.82 |
| 4 | 0.036 | 0.021 | 23% | 22% | 0.85 |
| 8 | 0.033 | 0.015 | 22% | 19% | 0.85 |
| 16 | 0.027 | 0.010 | 22% | 19% | 0.85 |
| 30 | 0.016 | 0.007 | 21% | 17% | 0.86 |

![sweep over k](sweep_k.png)

## Interpretation

- **Removing context (A) fails on new scenarios, at every k.** Scenario ARI stays at 0.82–0.86, the same as raw, and cause scores match the shuffled null.
  - The part A removes doesn't cluster by test scenario either (ARI 0.05). The context directions learned from training scenarios (say finance vs medicine vs software) are not the directions that separate the unseen ones.
  - Context isn't a shared subspace that transfers: **each new context brings its own directions.**
- **Keeping cause (B) partly works.** Cause ARI 0.14 vs null 0.04, and nearest-neighbour same-cause 33% vs null 18% (chance 13%). That's about two thirds of the oracle's ARI (0.21) without any scenario labels.
  - The fall in scenario clustering (0.82 → 0.06) is *not* evidence on its own: the shuffled null also drops it to 0.12. Squeezing any 768-dim embedding into 5 directions throws most of the context away. The cause gain over the null is the real effect.
  - Variance is high (ARI sd 0.10 over folds), so this is a modest, noisy improvement.
- **"Everything but cause" is context, but trivially.** `B_remainder` clusters by scenario as strongly as raw (0.83 vs 0.82). That's because the cause part is only 5 of 768 dimensions: removing it leaves the embedding almost unchanged, and raw embeddings are mostly context already. So the decomposition holds, but the remainder tells us nothing new.
- **Takeaway:** go after cause directly (B), not context. Cause directions carry over to new scenarios; context directions don't. The ceiling is still how well the 5 cause directions are estimated from 36 records. More labelled records per cause (e.g. CHIVE) or a less context-heavy text representation should raise it.
- *Caveat:* the toy set is balanced (every scenario has every cause), so LDA can't learn scenario as a shortcut for cause. With imbalanced data like CHIVE, B's directions could pick up scenario, and the shuffled null plus held-out scenarios will be needed to catch it.
- *Caveat:* 03's `proj_cause_loso` (similar to B, but with cause-mean directions and 4 training scenarios) got cause ARI 0.21. The setups differ (03 tests on all 60 records pooled, from 5 different fits), so the numbers aren't directly comparable.
