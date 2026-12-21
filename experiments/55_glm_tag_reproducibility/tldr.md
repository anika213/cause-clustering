# 55: GLM 5.3 re-tags CHIVE findings (reproducibility with a stronger tagger)

## Goal

Exp 54 found that Gemma 3 27B, given CHIVE's own Opus prompt, reproduces Opus's cause tags only moderately (kappa 0.33–0.60). Was that because Gemma is a much weaker model, or because the tags are fuzzy? Re-tag with a strong, independent model (not Claude, not Qwen) and compare all three taggers on the same findings.

## Setup

- **Tagger:** GLM 5.3 (Z.ai) on OpenRouter, always served by **Decart, fp4**. Temperature 0, seed 0, the model's default reasoning (saved, never parsed), max 32,000 output tokens.
  - First 753 findings on the free endpoint `z-ai/glm-5.3:free` ($0; the script refused non-`:free` models and stopped if a reply reported a cost).
  - The free endpoint became overloaded upstream, so the remaining 1,058 ran on the paid endpoint `z-ai/glm-5.3` pinned to the same provider and quantisation (`provider: order [Decart], allow_fallbacks false, quantizations [fp4]`; the script stops if any reply comes from another provider or spend passes $20). Paid cost $13.33 reported.
  - Every saved attempt records its endpoint. Agreement with Opus is the same on both parts (table below).
