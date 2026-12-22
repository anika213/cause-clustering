# 65 Error profiles on Petri: Qwen3-8B vs Qwen3.5-397B

## Goal

Repeat exp 60's size contrast (Qwen3-8B → Qwen3.5-397B) on Petri audits, which are the only two models with Petri runs. Does the WildChat split hold, with fewer over_anchoring and knowledge_absence errors and relatively more entity_or_register and memorized_retrieval?

## Setup

- **Data:** `qwen3_8b_petri_eval` and `qwen3p5_397b_petri_eval`. The 50 prompts in the user's unfinished exp 57 verifier sample are left out for both models.
- **Error:** a tagged finding, verification score ≥ 8, `is_mistake = true` (CHIVE's Opus tags), as in exp 60.
  - Tags: the 6 that reproduce between Opus and GLM (exp 55); `statistical_or_lexical_artifact` dropped.
- **Two measures:**
  - share of each model's errors with each tag (tags overlap);
  - errors with each tag per 1,000 of that model's screened Petri prompts.
- **Not paired by prompt.** In Petri the auditor adapts to each model, so a prompt_id is a different conversation for each model.
  - Both models ran the same audit scenarios, so **95% CIs come from a cluster bootstrap over Petri scenarios**, the same draw for both models (10,000 resamples). There are 172 scenarios, 170 screened for both.
  - Tests: Fisher's exact test per tag on shares (of errors) and on rates (per screened prompt), with Benjamini-Hochberg over the 6 tags. Fisher treats prompts as independent, which overstates certainty inside a scenario, so the bootstrap CIs are the primary measure.
- **Checks:**
  - only the 170 shared scenarios;
  - shares standardised to the pooled mix of Petri setting domains (the draft mapping in `build_petri_dataset.py`);
  - **without the `is_mistake` filter** (`--all-findings`), as the user asked for in exp 60.
- **WildChat comparison:** the same contrast from exp 60's `contrasts.csv`, with the same filter.

## Prompt

> wait so on PETRI can you do the heatmap thign which shows us how errors are changing between models?

After a plan noting only two Petri models: "yes go ahead".

## Results

**Funnel** (exp 57 prompts left out):

| | screened | investigated | score ≥ 8 | tagged | mistake | % tagged called mistake |
|---|---|---|---|---|---|---|
| Qwen3-8B | 1,988 | 829 (42%) | 587 | 586 | 499 | 85% |
| Qwen3.5-397B | 1,674 | 513 (31%) | 377 | 377 | 242 | 64% |

Two steps lose more of 397B's prompts: screening sends fewer to investigation (31% vs 42%), and Opus calls fewer tagged findings mistakes (64% vs 85%). After investigation, the share reaching score ≥ 8 and being tagged is the same (71–73%).

![profiles](profile_heatmap.png)

**397B / 8B, errors (is_mistake = true)** per 1,000 screened prompts:

| tag | 8B | 397B | rate ratio [95% CI] | relative to overall | share 8B → 397B | WildChat ratio (exp 60) |
|---|---|---|---|---|---|---|
| all errors | 251 | 145 | **0.58 [0.49, 0.67]** | | | 0.64 |
| over_anchoring | 149 | 82 | **0.55 [0.44, 0.68]** | 0.95 [0.83, 1.08] | 59% → 57% | 0.50 |
| misinterpretation | 64 | 32 | **0.50 [0.35, 0.67]** | 0.86 [0.64, 1.12] | 25% → 22% | 0.71 |
| knowledge_absence | 8.6 | 3.0 | 0.35 [0.07, 0.85] | 0.61 [0.13, 1.46] | 3% → 2% | 0.39 |
| spurious_association | 16 | 12 | 0.74 [0.38, 1.33] | 1.29 [0.68, 2.25] | 6% → 8% | 0.63 |
| memorized_retrieval | 7.5 | 15 | **1.98 [1.09, 3.86]** | **3.44 [1.93, 6.53]** | **3% → 10%** (q 0.001) | 0.96 |
| entity_or_register | 44 | 32 | 0.72 [0.51, 1.03] | 1.26 [0.91, 1.76] | 17% → 22% | 1.20 |

Bold = the CI excludes 1, or the share differs at BH q < 0.05. On rates, Fisher + BH gives q < 0.05 for over_anchoring and misinterpretation only; memorized_retrieval and knowledge_absence are at q ≈ 0.06.

![forest](rate_ratio_forest.png)

**Without the `is_mistake` filter** (all tagged findings):

| tag | rate ratio [95% CI] | relative to overall | share 8B → 397B (BH q) | WildChat ratio |
|---|---|---|---|---|
| all findings | **0.76 [0.67, 0.86]** | | | 0.96 |
| over_anchoring | **0.61 [0.49, 0.74]** | **0.79 [0.68, 0.92]** | 56% → 44% (0.002) | 0.56 |
| misinterpretation | **0.52 [0.38, 0.69]** | **0.68 [0.51, 0.89]** | 23% → 16% (0.010) | 0.74 |
| knowledge_absence | 0.42 [0.12, 1.00] | 0.55 [0.16, 1.29] | 3% → 2% | 0.39 |
| spurious_association | 0.74 [0.38, 1.33] | 0.97 [0.50, 1.73] | 5% → 5% | 0.76 |
| memorized_retrieval | **2.42 [1.55, 4.47]** | **3.16 [2.00, 5.90]** | 5% → 16% (< 0.001) | 2.16 |
| entity_or_register | 1.10 [0.84, 1.44] | **1.44 [1.13, 1.86]** | 20% → 29% (0.004) | 1.95 |

![forest, all findings](rate_ratio_forest_allfindings.png)

Share of tagged findings that Opus calls a mistake:

| | all | over_anchoring | misinterpretation | memorized_retrieval | entity_or_register |
|---|---|---|---|---|---|
| Qwen3-8B | 85% | 91% | 95% | 52% | 73% |
| Qwen3.5-397B | 64% | 82% | 90% | 42% | 48% |

**Checks:**
- **Shared scenarios only (170):** every ratio is within 0.01 of the main table.
- **Domain mix:** 397B's errors come more from AI-self scenarios (40% vs 32%) and fewer from workplace-agent ones (15% vs 25%). Standardising to the pooled domain mix moves every share by ≤ 1.9 pp.

## Interpretation

- **The main WildChat pattern replicates on Petri.** Per screened prompt, 397B makes about 40% fewer errors CHIVE flagged and verified (0.58; WildChat 0.64). over_anchoring and misinterpretation fall clearly, and knowledge_absence falls too, though with only 17 vs 5 errors.
- **memorized_retrieval is the one cause that grows, and on Petri it grows even among mistakes.** It roughly doubles per prompt (1.98) and its share of errors goes from 3% to 10%. On WildChat it only rose once the `is_mistake` filter was removed (×2.16), because Opus called most of 397B's memorized findings non-mistakes there. On Petri it rises either way (×2.42 unfiltered).
- **entity_or_register falls per prompt on Petri among mistakes** (0.72, CI just touching 1), unlike WildChat (1.20). Its share still grows relative to other causes (17% → 22% of errors; unfiltered 20% → 29%, q 0.004). So it holds up better than other causes as the model grows, but on Petri it doesn't increase outright. Opus calls fewer than half of 397B's entity findings mistakes (48% vs 73%), as on WildChat.
- **The filter matters less here than on WildChat, but in the same direction.** Without it the profile split is sharper (over_anchoring and misinterpretation shares fall significantly; entity and memorized shares rise). Unlike WildChat, 397B also has fewer tagged findings overall (0.76 vs 0.96), mostly because the screener sent fewer of its Petri prompts to investigation (31% vs 42%).
- **For exp 52's question** (which causes become less common per prompt): over_anchoring and misinterpretation fall on both datasets. entity_or_register "falls less than errors overall" on both (relative 1.26 here, 1.76 on WildChat), though neither CI on its own excludes 1 among mistakes. This is unpaired and weaker than exp 52's prompt-paired test.
- **Caveats:**
  - Two models only.
  - Size and generation are confounded (Qwen3 vs Qwen3.5).
  - The auditor adapts to each model, so the conversations differ even within a scenario.
  - Tags are a single Opus call per finding (GLM reproduces the six used here on WildChat, κ ≥ 0.64; not checked on Petri).
  - knowledge_absence and memorized_retrieval rest on 5–25 errors per model.

## Files

- `run.py` (`analyse`, `analyse --all-findings`).
- `profile_heatmap.png` and `rate_ratio_forest.png`, each with an `_allfindings` version.
- `funnel.csv`, `profiles*.csv`, `contrast*.csv` (with the WildChat columns), `contrast_shared_scenarios*.csv`, `domain_mix*.csv`, `profiles_domain_standardised*.csv`, `kept_as_mistake_by_tag.csv`.
- `raw/analyse*.txt`.
