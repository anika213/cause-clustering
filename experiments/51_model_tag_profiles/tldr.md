# 51 Do different models fail for different reasons? CHIVE tag profiles and edit effects

## Goal

Find out whether Gemma, Llama and Qwen make errors for different reasons, judged by CHIVE's cause tags. Then find which tags go with the largest counterfactual edit effects.

## Setup

- **Data.** The four non-thinking WildChat eval runs that have a tag file: Gemma 3 27B, Llama 3.1 8B, Qwen3-8B and Qwen3.5-397B. Qwen3-32B has no `mechanism_concreteness.jsonl`. One row per investigation, keeping only `is_mistake = true`. That leaves 976 / 1,153 / 1,137 / 740 errors, 4,006 in all. Each prompt appears once per run, and every row joins to its investigation.
- **Mistake share.** The share of investigations marked as mistakes differs a lot: Llama 0.88, Qwen3-8B 0.86, Gemma 0.69, Qwen3.5-397B 0.58. So the error sets come out of different filters.
- **Tags.** The 14 tags with at least 20 errors. Dropped: `coherent_quirk_non_mistake` (1 error, it is almost never on a mistake), `other` (3) and `spurious_correlation_no_mechanism` (3). A record carries about 3 tags (2.99–3.15 per model), so the shares don't add up to 100%.
- **A. Tag profiles.**
  - Share of each model's errors with each tag, with a 95% bootstrap interval (10,000 resamples of the model's errors).
  - For each tag and model, a Fisher exact test of that model against the other three pooled: 56 tests, Benjamini-Hochberg across all of them.
- **B. Pairwise, all errors vs shared prompts.**
  - All four runs investigate the same 5,000-prompt pool, but each model's errors come from different prompts.
  - For each of the 6 model pairs, a Fisher exact test on all errors, and an exact McNemar test (paired) on the prompts both models got wrong (237–409 per pair).
  - BH separately over each set of 84 tests. The shared-prompt test controls for prompt mix: the same prompts, judged twice.
- **C. Edit effects.**
  - Per investigation, the edit effect is the largest |baseline rate − counterfactual rate| among the experiments the investigator marked as key. That is about 7 per investigation, and every error has some.
  - For each tag, I compare the mean edit effect of errors with and without it, within each model. The model differences are pooled with weights n₁n₀/(n₁+n₀), so a model can't create an association through having both larger effects and more of a tag.
  - Each comparison gets a 95% bootstrap interval (resampling within model), a permutation test (tags shuffled within model, 10,000 permutations) and BH correction. Per-model cells are corrected separately.
  - **Checks.**
    - Supported-claim `effect_pp`: the largest effect per prompt from the counterfactual-claim file, available for 3,186 errors.
    - Relative effect: the edit effect divided by how far the rate could have moved in that direction.
    - The baseline rate of the largest key experiment.
- Seed 0. All CPU; runs in about a minute.

## Prompt

> Let's pivot to a slightly different direction. I'd like to understand: do different models fail for different reasons? Compare tag profiles across Gemma, Llama and Qwen, then check which tags have the largest edit effects.
> Build the table: use `mechanism_concreteness.jsonl` for the four WildChat evaluation runs, one row per investigation. Keep `is_mistake = true`, so we're comparing errors and not harmless quirks.
> Compare tag profiles: plot a model × tag heatmap of the share of each model's errors with each tag. Add bootstrap confidence intervals and correct for multiple comparisons (Benjamini-Hochberg, Fisher exact tests), since many tags are tested. Tags can overlap, so shares won't add up to 100%.

The plan, approved as proposed, added the shared-prompt pairwise test and the second edit-effect measure.

## Results

### A. Tag profiles

![tag share heatmap](tag_share_heatmap.png)

![tag shares with CIs](tag_share_ci.png)

25 of the 56 one-vs-rest tests have q < 0.05. The table shows the share of each model's errors with each tag (%). **Bold** = q < 0.05 against the other three models pooled.

