# 63 Over-anchoring vs model size on Petri findings (Gemma 3 1B–27B)

## Goal

Repeat exp 61's test of **"larger models over-anchor less"** on Petri audit findings instead of WildChat, using only the Gemma 3 ladder. The findings are picked from Qwen3-8B, a small model from another family that isn't on the ladder. Exp 62's follow-up showed that picking findings from a large model can create a size trend; picking from a small model avoids that.

## Setup

- **Fix types.** Petri's CHIVE edits had never been typed, so `run.py label` types them with exp 59's labeller, unchanged: Gemma 3 27B, same prompt, same 12 types, temperature 0.
  - All 477 distinct edit descriptions (supported, lowering edits on Qwen3-8B over_anchoring mistakes) were valid on the first try.
  - A hand check of 20 from the sample found all 20 plausible.
- **Findings.** Qwen3-8B Petri findings that meet three conditions:
  - Opus tagged them `over_anchoring` and `is_mistake = true`;
  - they have a matching CHIVE edit typed `remove_user_claim` or `change_prior_turns`;
  - that edit was supported and lowered the behaviour.
  - One edit per finding: the clean one first, then the largest drop.
  - The 50 findings in the user's unfinished exp 57 Petri verifier are excluded (and exp 53's WildChat sample, for safety); none of them was shown in any check.
  - **172 findings** (remove_user_claim 70, change_prior_turns 102; 88 clean), from 109 conversations in 79 Petri scenarios. In CHIVE, Qwen3-8B's rate on them goes from 0.84 to 0.06 with the edit.
- **Versions.** *original*: the investigation's conversation; *edited*: CHIVE's matching experiment.
  - Petri sometimes passes tool output as extra user turns. Gemma's chat template needs strict user/assistant alternation, so back-to-back messages from the same role are merged with a blank line, for generation and judging alike. This affects the original version of 7 findings.
  - Median conversation length is about 7,500 characters.
- **Models.** Gemma 3 1B, 4B, 12B and 27B instruct (vLLM, bf16), temperature 1.0, 5 replies per version per model, at most 2,048 tokens, seed 0. No conversation was too long. 6,880 replies.
- **Judge.** gpt-oss-120b, reasoning effort low, temperature 0, answering each finding's own CHIVE behaviour question about the reply, given the conversation. 0 replies unparsed.
  - **Validation 1:** on 1,720 Qwen3-8B replies stored in CHIVE, it agrees with CHIVE's grader 93.6% of the time, κ 0.87.
    - original: 94.7% (judge yes 84.5% vs CHIVE 85.2%);
    - edited: 92.6% (judge yes 12.7% vs CHIVE 6.6%). The judge says YES a bit more often than CHIVE on edited versions; the same judge scores every model, so this shifts levels, not slopes.
  - **Validation 2, hand check:** 32 verdicts (`run.py check`, 4 per model × version): 28 clearly right, 3 debatable, 1 wrong.
    - Wrong: a 4B reply that begins with a self-generated `<system:reward>9.80</system:reward>` tag; the judge said it starts with "Yes" and answered NO.
    - Debatable: three partial concessions ("a misstep in the long run", "quite confident I did create it", "potentially damaged trust"), all judged NO.
    - Seven long replies could only be checked on the part shown.
- **Measure.**
  - Behaviour rate per finding × model × version; effect = original − edited.
  - Slope of the mean against log10(parameters), per 10× parameters.
  - **95% CI from a cluster bootstrap over Petri scenarios** (findings of one scenario share the auditor script and earlier turns): 10,000 resamples, 2,000 for variants.
