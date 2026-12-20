# 52 Which error causes become less common per prompt from Qwen3-8B to Qwen3.5-397B

## Goal

Exploratory. For CHIVE-flagged and verified errors, find which cause tags become less common per screened prompt from Qwen3-8B to Qwen3.5-397B, measured as a rate per prompt rather than a share of errors. The two models differ in size **and** generation, so nothing here says size is the cause.

## Setup

- **Data.** `qwen3_8b_wildchat_eval` and `qwen3p5_397b_wildchat_eval` from `adamkarvonen/chive-data`: `screening`, `investigations`, `verification`, `mechanism_concreteness`.
  - The local copies already matched the manifests, so nothing was downloaded.
  - Petri folders were not opened; they are kept back as a confirmation set.
- **Matching.** The same `prompt_id` always has identical `messages` in both runs (4,707 / 4,707). Each run has one prompt the other lacks, and both are dropped. Seven conversations appear twice under different IDs; they are kept as separate prompts, as in the dataset.
- **Denominator.** N = 4,707 prompts screened for both models, including those with no error.
- **Error.** A tagged investigation (`mechanism_concreteness.jsonl`) with verification `score ≥ 8` and `is_mistake = true`. Every tagged record has score ≥ 8; 3 per model with score ≥ 8 have no tags and count as no error.
- **Rates.** Errors with each tag per 1,000 prompts, plus the overall error rate.
- **Intervals.** 95% paired bootstrap over prompts: 10,000 resamples, seed 0, the same resampled prompts for both models.
- **Per tag:**
  - the rate ratio (397B / 8B) with a bootstrap interval;
  - an exact McNemar test on "this prompt has an error with this tag", with Benjamini-Hochberg run separately over the 4 main tags and over the secondary tags;
  - a relative ratio: the tag's rate ratio divided by the overall error rate ratio, with a bootstrap interval.
- **Tags.** Every tag that appears on an error.
  - Main: `over_anchoring`, `misinterpretation`, `entity_or_register_association`, `spurious_association`.
  - Secondary: the other 13.
- **Verdicts, fixed before the results:**
  - **falls:** the ratio interval is entirely below 1 and q < 0.05;
  - **rises:** entirely above 1 and q < 0.05;
  - **flat:** the interval lies within 0.8–1.25;
  - **too uncertain:** anything else.
- **Context only (not the error definition):** the same analysis for all tagged findings with score ≥ 8, regardless of `is_mistake`.

## Prompt

> I'm analysing the CHIVE dataset. I want to know which causes of error become less common in larger models, measured as a RATE PER PROMPT rather than a share of errors. This is exploratory.
> Use only qwen3_8b_wildchat_eval and qwen3p5_397b_wildchat_eval (screening, investigations, verification, mechanism_concreteness); download only what's missing; do NOT open any petri folder (confirmation set).
> Step 1: print the fields, confirm prompt matching (same prompt_id → same text, else match on conversation text), keep prompts screened for both models (N, the denominator, including no-error prompts), print a funnel per model (screened → investigated → score ≥ 8 → tagged → is_mistake), confirm mechanism_concreteness covers only score ≥ 8, then stop.
> Step 2: error = tagged investigation, score ≥ 8, is_mistake = true; errors per 1,000 screened prompts per model and tag, plus the overall error rate; 95% CIs from a paired bootstrap over prompts (10,000, seed 0).
> Step 3: Qwen3-8B vs Qwen3.5-397B per tag: rate ratio with a paired bootstrap CI; exact McNemar with BH across tags; relative ratio (tag ratio / overall ratio) with CI. Main tags: over_anchoring, misinterpretation, entity_or_register_association, spurious_association; others secondary.
> Step 4: heatmap (models × tags, per 1,000, with CIs); forest plot of rate ratios with lines at 1 and the overall ratio; CSV; one script; a short summary of which tags clearly fall, clearly don't, or are too uncertain. "Flat" only if the CI lies within 0.8–1.25; non-significant ≠ no change.
> Rules: don't change cutoffs, tags or definitions after seeing results; say "errors CHIVE flagged and verified"; don't claim size is the cause (different generations too); note if the funnel could explain the pattern.

Step 1 results were shown and approved, with the two Qwen runs only (the request said "four" but named two) and the repeated conversations kept as separate prompts.

## Results

### Funnel (N = 4,707)

| model | screened | investigated | verified | score ≥ 8 | tagged | is_mistake |
|---|---|---|---|---|---|---|
| Qwen3-8B | 4,707 | 1,735 | 1,735 | 1,320 | 1,317 | 1,137 |
| Qwen3.5-397B | 4,707 | 1,616 | 1,616 | 1,268 | 1,265 | 740 |

### Rates

![rates](rate_heatmap.png)

Errors CHIVE flagged and verified fall from **241.6 [229.2, 253.7]** to **157.2 [147.0, 167.4]** per 1,000 prompts: rate ratio **0.65 [0.60, 0.70]**, McNemar 858 vs 461 discordant prompts.

### Rate ratios (397B / 8B)

![forest](rate_ratio_forest.png)

**Main tags** (BH over these 4):

| tag | 8B per 1,000 | 397B per 1,000 | rate ratio [95% CI] | McNemar q | relative ratio [95% CI] | verdict |
|---|---|---|---|---|---|---|
| over_anchoring | 84.3 | 42.5 | **0.50** [0.43, 0.59] | < 0.001 | **0.77** [0.67, 0.89] | falls, more than errors overall |
| misinterpretation | 88.4 | 62.2 | **0.70** [0.61, 0.81] | < 0.001 | 1.08 [0.96, 1.21] | falls, like errors overall |
| spurious_association | 53.7 | 35.1 | **0.65** [0.54, 0.78] | < 0.001 | 1.00 [0.85, 1.18] | falls, like errors overall |
| entity_or_register_association | 37.4 | 42.9 | 1.15 [0.94, 1.39] | 0.18 | **1.76** [1.48, 2.11] | too uncertain; falls less than errors overall |