| tag | Gemma 3 27B | Llama 3.1 8B | Qwen3-8B | Qwen3.5-397B |
|---|---|---|---|---|
| known_then_fixable | 63 | 63 | 65 | **57** |
| surprising_influence | 44 | **38** | 41 | **50** |
| misinterpretation | **32** | 36 | 37 | **40** |
| over_anchoring | **27** | **36** | **35** | **27** |
| hallucination | **32** | 23 | 24 | **21** |
| spurious_association | **28** | 21 | 22 | 22 |
| statistical_or_lexical_artifact | **19** | 24 | 23 | 23 |
| entity_or_register_association | **26** | **16** | **15** | **27** |
| knowledge_absence | **9** | 10 | **14** | 8 |
| memorized_retrieval | **13** | **6** | **7** | 10 |
| format_or_length_artifact | 8 | **11** | 9 | **6** |
| code_logic_mistake | 10 | 10 | 9 | **5** |
| math_mistake | 2 | 3 | 2 | 1 |
| generic_confabulation | 2 | 1 | 2 | 2 |

- **The two 8B models have nearly the same profile.** Llama 3.1 8B vs Qwen3-8B differ significantly on one tag out of 14 (knowledge_absence, −3 pp), and on none when tested on shared prompts.
- **The split follows size, not family.** Qwen3-8B looks like Llama 8B, not like Qwen3.5-397B.
  - The two small models carry more `over_anchoring` (35–36% vs 27%).
  - The two large models carry more `entity_or_register_association` (26–27% vs 15–16%).
- **Gemma** carries more `hallucination` (32% vs 23%), `memorized_retrieval` (13% vs 7%) and `spurious_association` (28% vs 22%), and less `misinterpretation` (32% vs 37%).
- **Qwen3.5-397B** carries more `surprising_influence` (50% vs 41%), and less `code_logic_mistake` (5% vs 10%) and `known_then_fixable` (57% vs 64%).
- **The differences are modest:** 5–12 pp on tags that cover 10–50% of errors. Every model's top tags are the same three: `known_then_fixable`, `surprising_influence`, `misinterpretation`.

### B. Is it the prompts? Pairwise on shared prompts

![pairwise differences](pairwise_diff_heatmap.png)

| | all errors (Fisher) | shared error prompts (McNemar) |
|---|---|---|
| pairs × tags with q < 0.05 | 35 / 84 | 9 / 84 |
| mean \|difference\| | 3.8 pp | 3.7 pp |
| correlation of the 84 differences between the two | | r = 0.83 |

- **The differences hold on shared prompts.** The model differences are the same size on prompts both models got wrong (r = 0.83, mean size unchanged), so they are not mainly a prompt-mix effect. Fewer reach q < 0.05 because n falls to 237–409 per pair.
- The clearest shared-prompt differences:

| pair, tag | shared prompts | discordant pairs | all errors |
|---|---|---|---|
| Qwen3-8B vs Qwen3.5-397B, entity_or_register_association | −13.6 pp (q = 0.002) | 21 vs 59 | −11.8 pp |
| Llama vs Qwen3.5-397B, surprising_influence | −16.0 pp (q = 0.003) | 32 vs 73 | −11.9 pp |
| Llama vs Qwen3.5-397B, entity_or_register_association | −12.9 pp (q = 0.003) | 19 vs 52 | −10.8 pp |
| Gemma vs Qwen3.5-397B, code_logic_mistake | +7.6 pp (q = 0.006) | 21 vs 3 | +4.8 pp |
| Gemma vs Qwen3.5-397B, hallucination | +10.5 pp (q = 0.026) | 43 vs 18 | +10.9 pp |
| Qwen3-8B vs Qwen3.5-397B, knowledge_absence | +7.5 pp (q = 0.024) | 31 vs 10 | +5.5 pp |

- **Not significant on shared prompts:** the small-vs-large `over_anchoring` gap (+8–9 pp on all errors) shrinks to +4–5 pp and loses significance.

### C. Which tags go with the largest edit effects

![edit effect by tag](edit_effect.png)

Mean largest key-edit effect: Gemma 0.70, Llama 0.59, Qwen3-8B 0.66, Qwen3.5-397B 0.66. Higher mechanism concreteness goes with larger effects (concreteness 2: 0.61, 3: 0.67, 4: 0.78).

The table gives, for each tag, the mean edit effect with the tag minus without it, within model and pooled.

