# 60: error profiles across model family, size and thinking (WildChat, 6 tags)

## Goal

How does the mix of error causes change between models of different families and sizes, and with thinking switched on? Errors are the WildChat findings CHIVE flagged and verified, tagged with the 6 tags that reproduce between Opus and GLM (exp 55).

## Setup

- **Runs:** six CHIVE WildChat runs on the same 4,714 prompts (same conversation per prompt_id, checked by `conversation_hash`): Llama 3.1 8B, Qwen3-8B, Qwen3-8B with thinking, Gemma 3 27B, Qwen3.5-397B, Qwen3.5-397B with thinking.
- **Denominator:** N = 4,625 prompts screened for all six. Exp 53's sealed sample prompts are left out for every model.
- **Error:** a tagged finding with verification score ≥ 8 and `is_mistake = true`. CHIVE's Opus tags (no GLM tags exist for Gemma, Llama or the thinking runs).
- **Two measures:**
  - **Profile:** the share of a model's errors with each tag (tags overlap).
  - **Rate:** errors with each tag per 1,000 prompts.
  - Both with a paired bootstrap over prompts (10,000 resamples, seed 0, the same resample for all six).
- **Tests:**
  - Profiles: each model vs the other five pooled (Fisher, BH over 36).
  - Planned contrasts:
    - family at 8B (Llama vs Qwen);
    - size within Qwen (8B → 397B, also a different generation);
    - thinking off → on within Qwen 8B and within 397B.
  - For each contrast: rate ratio (McNemar exact, BH over 24), the rate ratio divided by the overall error ratio ("relative"), and the share difference (Fisher, BH over 24).
- **Domain checks:**
  - Exp 58's Gemma labeller ran on the 1,237 error prompts it hadn't seen (all valid).
  - Profiles were reweighted to a common domain mix.
  - Exp 58's robust cells were re-tested per model.
- Script: `run.py` (`label` in `vllm_env`, `analyse` in `cs159env`).

## Prompt

> lets explore a couple more data analytical questions before we commit to a hypothesis: ... 2. how do aggregate error profiles change between models of different families/sizes?

Approved plan as above; the user asked to run this before exp 59.

## Results

### Funnel

| model | investigated | score ≥ 8 | tagged | called a mistake | % of tagged | errors / 1,000 prompts |
|---|---|---|---|---|---|---|
| Llama-3.1-8B | 1,716 | 1,277 | 1,275 | 1,129 | 89% | 244 |
| Qwen3-8B | 1,673 | 1,265 | 1,262 | 1,085 | 86% | 235 |
| Qwen3-8B think | 1,400 | 1,098 | 1,097 | 965 | 88% | 209 |
| Gemma-3-27B | 1,786 | 1,384 | 1,383 | 958 | 69% | 207 |
| Qwen3.5-397B | 1,560 | 1,217 | 1,214 | 699 | 58% | 151 |
| Qwen3.5-397B think | 834 | 652 | 652 | 401 | 62% | 87 |

### Profiles

![profiles](profile_heatmap.png)

![distances](profile_distance.png)

The six models form two groups by size, not by family:
- **Small:** Llama 8B, Qwen 8B, Qwen 8B think. Profiles differ by 1.4–2.3 percentage points (pp).
- **Large:** Gemma 27B, Qwen 397B, Qwen 397B think. 2.4–3.0 pp.
- **Between groups:** 3.7–6.6 pp.

Gemma (a different family) is closer to the large Qwens than to Qwen 8B or to Llama.

Differences from the other five models (BH q < 0.05):
- **Small models:** more over_anchoring (35% vs 30%) and less entity_or_register_association (15–17% vs 22%).
- **Large models:** more entity_or_register_association (26–28% vs 20%) and memorized_retrieval (Gemma 12%, 397B think 14%, vs 8%).
- **Gemma:** also more spurious_association (27% vs 22%) and less misinterpretation (32% vs 37%).

Reweighting every model to the same domain mix changes every share by ≤ 1 pp, so profile differences aren't domain-mix differences.

### Planned contrasts

![contrasts](contrast_rate_ratios.png)

