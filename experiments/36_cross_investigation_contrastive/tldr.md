# 36 Cross-investigation contrastive fine-tuning (and a check on 26's result)

## Goal

Can 26's contrastive fine-tuning be improved? 26 only ever contrasted completions **within** one investigation, so nothing pushed different investigations with the same behaviour together, and its tldr said it needed cross-investigation positives. The LLM behaviour types (`adding_behavioural_gt`) now supply those. Three steps:

0. Is 26's headline result ("fine-tuning halves the grouping by prompt version") real, or a change in the model's cosine scale?
1. Without training: do P − N difference vectors (behaviour minus no-behaviour, same prompt version) group by behaviour type across investigations? Topic should mostly cancel in the difference.
2. With training: fine-tune MiniLM with positives from **other** investigations of the same type.

## Setup

- **Data:** 26's 500 Qwen3-8B WildChat investigations, same train / val / test split (350 / 50 / 100), response text only.
- **Labels:** the LLM primary type, for investigations kept by the distributional filter (as in 33/34).
  - Only the 4 types with ≥ 10 test investigations: `fabricates_content`, `ignores_explicit_instruction`, `misinterprets_request`, `states_incorrect_fact`.
  - That leaves 234 train / 32 val / 71 test investigations.
  - 34's stable clusters cover too few of these (19 test investigations at k = 50), so they weren't used.
- **Metric:** nearest neighbour (cosine) has the same type, macro over the 4 types (chance 25%), against a 1,000-shuffle label null.
  - *Investigation level:* one vector per investigation, the mean of its P completions.
  - *Completion level:* each P completion against P completions of other investigations only.
- **Step 0:** 27's block contrast on the 100 test investigations, MiniLM before and after 26's best-on-validation fine-tune. Also reported divided by the SD of each investigation's pairwise cosines, which makes it scale-free.
- **Step 1:** frozen bge-m3 on all 335 labelled investigations (no training, so all splits are used).
  - P-mean = the investigation's mean P embedding.
  - P − N = the mean, over prompt versions that have both, of (mean P − mean N).
- **Step 2a, triplets ([run.py](run.py)):** 26's loss and settings, 10 triplets per training investigation.
  - Anchor: a P completion of A. Positive: a P completion of another investigation of the same type.
  - Negative alternates between an N completion from the anchor's prompt version and a P completion of a different type.
  - Two configs (26's spec and 26's best), each with a shuffled-type control. Epoch chosen by validation triplet accuracy.
- **Step 2b, SupCon ([run_supcon.py](run_supcon.py)):** supervised contrastive loss (τ = 0.1).
  - Each batch is 48 different training investigations, 12 per type, one random P completion each. Every same-type item counts as a positive, so all positives are cross-investigation.
  - 3 epochs × 50 batches, lr 2e-5, 256 tokens. The last epoch is kept. Shuffled-type control.
- Seed 0. Figure: [fig.py](fig.py).

## Prompt

> How can we improve [the contrastive fine-tuning result]? Brainstorm and iterate on it for a little bit.

Follow-up: "Why would it take so long? We're only doing 100 labels." Estimates were cut to about an hour, and the run was confirmed.

## Results

**Step 0: scale check** (100 test investigations, medians)

| model | prompt version > behaviour | grouping by behaviour (raw / in SDs) | grouping by prompt version (raw / in SDs) | within-investigation cosine SD | cosine between investigations |
|---|---|---|---|---|---|
| MiniLM frozen | 93% | +0.003 / +0.03 | +0.086 / **+0.76** | 0.119 | 0.050 |
| 26 fine-tune (best val) | 84% | +0.004 / +0.03 | +0.042 / **+0.31** | 0.159 | 0.325 |

**Step 1: difference vectors, frozen bge-m3** (335 investigations; NN same type, null mean / p95)

| vector | NN same type | null | fabricates | ignores instr. | misinterprets | incorrect fact |
|---|---|---|---|---|---|---|
| P-mean | **36.7%** | 24.6 / 29.1% | 30% | 26% | 48% | 43% |
| P − N | **34.3%** | 24.8 / 29.3% | 20% | 41% | 31% | 45% |

