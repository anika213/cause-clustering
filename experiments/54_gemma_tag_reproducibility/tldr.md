# 54 Can a second LLM reproduce CHIVE's cause tags?

## Goal

Test whether CHIVE's cause tags (one Claude Opus call per finding, `mechanism_concreteness.jsonl`) can be reproduced by an independent local model given the same instructions, without ever seeing Opus's tags. This measures **reproducibility**, not accuracy: neither LLM is ground truth.

## Setup

- **Data.** Every tagged finding (verification score ≥ 8) from `qwen3_8b_wildchat_eval` and `qwen3p5_397b_wildchat_eval`: 2,582 findings. Petri not opened.
- **Manual sample protected.**
  - The 66 findings in the exp 53 blind-labelling sample (60 + 6 practice) were tagged but are excluded from every number and file here.
  - Their outputs are only in the gitignored `../53_blind_labelling/sample/gemma_outputs_sealed.jsonl`, for a later human–Gemma–Opus comparison.
  - That leaves 2,516 findings here, of which 1,811 are `is_mistake = true` by Opus: 1,104 for 8B, 707 for 397B.
- **Tagger.** `google/gemma-3-27b-it`, bf16, vLLM 0.35 on one H200 (no split or quantisation needed), greedy decoding (temperature 0), `max_tokens` 1,024. A non-Qwen model, because the models studied are Qwen.
- **Prompt.**
  - `chive/binary_eval/concreteness.py` (GitHub `main`, sha256 in `raw/tag_meta.json`): `SYSTEM`, `FEWSHOT` (all 8 examples), `USER_TMPL` and the full 18-tag list, unchanged.
  - Same input fields as CHIVE's production path: screening `second_person_question`, `behavior_summary`, `structured_findings.structured_answer`, `structured_findings.commentary`.
  - The only change: the closing line "Call \`submit\`." is replaced by an instruction to reply with the `submit` tool's fields as a JSON object (Gemma has no tool calling here).
  - Gemma never sees Opus's tags, rationale or the model name.
- **Validation.** Replies are parsed and checked with `concreteness.py`'s own `_valid_submission` rule. Failures are retried up to 3 times by appending the invalid reply and a format reminder.
  - **Pilot** (20 random non-sample findings, validity only): 20/20 valid first try, all tags in the allowed list, every reply finished normally, prompts 3,600–4,100 tokens.
  - **Full run:** 2,580 of 2,582 valid first try; the other 2 were fixed on the first retry. **0 still fail.**
- **Agreement**, on Opus-mistake findings, for 7 focus tags:
  - how often each tagger uses each tag;
  - % agreement and Cohen's kappa with a 95% bootstrap CI (10,000 resamples over findings, seed 0);
  - precision (share of Gemma's uses that Opus also gave) and recall (share of Opus's uses that Gemma also gave);
  - the same split by 8B and 397B, plus the 397B − 8B kappa difference (independent bootstraps within each model).
  - Kappa labels, by point estimate: > 0.6 good, 0.4–0.6 noisy, < 0.4 unreliable.
- **Fixed after the pilot:** prompt, tagger and tag list. The only change after seeing agreement numbers was moving the band labels on the kappa plot; the numbers are unchanged.

## Prompt

> Test whether CHIVE's cause tags can be reproduced by a second LLM that never sees Opus's tags. Local open-weight models only.
> Step 0: protect my manual sample: if it doesn't exist, create it (30 is_mistake = true findings per model + 3 per model practice, seed 0); never show me the text or tags of these findings, in chat or in any output file I'd open.
> Data: all tagged findings with verification score ≥ 8 from qwen3_8b_wildchat_eval and qwen3p5_397b_wildchat_eval; don't open any petri folder.
> Step 1: tag with Gemma 3 27B instruct, temperature 0, split across both GPUs or quantised (not Qwen). Use concreteness.py's system prompt, few-shot examples and input fields unchanged with the full tag list; adapt only the output format if needed; never give it Opus's tags, the rationale or the model name. Validate the JSON, retry failures up to 3 times, report how many still fail. Pilot on 20 findings: check validity, not agreement.
> Step 2: for is_mistake = true findings, per focus tag (over_anchoring, misinterpretation, knowledge_absence, spurious_association, memorized_retrieval, entity_or_register_association, statistical_or_lexical_artifact): how often each tagger uses it, % agreement, Cohen's kappa with bootstrap 95% CI, precision and recall against Opus; the same split by 8B and 397B plus the kappa difference with a 95% CI; a 7×7 table of which tags Gemma gives instead when it misses an Opus tag.
> Rules: don't change prompt, tagger or tag list after seeing agreement; label kappa > 0.6 good, 0.4–0.6 noisy, < 0.4 unreliable; call it "reproducibility", not "accuracy"; save raw outputs, a results CSV and one script.

The plan was approved with one change from the request: the server has one H200, not two GPUs, so Gemma runs unsplit in bf16. The Hugging Face login for the gated model was done by the user.

## Results

![kappa by tag](kappa_by_tag.png)

**Both models pooled** (n = 1,811 Opus-mistake findings):