| contrast | all errors | tags that fall faster than errors overall | tags that fall slower or not at all |
|---|---|---|---|
| family: Qwen 8B → Llama 8B | 1.04 [0.97, 1.11] | none (knowledge_absence 0.77 [0.62, 0.97], q 0.06) | none |
| size: Qwen 8B → 397B | 0.64 [0.59, 0.70] | knowledge_absence 0.39 (rel 0.61 [0.46, 0.79]); over_anchoring 0.50 (rel 0.78 [0.68, 0.90]) | entity_or_register 1.20 [0.99, 1.48] (rel 1.87 [1.56, 2.25]); memorized 0.96 (rel 1.49 [1.09, 2.05]) |
| thinking, 8B | 0.89 [0.83, 0.95] | over_anchoring 0.81 [0.71, 0.91] is the only tag that falls significantly | entity_or_register 1.18 (rel 1.33 [1.11, 1.59]) |
| thinking, 397B | 0.57 [0.52, 0.64] | knowledge_absence 0.36 (rel 0.62 [0.37, 0.95]) | none clearly; memorized 0.78 [0.55, 1.09] |

Rate ratios with 95% CIs; "rel" = the tag's rate ratio divided by the overall error ratio.

- **Family at fixed size changes almost nothing:** Llama 8B and Qwen 8B have the same error rate and the same profile (no tag differs after correction).
- **Size reshapes the profile:**
  - 397B makes about a third fewer errors overall.
  - over_anchoring halves, and knowledge_absence falls 61%.
  - entity_or_register_association does not fall; its rate rises from 35 to 42 per 1,000 (CI just includes 1), so its share of errors nearly doubles (15% → 28%).
  - memorized_retrieval stays flat.
- **Thinking is different for small and large models:**
  - At 8B it removes 11% of errors, mostly over_anchoring; entity_or_register's share grows.
  - At 397B it removes 43% of errors across all causes about evenly, so the profile barely changes, with knowledge_absence falling most.

### Exp 58 domain patterns, re-tested per model

Odds ratio of the tag in the domain vs the other domains. \* = same direction as exp 58 and BH q < 0.05 within the model. Gemma and Llama are new data; the thinking runs are new completions on the same prompts.

| cell | Llama 8B | Qwen 8B | Qwen 8B think | Gemma 27B | Qwen 397B | Qwen 397B think |
|---|---|---|---|---|---|---|
| coding: entity_or_register ↓ | 0.35* | 0.31* | 0.42* | 0.28* | 0.46* | 0.62 |
| coding: over_anchoring ↑ | 1.49* | 1.71* | 1.42 | 1.72* | 1.68* | 1.62 |
| business: entity_or_register ↑ | 1.43 | 2.46* | 2.24* | 3.41* | 2.11* | 2.08 |
| creative: knowledge_absence ↑ | 1.89* | 1.89* | 1.53 | 2.64* | 1.80 | 1.30 |
| factual Q&A: spurious ↑ | 2.18* | 1.87* | 1.06 | 1.28 | 1.15 | 2.37* |
| translation: over_anchoring ↓ | 0.54 | 0.34* | 0.69 | 0.33* | 0.58 | 0.59 |
| factual Q&A: knowledge_absence ↑ | 1.50 | 1.53 | 1.71 | 1.08 | 3.11* | 1.48 |
| factual Q&A: memorized ↑ | 0.69 | 2.06* | 1.15 | 0.84 | 1.50 | 1.72 |
| other: spurious ↓ | 0.25* | 0.35* | 0.29 | 0.61 | 0.24 | 0.83 |

### Robustness: without the is_mistake filter

Opus keeps 86–89% of the small models' tagged findings as mistakes but only 58–69% of the large models', so a different filter alone could split the groups. `run.py analyse --all-findings` repeats everything on every tagged finding (outputs suffixed `_allfindings`; the domain checks are skipped there). This check was suggested by the user after the first results.

![profiles, all findings](profile_heatmap_allfindings.png)

| | within small | within large | between groups |
|---|---|---|---|
| mistakes only (main) | 1.9 pp | 2.7 pp | 5.5 pp |
| all tagged findings | 1.7 pp | 1.9 pp | **9.6 pp** |

The two groups get sharper without the filter. The filter mostly removes entity_or_register and memorized_retrieval findings from the large models, which makes them look more like the small ones. Share of tagged findings Opus keeps as mistakes:

| model | over_anchoring | misinterp. | knowledge_abs. | spurious | memorized | entity_or_register |
|---|---|---|---|---|---|---|
| Llama-3.1-8B | 96% | 95% | 99% | 97% | 68% | 70% |
| Qwen3-8B | 92% | 95% | 99% | 97% | 69% | 65% |
| Qwen3-8B think | 96% | 95% | 98% | 96% | 64% | 73% |
| Gemma-3-27B | 88% | 96% | 99% | 90% | 46% | 49% |
| Qwen3.5-397B | 83% | 91% | 100% | 80% | 31% | 40% |
| Qwen3.5-397B think | 88% | 84% | 91% | 82% | 44% | 42% |

Qwen 8B → 397B, all tagged findings per 1,000 prompts:

| tag | 8B | 397B | rate ratio |
|---|---|---|---|
| all findings | 273 | 263 | 0.96 [0.91, 1.02] |
| over_anchoring | 88 | 49 | 0.56 [0.48, 0.65] |
| knowledge_absence | 33 | 13 | 0.39 [0.29, 0.51] |
| misinterpretation | 90 | 66 | 0.74 [0.64, 0.85] |
| spurious_association | 54 | 41 | 0.76 [0.64, 0.90] |
| memorized_retrieval | 24 | 51 | **2.16 [1.75, 2.69]** |
| entity_or_register_association | 53 | 104 | **1.95 [1.70, 2.25]** |

Family at 8B is still identical (all findings 1.01 [0.95, 1.07]; no tag differs). Thinking at 397B still lowers everything about evenly (0.54 overall; entity 0.52, memorized 0.54).

## Interpretation

- **The size split is not made by the is_mistake filter; the filter shrinks it.**
  - Without the filter, small and large models differ by 9.6 pp on average, against 1.7–1.9 pp within each group.
  - The large models produce as many tagged findings as Qwen 8B (263 vs 273 per 1,000), but of a different kind: about half as much over-anchoring and missing knowledge, about twice as much entity/register association and memorised retrieval.
  - Opus then calls most of those association findings "not a mistake" for the large models (31–49% kept vs 64–73% for small ones). That is most of why the large models' error rate looks lower with the filter.
  - So "larger models make fewer errors" depends heavily on a judgement about association-type behaviour. "Larger models fail differently" holds either way.

- **Size, not family, sets the error profile.**
  - At 8B, Llama and Qwen fail for the same reasons at the same rate.
  - Gemma 27B, a third family, looks like the large Qwens.
  - This repeats exp 51 with the 6 reproducible tags, rates per prompt, and two extra runs.
- **What larger models stop doing, and what they don't:**
  - Larger models mostly stop over-anchoring and stop lacking knowledge.
  - entity_or_register_association (associations with a specific entity, persona or register) doesn't fall with size and becomes the cause of more than a quarter of their errors.
  - memorized_retrieval behaves similarly.
  - This supports meta-hypothesis 4 ("scale fixes misreading, not associations"), with two qualifications:
    - Qwen 8B → 397B also changes generation; Gemma 27B fits the pattern but is a different family.
    - Large models' tagged findings are called non-mistakes more often (58–69% vs 86–89% kept), so their error set is filtered differently. Exp 52 showed that entity / memorized findings in particular get reclassified as non-mistakes for 397B. So the real growth of these causes may be even larger than shown here.
- **Thinking helps small and large models in different ways:**
  - For 8B it mainly cuts over-anchoring.
  - For 397B it cuts everything.
  - The thinking runs differ in setup (the investigator saw 5 completions instead of 10; replies capped at 2,048 tokens), and 397B-think had far fewer findings investigated (834 vs 1,560), so part of its lower rate could come from the pipeline rather than the model.
- **Exp 58's domain patterns mostly replicate on models it never saw:**
  - **Hold well across models:** coding's low entity_or_register (5/6 models significant) and high over_anchoring (4/6), and business's high entity_or_register (4/6, Gemma strongest).
  - **Hold in some:** creative writing's knowledge_absence (3/6).
  - **Don't hold up:** the factual Q&A cells. This partly supports meta-hypothesis 5 (triggers belong to the input).
- **Caveats:**
  - One tagger (Opus) for 4 of the 6 runs.
  - "Errors" means CHIVE-flagged and verified, not all errors.
  - Descriptive only.