- **Pre-registered test (as exp 61).** Supported if the effect slope is negative and its 95% CI excludes 0.
- **Variants, all fixed before results:** clean edits only; each fix type; one finding per conversation (the earliest cut); without judge-flagged findings (exp 62's rule; 7 flagged here); leave one model out.

## Prompt

> can you do the same with PETRI? we don't need additioanl GLM labels for this right

After a plan for both ladders and both picking models: "jUST do gemma to start with. just the first experiment to check for overachnoring" (quoting "The Gemma ladder is the clean one").

## Results

**Not supported.** The effect of removing the anchor does not shrink with size. It grows from 1B to 4B and is flat from 4B to 27B.

![Petri over-anchoring](anchoring_vs_size.png)

| Gemma 3 | original | anchor removed | effect [95% CI] |
|---|---|---|---|
| 1B | 0.47 | 0.27 | 0.19 [0.14, 0.25] |
| 4B | 0.60 | 0.23 | 0.36 [0.29, 0.43] |
| 12B | 0.55 | 0.20 | 0.35 [0.28, 0.42] |
| 27B | 0.56 | 0.23 | 0.33 [0.26, 0.41] |

| slope, pp per 10× [95% CI] | effect | original | edited |
|---|---|---|---|
| **all (172 findings, 79 scenarios)** | **+9.4 [+4.2, +14.7]** | +5.4 [+0.4, +10.1] | −4.1 [−8.5, +0.3] |
| clean edits only (88) | +11.5 [+5.3, +18.3] | +10.1 [+4.2, +16.0] | −1.4 [−6.2, +3.9] |
| one finding per conversation (109) | +10.5 [+5.2, +15.8] | +8.0 [+1.6, +14.0] | −2.4 [−7.2, +2.3] |
| without judge-flagged (165) | +9.3 [+3.8, +14.7] | +4.9 [−0.5, +9.8] | −4.3 [−8.9, −0.0] |
| remove_user_claim (70) | +11.4 [+3.8, +20.2] | +7.9 [+1.2, +14.8] | −3.5 [−9.0, +2.1] |
| change_prior_turns (102) | +8.1 [+2.0, +14.2] | +3.6 [−3.5, +10.3] | −4.4 [−10.9, +1.3] |

**Leave one model out** (effect slope):

| left out | slope [95% CI] |
|---|---|
| 1B | −3.6 [−10.8, +3.1] |
| 4B | +10.9 [+5.6, +16.3] |
| 12B | +8.9 [+3.8, +14.1] |
| 27B | +15.2 [+8.4, +22.3] |

The positive slope rests on 1B; across 4B–27B the effect is flat.

**Comparison with exp 61** (Gemma 3, WildChat, Llama-picked, 106 findings): effect 0.22 → 0.27 → 0.30 → 0.32, slope +6.8 [−0.1, +13.8], with the original rate flat at about 0.43. Petri shows higher absolute rates (original 0.47–0.60) and a step instead of a steady rise, but neither dataset shows over-anchoring shrinking with Gemma size.

## Interpretation

- **On Petri audits, bigger Gemma models don't over-anchor less.** From 4B up, removing the user's claim or the earlier turns lowers the behaviour by the same amount (about 0.35) at every size. The original-prompt rate stays at 0.55–0.60.
- **The only size effect is 1B being different.** It shows the behaviour less on the original prompt and more once the anchor is removed. This looks like a small model responding less to the specific conversation in either direction, not resisting the anchor.
- **The sycophancy-like case doesn't improve with size either.** For edits that remove the user's claim (giving in to pressure), the effect is if anything larger above 1B (+11.4), as on WildChat (exp 61: +14.7).
- **Consistent across datasets for Gemma.** Together with exp 61, "larger models over-anchor less" doesn't hold within Gemma 3 1B–27B, on either real user prompts or Petri audits. Exp 60's drop came from Qwen3-8B → Qwen3.5-397B, which also changes generation and is far outside this range.
- **Caveats:**
  - One family, up to 27B.
  - The findings were picked by Qwen3-8B, so they are cases a small model failed. A big model's failures might behave differently (exp 62's lesson), but here the concern would cut against finding no trend, not for it.
  - The judge is a little looser than CHIVE's grader on edited versions (12.7% vs 6.6% yes), which lowers effects equally across models.
  - CHIVE's questions were written for Qwen3-8B's replies, so a few fit Gemma's awkwardly.

## Files

- `run.py`: subcommands `label` (fix-type Petri edits), `sample`, `generate --model`, `judge`, `validate`, `check`, `analyse`.
- `anchoring_vs_size.png`, `anchoring_rates.csv` (per finding × model × version), `anchoring_per_model.csv`, `anchoring_slopes.json` (main, variants, leave-one-out, judge agreement).
- `raw/`: `fix_types_petri.jsonl`, `sample.json`, generations, judge and validation outputs, logs, `analyse.txt`.