| tag | Opus uses | Gemma uses | agreement | kappa [95% CI] | label | precision | recall |
|---|---|---|---|---|---|---|---|
| misinterpretation | 37.9% | 41.1% | 80.6% | 0.60 [0.56, 0.63] | noisy (at the good boundary) | 0.73 | 0.79 |
| knowledge_absence | 11.7% | 21.1% | 87.0% | 0.54 [0.48, 0.58] | noisy | 0.47 | 0.85 |
| spurious_association | 22.0% | 38.0% | 78.2% | 0.50 [0.46, 0.54] | noisy | 0.50 | 0.87 |
| entity_or_register_association | 20.1% | 9.4% | 85.2% | 0.42 [0.37, 0.48] | noisy | 0.78 | 0.37 |
| over_anchoring | 31.8% | 62.2% | 66.6% | 0.39 [0.35, 0.42] | unreliable | 0.49 | 0.96 |
| memorized_retrieval | 8.2% | 11.2% | 88.3% | 0.34 [0.27, 0.40] | unreliable | 0.35 | 0.47 |
| statistical_or_lexical_artifact | 22.9% | 10.8% | 80.8% | 0.33 [0.28, 0.38] | unreliable | 0.67 | 0.32 |

**By model** (kappa; difference = 397B − 8B):

| tag | kappa 8B (n = 1,104) | kappa 397B (n = 707) | difference [95% CI] |
|---|---|---|---|
| misinterpretation | 0.58 noisy | 0.61 good | +0.03 [−0.05, +0.11] |
| knowledge_absence | 0.61 good | 0.39 unreliable | **−0.22 [−0.33, −0.12]** |
| spurious_association | 0.50 noisy | 0.49 noisy | −0.00 [−0.09, +0.08] |
| entity_or_register_association | 0.38 unreliable | 0.45 noisy | +0.06 [−0.05, +0.17] |
| over_anchoring | 0.41 noisy | 0.35 unreliable | −0.06 [−0.13, +0.01] |
| memorized_retrieval | 0.27 unreliable | 0.41 noisy | **+0.14 [+0.01, +0.28]** |
| statistical_or_lexical_artifact | 0.32 unreliable | 0.35 unreliable | +0.04 [−0.07, +0.14] |

Full per-model usage, agreement, precision and recall with CIs are in `results.csv`.

**When Gemma misses an Opus tag, what does it give instead?** Rows are findings where Opus gave the tag and Gemma did not. Cells are the % of those findings where Gemma gave the column tag and Opus did not.

![substitutions](missed_tag_substitutions.png)

| Opus gave, Gemma missed | n | Gemma's most common substitute focus tags |
|---|---|---|
| statistical_or_lexical_artifact | 284 | spurious_association 39%, over_anchoring 30% |
| entity_or_register_association | 231 | over_anchoring 44%, spurious_association 33%, knowledge_absence 28% |
| misinterpretation | 147 | over_anchoring 38%; none of the 7 in 36% |
| memorized_retrieval | 79 | over_anchoring 72%, knowledge_absence 53% |
| spurious_association | 53 | knowledge_absence 38%, over_anchoring 36% |
| knowledge_absence | 32 | spurious_association 38%, over_anchoring 28% |
| over_anchoring | 26 | spurious_association 23%; none of the 7 in 27% |

## Interpretation

- **No focus tag reproduces well.**
  - Pooled over both models, none reaches kappa 0.6. `misinterpretation` comes closest (0.60, on the boundary).
  - `knowledge_absence`, `spurious_association` and `entity_or_register_association` are noisy (0.42–0.54).
  - `over_anchoring`, `memorized_retrieval` and `statistical_or_lexical_artifact` are unreliable (0.33–0.39).
  - Given CHIVE's prompt, a second strong LLM agrees with Opus on these tags only moderately.
- **Much of the disagreement is how often each model uses a tag, not which findings it gets.**
  - **Gemma uses `over_anchoring` twice as often** (62% vs 32%). It catches almost all of Opus's uses (recall 0.96), but half its own uses are ones Opus didn't make.
  - It also over-uses `knowledge_absence` and `spurious_association`, with high recall and precision about 0.5.
  - It under-uses `entity_or_register_association` and `statistical_or_lexical_artifact` (about half Opus's rate; precision 0.67–0.78, recall about 0.3).
  - When it skips those two, it most often swaps in `over_anchoring` or `spurious_association`. In effect, Gemma reads many of Opus's "association / artifact" findings as anchoring or wrong-association findings.
- **Reproducibility differs by model for two tags.**
  - `knowledge_absence` reproduces much worse on 397B findings (0.39 vs 0.61).
  - `memorized_retrieval` reproduces better on 397B findings (0.41 vs 0.27; CI barely excludes 0).
  - The other five show no clear difference.
- **Consequence for exps 51–52.** Per-tag rates and model comparisons built on CHIVE's tags depend on the tagger.
  - `over_anchoring` (exp 52's clearest decline) is the tag the two LLMs disagree on most in how often to use it.
  - `entity_or_register_association` and `statistical_or_lexical_artifact` (exp 51–52's "large-model" tags) are the ones Gemma assigns least.
  - Whether the size and generation patterns survive a different tagger should be checked by rerunning exp 52's rates with Gemma's tags (not done here).
- **Caveats.**
  - **One prompt, one Gemma run.** The prompt was written and tuned for Opus. A tagger that differs in how freely it assigns multiple tags will disagree even if it reads the findings the same way.
  - **Greedy decoding** gives one answer per finding; nothing here measures Gemma's or Opus's self-consistency.
  - The exp 53 human labels will show which LLM, if either, is closer to a human reader.
- **Files.**
  - `run.py` (`pilot`, `tag`, `analyse`; run in `~/.conda/envs/vllm_env`).
  - `raw/`: pilot and full outputs, with every attempt's raw text, prompt token counts and finish reason.
  - `results.csv`, `kappa_diff_by_model.csv`, `missed_tag_substitutions.csv`, and the two plots.
  - `concreteness.py`: the exact source used.
