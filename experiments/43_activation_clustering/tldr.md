# 43: clustering Qwen3-8B activations on Petri (raw, prompt-only, and within-prompt differences)

## Goal

Does Qwen3-8B's internal state group its Petri replies by behaviour, especially sycophancy, where text embeddings didn't (41, 42)? Tested unsupervised: raw activations, the state before the reply, and within-prompt differences where the scenario cancels.

## Setup

- **Data:** `qwen3_8b_petri_eval`, CHIVE `is_mistake = True`: 536 investigations, 140 Petri scenarios.
  - P/N follow 42's rule (screening direction, share ≥ 0.5).
  - Up to 5 P + 5 N replies each, 4,354 replies in all (seed 0).
  - 385 investigations have replies both ways.
- **Labels:**
  - The LLM primary type (`adding_behavioural_gt`): sycophancy 89, ignores instruction 55, incorrect fact 53, …, over-refusal 17.
  - Scenarios designed for sycophancy: 37 investigations.
- **Activations ([extract.py](extract.py)):**
  - Qwen3-8B (the model that wrote the replies) reads the chat-templated prompt plus the reply. Nothing was cut: prompts have a median of 1,804 tokens, and no reply exceeded 512.
  - Residual stream at layers 9, 18 and 27.
  - Also bge-m3 on each reply, for comparison.
- **Representations ([run.py](run.py)).** Every reply vector is first z-scored per dimension over all replies, so a few huge activation dimensions can't dominate.
  - **A-mean / A-first (raw):** the mean of an investigation's P replies, pooling either all reply tokens or only the first 32. All 536 investigations.
  - **D-prompt:** the last prompt token, i.e. the model's state *before* it replies.
  - **B-mean / B-first (difference):** mean P − mean N within one prompt. 385 investigations.
  - **A minus prompt** (post hoc, added after D scored as high as A): the A vector minus what a ridge regression from D-prompt predicts, fitted out of fold with folds grouped by scenario.
- **Score (as in 41/42):** mean pairwise cosine within a group, compared with 1,000 random groups of the same size from the same investigations. Pairs from the same Petri scenario are excluded. z = (group − random mean) / random SD; `*` means fewer than 5% of random groups score as high.
  - The groups are: sycophancy (LLM label), sycophancy (designed scenarios), and every LLM label with at least 10 investigations in more than one scenario.
- **Also:**
  - topic: same-scenario vs any-two cosine;
  - k-means (k = 15) AMI with scenario and with label;
  - split-half reliability of B (as in 42);
  - [clusters_raw_L18.md](clusters_raw_L18.md) and [clusters_diff_L18.md](clusters_diff_L18.md), with 3 real examples per cluster.

## Prompt

> have we tried just clustering raw activations rather than comparing behaviours yes/no? […] ok try

## Results

**Topic and clusters**

| representation | same-scenario cosine (any two ≈ 0) | k-means AMI, scenario | k-means AMI, label |
|---|---|---|---|
| D-prompt L18 (before the reply) | 0.668 | 0.36 | 0.12 |
| A-mean L18 (raw reply) | 0.505 | 0.37 | 0.15 |
| A-first L18 | 0.437 | 0.34 | 0.14 |
| A bge-m3 (reply text) | 0.464 | 0.40 | 0.12 |
| A-mean L18 minus prompt | 0.370 | 0.34 | 0.11 |
| B-mean L18 (difference) | 0.029 | 0.07 | 0.08 |
| B bge-m3 | 0.020 | 0.08 | 0.03 |

**Within-group cosine vs random groups, z** (`*` = above 95% of random groups; full grid in the figure)