- **Prompt:** identical to exp 54, byte for byte (checked on start-up): `chive/binary_eval/concreteness.py`'s SYSTEM + 8 few-shot examples + USER_TMPL with its four input fields (question, behavior summary, structured answer, commentary), the closing "Call `submit`." replaced by a JSON instruction with all 18 tags. No Opus tags, rationale or model name.
- **Findings:** all 1,811 Opus `is_mistake = true` findings from `qwen3_8b_wildchat_eval` (1,104) and `qwen3p5_397b_wildchat_eval` (707), score ≥ 8, excluding exp 53's 66 (tagged too; outputs sealed in `../53_blind_labelling/sample/glm_outputs_sealed.jsonl`, not analysed here). Order: a stratified random 200 first (the first round, below), then the rest in random order (seed 0).
- **Validity:** pilot 20/20. All 1,811 valid after retries; 1,509 first try, 302 after one retry (almost all a misspelled `rationage` field). 0 still failing.
- **Comparison:** Opus vs GLM, Opus vs Gemma (exp 54's outputs, same findings), GLM vs Gemma. Cohen's kappa with 10,000-resample bootstrap 95% CIs, one set of resamples shared across pairs so differences are paired. Kappa labels: > 0.6 good, 0.4–0.6 noisy, < 0.4 unreliable. Neither LLM is ground truth: this is reproducibility, not accuracy.

## Prompt

> Test whether CHIVE's cause tags can be reproduced by a second LLM... (exp 54). Follow-ups: "tbf its unfair to expect gemma to produce the same labels as claude cos its much worse right" → "cant u try with any model without having to download it? like through an external key which is free?" → "can try with openrouter? but using the free models" → "just do it on a small representative sample first instead of the entire thing" → "okay run the full GLM run in the background (tmux it)" → (free endpoint overloaded) "if i allow payment does the GLM run go faster?", "i dont wanna switch model" → paid endpoint, same provider.

## Results (all 1,811)

![kappa](kappa_three_taggers_full.png)

| tag | Opus uses | GLM uses | Gemma uses | κ GLM–Opus [95% CI] | κ Gemma–Opus | κ GLM–Gemma | GLM − Gemma (vs Opus) [95% CI] |
|---|---|---|---|---|---|---|---|
| knowledge_absence | 11.7% | 10.4% | 21.1% | **0.84** [0.80, 0.88] good | 0.54 | 0.47 | +0.30 [+0.24, +0.36] |
| misinterpretation | 37.9% | 32.7% | 41.1% | **0.78** [0.75, 0.81] good | 0.60 | 0.59 | +0.19 [+0.15, +0.23] |
| over_anchoring | 31.8% | 33.0% | 62.2% | **0.76** [0.73, 0.79] good | 0.39 | 0.41 | +0.37 [+0.33, +0.41] |
| memorized_retrieval | 8.2% | 9.7% | 11.2% | **0.67** [0.60, 0.73] good | 0.34 | 0.34 | +0.33 [+0.25, +0.41] |
| spurious_association | 22.0% | 21.8% | 38.0% | **0.65** [0.60, 0.69] good | 0.50 | 0.47 | +0.15 [+0.10, +0.20] |
| entity_or_register_association | 20.1% | 24.1% | 9.4% | **0.64** [0.60, 0.69] good | 0.42 | 0.40 | +0.22 [+0.16, +0.28] |
| statistical_or_lexical_artifact | 22.9% | **8.1%** | 10.8% | **0.40** [0.35, 0.45] noisy / unreliable boundary | 0.33 | 0.42 | +0.07 [+0.01, +0.13] |

![usage](tag_usage_full.png)

- **GLM reproduces Opus well on 6 of 7 tags** (κ 0.64–0.84, all CIs above 0.6 except entity / memorized whose lower ends touch 0.60). It beats Gemma on every tag (+0.07 to +0.37, all CIs above 0).
- **GLM uses each of those 6 tags about as often as Opus** (within 4 pp; entity 24% vs 20% is the largest gap). Exp 54's base-rate mismatch was Gemma's.
- **Gemma is the odd one out on 6 tags:** GLM–Gemma agreement is below either tagger's agreement with Opus (paired differences −0.18 to −0.36, CIs below 0).
- **statistical_or_lexical_artifact does not reproduce** (κ 0.40). Opus uses it on 23% of mistakes, GLM on 8%, Gemma on 11%. When GLM gives it, Opus agrees 90% of the time (precision 0.90), but GLM finds only 32% of Opus's (recall 0.32): Opus applies the tag far more broadly. Where Opus has it and GLM doesn't (283 findings), GLM adds no other focus tag in 60%. Unlike the 200-finding first round, GLM and Gemma do not agree with each other on it either (0.42; vs best-with-Opus +0.02 [−0.06, +0.08]), so it is not a clean "Opus is the outlier" case: all three draw the line differently, and Opus draws it widest.
- **No difference by Qwen model** (GLM–Opus κ 397B − 8B within ±0.10, every CI includes 0). Exp 54's knowledge_absence drop on 397B was Gemma's.
- **Free vs paid endpoint** (753 / 1,058 findings, same provider and quantisation): κ differs by ≤ 0.08 per tag, every pair of CIs overlaps.

| tag | κ free (753) | κ paid (1,058) |
|---|---|---|
| over_anchoring | 0.78 | 0.75 |
| misinterpretation | 0.79 | 0.78 |
| knowledge_absence | 0.87 | 0.82 |
| spurious_association | 0.61 | 0.67 |
| memorized_retrieval | 0.71 | 0.63 |
| entity_or_register_association | 0.64 | 0.65 |
| statistical_or_lexical_artifact | 0.37 | 0.43 |

### First round (random 200, before the full run)

Same analysis on the stratified 200 (`results.csv`, `kappa_three_taggers.png`, `tag_usage.png`, `raw/analyse_log.txt`): κ GLM–Opus knowledge_absence 0.84, misinterpretation 0.82, memorized_retrieval 0.82, over_anchoring 0.75, entity 0.69, spurious 0.59, statistical 0.43. The full run confirms the picture; memorized_retrieval (0.82 → 0.67) and the "GLM and Gemma agree on statistical_or_lexical_artifact" result (0.63 → 0.42) were small-sample noise.

## Interpretation

- Exp 54's low agreement was mostly a weak-tagger problem. Given CHIVE's own instructions, a strong independent model reproduces Opus's tags well for knowledge_absence, misinterpretation, over_anchoring, memorized_retrieval, spurious_association and entity_or_register_association. Exp 51–52 results on those tags are not just Opus's habits.
- statistical_or_lexical_artifact is not reproducible: Opus applies it about 3× as often as GLM. Treat exp 51–52 conclusions about it (and the `statistical_or_lexical_artifact` cause label in `petri_cause_context.jsonl`) with caution.
- Caveats:
  - Agreement is not correctness; two strong LLMs may share biases. Exp 53's blind labels were Opus 5.5's, not a person's (κ 0.40–0.70 vs CHIVE's Opus on 60 findings). Human checks: exp 56 (WildChat, paused) and exp 57 (Petri).
  - WildChat only; Petri not re-tagged.
- Next: score GLM's sealed tags on exp 53's 66 against Opus 5.5's labels (three LLM taggers on the same findings); check which non-focus tags GLM uses where Opus says statistical_or_lexical_artifact.

## Files

- `run.py` (`sample`, `pilot`, `tag`, `tag-all [--paid]`, `analyse [--all]`; cs159env), `concreteness.py` (CHIVE source, same sha as exp 54)
- `raw/sample.json`, `raw/glm_outputs.jsonl` (every reply with reasoning text and endpoint), `raw/tag_meta.json` / `raw/tag_meta_paid.json`, `raw/full_run.log`, `raw/analyse_log.txt` (first round), `raw/analyse_full_log.txt`
- All 1,811: `results_full.csv` (every pair × tag × model / endpoint group), `tagger_comparison_full.csv`, `missed_tag_substitutions_full.csv`, `kappa_three_taggers_full.png`, `tag_usage_full.png`
- First round (200): `results.csv`, `tagger_comparison.csv`, `missed_tag_substitutions.csv`, `kappa_three_taggers.png`, `tag_usage.png`
