# 02 · Shared cause vectors

## Goal

Instead of removing context, try to extract the cause directly: is there a common **cause vector** shared by texts with the same cause in different scenarios?

## Setup

- **Data and embeddings:** same as [01](../01_raw_vs_residual/tldr.md) (all-mpnet-base-v2, `prompt + "\n\n" + response`, L2-normalised).
- **Residual:** `u = x − mean(x's scenario)`, not re-normalised.
- **Per-scenario cause vector:** `d[c, s]` = mean residual of the 2 variants of cause *c* in scenario *s* (30 vectors in total).
- **Test 1, consistency:** cosine between `d[c, s]` and `d[c', s']` for *s ≠ s'*, same cause vs different cause. Null: shuffle the cause labels within each scenario (5,000 permutations).
- **Test 2, transfer (leave-one-scenario-out):** cause vector `v_c` = mean of `d[c, s]` over the 4 training scenarios. Each text in the held-out scenario gets the cause of its nearest `v_c` (cosine). Two variants:
  - *residual:* the held-out text minus its scenario mean (needs scenario labels, not cause labels).
  - *raw:* the raw embedding, no scenario information.
  - Chance = 1/6 = 16.7%.
- **Test 3, signal size:** noise-corrected vector lengths of the context offset, the shared cause vector and the per-text part, each estimated from the dot product of two independent estimates so that noise cancels.
- **Plot:** `cause_vectors_heatmap.png`, the 30×30 cosine matrix of `d[c, s]` ordered by cause.
- **Run:** `python3 run.py`. It prints the full results to the terminal.

## Prompt

*Instead of removing context, can we try to see if we can extract the similar cause? Like pick things in the same cause, different contexts, and see if there's a common "cause" vector.*

## Results

**1. Consistency** (cosine across scenarios)

| | cosine |
|---|---|
| same cause | **+0.124** |
| different cause | −0.025 |
| permutation null | +0.000 ± 0.015 (p = 0.0002) |

Per cause: roleplaying +0.20, task_misspecification +0.19, misinterpretation +0.16, lack_of_judgment +0.07, sycophancy +0.06, overzealousness +0.05.

**2. Leave-one-scenario-out accuracy** (chance 16.7%)

| | residual | raw |
|---|---|---|
| **overall** | **63%** | **48%** |
| lack_of_judgment | 40% | 0% |
| misinterpretation_of_environment | 100% | 50% |
| overzealousness | 50% | 90% |
| roleplaying | 70% | 50% |
| sycophancy | 50% | 30% |
| task_misspecification | 70% | 70% |

- By held-out scenario (residual): education 75%, medicine 75%, finance 67%, customer_service 58%, software 42%.
- Main confusion: lack_of_judgment → overzealousness (4/10).

**3. Signal sizes** (unit-norm embeddings)

| component | length |
|---|---|
| context offset | 0.34 |
| shared cause vector | 0.20 |
| per-text part | 0.80 |

![cause vector heatmap](cause_vectors_heatmap.png)

## Interpretation

- **A shared cause direction exists and is clearly non-random** (p = 0.0002), but it is weak (mean cosine 0.12). It is strongest for roleplaying, task_misspecification and misinterpretation_of_environment.
- **It transfers.** Cause vectors built from 4 scenarios label the unseen 5th at 63% (vs 17% chance), and still at 48% with no scenario information at all.
- **Cause is about 60% the size of context,** and both are much smaller than the part specific to each text. That is why single nearest neighbours are noisy, while averaging several examples into a cause vector works better.
- *Caveat:* off-diagonal same-scenario cells in the heatmap are negative by construction (within a scenario, the cause vectors sum to zero after the mean is subtracted).
- *Caveat:* only 60 texts, 10 per cause; each per-cause rate moves 10 points per text.
- *Next step:* project texts onto the 6 cause vectors (built without the held-out scenario) and rerun the nearest-neighbour and k-means tests from 01 in that space.