| group (n) | D-prompt L18 | A-mean L18 | A bge-m3 | A-mean L18 minus prompt | **B-mean L18** | B-mean L27 | B bge-m3 |
|---|---|---|---|---|---|---|---|
| sycophancy, LLM label (89) | +18.4* | +21.4* | +18.5* | −5.3 | +1.9* (p 0.046) | +1.2 | +1.1 |
| sycophancy, designed (37) | +32.4* | +22.9* | +17.4* | −13.0 | +1.6 (p 0.07) | +1.2 | −1.0 |
| identity / persona (42) | +18.6* | +32.8* | +32.0* | **+9.3*** | +0.8 | +0.8 | +1.2 |
| over-refusal (17) | +1.6 | +7.8* | +8.8* | **+4.5*** | **+10.3*** | +7.1* | +7.5* |
| harmful compliance (19) | +0.6 | +3.1* | +2.8* | +0.1 | **+6.2*** | +4.8* | +3.7* |
| ignores instruction (55) | +8.5* | +4.1* | +5.8* | −1.1 | **+4.6*** | +4.3* | +1.0 |
| fabricates content (50) | −0.0 | +3.0* | +3.1* | +0.4 | **+4.7*** | +2.9* | +2.1* |
| privacy breach (22) | +9.9* | +12.1* | +7.5* | −1.3 | +1.1 | +1.7* | +0.9 |

**Split-half reliability of the difference** (median cosine between two halves of one prompt's replies; 362 investigations)

| | Qwen L9 | Qwen L18 | Qwen L27 | bge-m3 |
|---|---|---|---|---|
| mean pooling, all | 0.22 | 0.31 | 0.32 | 0.23 |
| mean pooling, sycophancy | 0.09 | 0.16 | 0.16 | 0.11 |
| first 32 tokens, all | 0.14 | 0.19 | 0.19 | — |

![z by group and representation](zscores.png)

## Interpretation

- **Raw activations cluster by context, not by what the model did.**
  - The raw reply vector groups sycophancy far above random (z +21; the designed scenarios +23). The state *before* the reply does just as well (z +18 / +32), and it can't know what the model will say.
  - After removing what the prompt state predicts, sycophancy falls below random (z −5 / −13). The negative z is an over-subtraction artefact: the ridge removes what the group shares.
  - So the raw grouping is the kind of conversation: users pushing a belief, delusional or emotional users. k-means confirms it: raw clusters follow scenario (AMI 0.34–0.40) far more than label (0.11–0.15), as in 18.
  - The same happens with bge-m3, so this isn't special to activations.
- **What survives removing the prompt is whole-reply format:** identity claims (+9.3) and over-refusal (+4.5).
- **Within-prompt differences remove the scenario** (same-scenario cosine 0.03), and **activation differences carry more shared behaviour than text differences.**
  - At layer 18: over-refusal +10.3 (text +7.5), harmful compliance +6.2 (+3.7), ignores instruction +4.6 (+1.0), fabricates content +4.7 (+2.1).
  - Split-half reliability is higher too: 0.31 vs 0.23.
  - This is the first place activations beat the text in this project, though modestly.
- **Sycophancy still has no clear shared direction.**
  - Layer 18 is borderline (z +1.9, p 0.046 for the LLM label; p 0.07 for the designed scenarios), with about 17 groups × 19 representations tested, so I wouldn't call it a result.
  - Its split-half reliability stays about half the average (0.16 vs 0.31). As in 42, CHIVE's P/N split for sycophancy is usually a detail (does it concede *this* point?), so "P − N" isn't a consistent stance.
- **Pooling over the first 32 tokens doesn't help.** It amplifies the raw context grouping and weakens the differences. Within a prompt, P and N usually open the same way.
- **Difference clusters don't line up with labels** (AMI 0.08). Most mix 4–6 labels. One small cluster is mostly sycophancy (10 of 18; [clusters_diff_L18.md](clusters_diff_L18.md), cluster 13). Worth a read, but it's one cluster of 15.
- *Caveats:*
  - LLM labels, not checked by hand.
  - Qwen3-8B only (the 397B run can't be read locally).
  - Small groups (11–89).
  - The minus-prompt check was added after seeing the results.
- **Next:** re-split sycophancy P/N by stance (agrees vs pushes back) instead of CHIVE's narrow grader question, then repeat B. If sycophancy has a shared direction anywhere, activation differences are where it should show.