**Step 2a: triplets collapsed.** Train loss went to exactly the margin (0.200) in all four runs, meaning every anchor–positive and anchor–negative distance was equal. Validation accuracy never beat the frozen model (0.27, below 0.5, because a positive from another topic has to beat a negative from the same prompt), so the kept weights were the frozen ones. Its rows match frozen MiniLM and are left out below.

**Step 2b: SupCon, and references** (NN same type; null p95 in brackets)

| model | held-out investigations (n 71) | held-out completions | training investigations (n 234) | block: version > behaviour |
|---|---|---|---|---|
| MiniLM frozen | 36.8% (34.1) | 33.1% (32.3) | 31.7% (30.1) | 93% |
| 26 fine-tune (within-investigation) | 27.7% (33.1) | 30.0% (29.8) | 27.7% (30.4) | 84% |
| **SupCon, cross-investigation** | 33.4% (34.5) | 30.3% (31.7) | **61.0%** (30.0) | 93% |
| SupCon, shuffled types | 23.8% (32.7) | 23.3% (30.9) | 31.7% (30.0) | 92% |
| bge-m3 frozen | **42.2%** (33.7) | **38.7%** (32.0) | 31.9% (29.9) | — |

SupCon loss: 4.35 → 3.63 (real types), 4.53 → 3.81 (shuffled).

![NN same type](nn_same_type.png)

## Interpretation

- **26's headline holds, and it's stronger once scale is accounted for.**
  - Fine-tuning did change the cosine scale: investigations are much closer to each other (0.05 → 0.33), and the spread inside an investigation grew (0.12 → 0.16).
  - In SD units, the grouping by prompt version falls from 0.76 to 0.31 (−60%, against −51% raw). The grouping by behaviour stays at 0.03 SD.
  - So the slide claim stands: **fine-tuning weakens the topic grouping and doesn't create a behaviour grouping.**
- **There is a cross-investigation behaviour signal before any training, and it's small.**
  - Frozen bge-m3 puts a same-type investigation nearest 34–37% of the time, against a null p95 of 29% and chance of 25%.
  - P − N differences, where most topic should cancel, keep about the same level (34.3%). So the signal isn't only topic shared within a type.
  - The two vectors help different types: P − N is better for ignores-instruction (41% vs 26%), worse for fabricates and misinterprets.
  - It's modest. With 4 types, about two thirds of nearest neighbours still have a different type.
- **Training with cross-investigation positives memorises the training investigations.**
  - SupCon takes same-type neighbours on training investigations from 32% to 61%, while the shuffled-type control stays at 32%, so the loss does learn the types.
  - On held-out investigations it falls *below* frozen MiniLM (33.4% vs 36.8% per investigation; 30.3% vs 33.1% per completion), and inside the null band.
  - It's the same pattern as 26, 28 and 30: what separates the types in 234 training investigations is specific to those investigations and doesn't carry over.
- **Triplet loss with same-prompt negatives is the wrong objective here.** Requiring a completion from another topic to sit closer than the same prompt without the behaviour (cosine about 0.05 vs 0.8) can't be met by a small step, so the model collapses. SupCon avoids that, but meets the generalisation wall above.
- **The best encoder on held-out data is still untrained bge-m3** (42.2% / 38.7%, both above the p95).
  - Its training-set score (31.9%) is lower, so the 42% partly reflects which 71 investigations are in the test set.
  - The step 1 figure over all 335 (36.7%) is the better estimate.
- *Caveats:*
  - 71 held-out investigations; one investigation moves the macro score by 1–4 points per type.
  - One seed, one SupCon setting (no tuning, to avoid fitting to the test set).
  - Labels are one LLM's types from CHIVE's summaries, not checked by hand.
  - WildChat near-duplicate prompts (templates) were not barred; each investigation is a different prompt.
- **Next, if we continue:**
  - Train on many more investigations: all Qwen3-8B WildChat runs give about 2,700 labelled ones, against 234 here.
  - Start from bge-m3 (LoRA) instead of MiniLM.
  - Use P − N differences as the training input, so topic cancels before the encoder sees it.