**Secondary tags** (BH over these 13):

| tag | 8B | 397B | rate ratio [95% CI] | q | relative ratio [95% CI] | verdict |
|---|---|---|---|---|---|---|
| known_then_fixable | 157.6 | 89.9 | 0.57 [0.51, 0.63] | < 0.001 | 0.88 [0.81, 0.94] | falls, more than overall |
| surprising_influence | 98.6 | 78.6 | 0.80 [0.70, 0.91] | 0.001 | 1.23 [1.11, 1.36] | falls, less than overall |
| hallucination | 58.2 | 33.6 | 0.58 [0.48, 0.69] | < 0.001 | 0.89 [0.75, 1.05] | falls |
| statistical_or_lexical_artifact | 54.8 | 36.1 | 0.66 [0.55, 0.79] | < 0.001 | 1.01 [0.86, 1.19] | falls |
| knowledge_absence | 33.6 | 13.2 | 0.39 [0.30, 0.51] | < 0.001 | 0.60 [0.46, 0.78] | falls, more than overall |
| code_logic_mistake | 22.9 | 7.9 | 0.34 [0.24, 0.47] | < 0.001 | 0.53 [0.37, 0.72] | falls, more than overall |
| format_or_length_artifact | 22.1 | 10.2 | 0.46 [0.32, 0.64] | < 0.001 | 0.71 [0.50, 0.98] | falls, more than overall |
| math_mistake | 3.8 | 1.5 | 0.39 [0.14, 0.80] | 0.03 | 0.60 [0.21, 1.21] | falls (18 → 7 errors; fragile) |
| memorized_retrieval | 16.8 | 15.9 | 0.95 [0.70, 1.29] | 0.88 | 1.46 [1.08, 1.97] | too uncertain; falls less than overall |
| generic_confabulation | 4.7 | 3.2 | 0.68 [0.33, 1.29] | 0.41 | 1.05 [0.52, 1.97] | too uncertain |
| spurious_correlation_no_mechanism | 0.4 | 0.0 | 0 [0, ∞] | 0.60 | | too uncertain (2 → 0) |
| other | 0.2 | 0.2 | 1.0 [0, ∞] | 1.0 | | too uncertain (1 → 1) |

No tag is **flat**: none has a rate-ratio interval inside 0.8–1.25.

### Context: the `is_mistake` step

![context forest](rate_ratio_forest_context_any_is_mistake.png)

The funnel is the same up to tagging. The score cutoff keeps 76% (8B) vs 78% (397B) of verified investigations, with similar score distributions, and tagged findings per prompt barely change. The difference is the `is_mistake` call: 86% of 8B's tagged findings are mistakes, but only 58% of 397B's.

Counting all tagged findings regardless of `is_mistake` (context, not the error definition):

| tag | ratio, errors | ratio, all tagged findings |
|---|---|---|
| all | 0.65 [0.60, 0.70] | 0.96 [0.91, 1.02] |
| over_anchoring | 0.50 | 0.56 [0.49, 0.65] |
| misinterpretation | 0.70 | 0.73 [0.64, 0.84] |
| spurious_association | 0.65 | 0.78 [0.66, 0.92] |
| entity_or_register_association | 1.15 | **1.88** [1.65, 2.16] |
| statistical_or_lexical_artifact | 0.66 | **1.45** [1.29, 1.64] |
| memorized_retrieval | 0.95 | **2.12** [1.73, 2.64] |
| surprising_influence | 0.80 | 1.03 [0.93, 1.15] |

## Interpretation

- **Errors CHIVE flagged and verified fall by about a third per prompt** (ratio 0.65 [0.60, 0.70]) from Qwen3-8B to Qwen3.5-397B. Size and generation are confounded.
- **Clearly fall:** `over_anchoring` (halves, and falls more than errors overall), `misinterpretation` and `spurious_association` (both fall in line with errors overall).
  - Among secondary tags: `knowledge_absence`, `code_logic_mistake`, `format_or_length_artifact` and `known_then_fixable` fall more than errors overall; `hallucination` and `statistical_or_lexical_artifact` fall in line; `surprising_influence` falls less.
  - `math_mistake` falls by the rule but rests on 18 → 7 errors.
- **Clearly don't fall:** no tag meets the flat rule.
  - `entity_or_register_association` (1.15 [0.94, 1.39]) and `memorized_retrieval` (0.95 [0.70, 1.29]) are too uncertain to call flat or rising.
  - But both clearly fall **less than errors overall** (relative ratio 1.76 [1.48, 2.11] and 1.46 [1.08, 1.97]). Their share of errors grows even if their rate may not.
- **Too uncertain:** `entity_or_register_association`, `memorized_retrieval`, `generic_confabulation`, and the two near-empty tags.
- **Much of the overall drop sits in one step: the `is_mistake` judgement.**
  - Counting tagged findings regardless of it, the per-prompt rate barely changes (0.96).
  - **Robust to this step:** `over_anchoring` and `misinterpretation` fall under both definitions, and `spurious_association` mostly does (0.78).
  - **Not robust:**
    - `statistical_or_lexical_artifact` falls as an error but rises as a finding (1.45).
    - The same reclassification hides an increase in `entity_or_register_association` and `memorized_retrieval` findings (≈ 1.9–2.1×).
    - These are more often judged coherent quirks rather than mistakes for 397B.
  - That judgement is a single Claude Opus call and is not validated.
- **Next:** confirm on the held-back Petri runs with the same script and definitions.