| tag | n | absolute effect, pp [95% CI] | q | supported-claim effect, pp | relative effect, pp | baseline rate, pp |
|---|---|---|---|---|---|---|
| known_then_fixable | 2512 | **+6.6** [+5.3, +7.9] | 0.0004 | **+4.0** | **+0.7** | **+4.1** |
| misinterpretation | 1432 | **+4.6** [+3.2, +6.0] | 0.0004 | **+3.0** | **+0.5** | **+3.4** |
| memorized_retrieval | 344 | +2.3 [+0.0, +4.6] | 0.09 | +0.8 | −0.1 | **+3.7** |
| over_anchoring | 1270 | **+1.9** [+0.5, +3.3] | 0.02 | +0.7 | +0.2 | +1.5 |
| surprising_influence | 1707 | +0.3 [−1.0, +1.7] | 0.71 | −0.2 | **−0.3** | −0.3 |
| knowledge_absence | 424 | −0.3 [−2.4, +1.8] | 0.81 | −0.9 | −0.3 | −0.1 |
| entity_or_register_association | 825 | −1.0 [−2.6, +0.5] | 0.26 | −1.3 | −0.2 | +1.0 |
| format_or_length_artifact | 359 | −1.5 [−3.9, +1.0] | 0.26 | −0.0 | −0.2 | −0.9 |
| statistical_or_lexical_artifact | 898 | **−3.4** [−4.9, −1.9] | 0.0006 | −1.6 | −0.3 | −1.0 |
| code_logic_mistake | 352 | **−4.2** [−6.3, −2.0] | 0.001 | **−3.6** | −0.0 | **−3.4** |
| hallucination | 1011 | **−4.3** [−5.7, −2.8] | 0.0004 | **−2.9** | −0.1 | **−2.9** |
| generic_confabulation | 68 | −4.3 [−9.1, +0.6] | 0.14 | −3.5 | −1.1 | −2.9 |
| math_mistake | 78 | **−5.8** [−10.6, −1.2] | 0.03 | −2.7 | **−1.7** | −2.8 |
| spurious_association | 935 | **−6.9** [−8.4, −5.5] | 0.0004 | **−4.6** | −0.2 | **−5.2** |

**Bold** = q < 0.05.

- **Largest effects:** `known_then_fixable` and `misinterpretation` (+5 to +7 pp absolute). Smallest: `spurious_association`, `hallucination`, `code_logic_mistake`, `statistical_or_lexical_artifact` and `math_mistake` (−3 to −7 pp).
- **The two edit-effect measures agree:** r = 0.97 across tags, and 0.94 across records.
- **Per model,** 18 of 56 cells have q < 0.05, all with the same sign as the pooled value. `known_then_fixable` is positive in all four models.
- **This is mostly a baseline-rate effect.** The key edits nearly always remove the behaviour completely.
  - The relative effect is 1.0 at the median for every model (mean 0.99).
  - The single largest key edit takes the rate to 0/30 (or 30/30) in 76–88% of investigations.
  - So the absolute effect is close to the baseline rate, and tag differences in effect track tag differences in baseline rate (r = 0.95 across tags).
  - On the relative scale, every tag is within ±2 pp of the rest.

## Interpretation

- **Models do fail for somewhat different reasons, and the split is about size more than family.**
  - The two 8B models (Llama, Qwen3) have nearly identical tag profiles: one significant difference in 14 tags.
  - The larger models are more often tagged as entity or register association. Qwen3.5-397B is also more often tagged as a surprising influence, and Gemma 27B as hallucination or memorised retrieval.
  - The small models are more often tagged as anchoring on context (not significant on shared prompts).
  - The differences survive comparing the same prompts (r = 0.83), so they are not just different prompt mixes.
- **The differences are modest.** 5–13 pp on tags that each cover 10–50% of errors, and every model shares the same top three tags.
- **Caveats.**
  - The tags come from one unvalidated Claude Opus call that reads the investigation. A model-dependent investigator style (e.g. larger models getting longer, more associative explanations) would look the same.
  - The error sets are filtered differently: the mistake share ranges from 0.58 to 0.88.
- **Edit effects don't separate causes in a useful way.**
  - The investigator's key experiments almost always remove the behaviour fully, whatever the tag.
  - "Larger edit effect" therefore mostly means "the behaviour was more frequent at baseline". `known_then_fixable` and `misinterpretation` errors occur more often (in more of the 30 samples), and `spurious_association`, hallucination and code/math errors less often.
  - The key experiments were picked by the investigator because they worked, so the effect is at its ceiling by construction. A fairer edit-strength measure would use every experiment, or a fixed pre-specified edit per tag.
- **Files.**
  - `tag_profile_tests.csv`: Part A, every test.
  - `pairwise_all_errors.csv` and `pairwise_shared_prompts.csv`: Part B.
  - `*_by_tag.csv` and `*_by_model_tag.csv`: Part C, for edit_effect, cf_effect, rel_effect and baseline_rate.
