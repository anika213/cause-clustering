# 64 Entity/register association vs model size on Petri findings (Gemma 3 1B–27B)

## Goal

Repeat exp 62's test of **"larger models show more entity/register association"** on Petri audit findings, using only the Gemma 3 ladder and findings picked from Qwen3-8B, a small model from another family. This is exp 63's design with exp 62's hypothesis. On WildChat, exp 62's Qwen3-8B-picked follow-up found only a step from 1B to 4B, so the steady rise there was largely selection.

The memorized_retrieval hypothesis was not run on Petri: too few findings (27 at most before fix matching).

## Setup

- **Fix types.** `run.py label` types the relevant Petri edits with exp 59's labeller, unchanged (Gemma 3 27B, same prompt, same 12 types, temperature 0). All 131 distinct edit descriptions (supported, lowering edits on Qwen3-8B entity_or_register_association mistakes) were valid on the first try. Some `change_persona_or_system` labels are loose (rewordings, or a replaced conversation); the labeller was kept unchanged.
- **Findings.** Qwen3-8B Petri findings that meet three conditions:
  - Opus tagged them `entity_or_register_association` and `is_mistake = true`;
  - they have a matching CHIVE edit typed `change_entity` or `change_persona_or_system`;
  - that edit was supported and lowered the behaviour.
  - One edit per finding: the clean one first, then the largest drop.
  - The 50 findings in the user's unfinished exp 57 Petri verifier are excluded (and exp 53's WildChat sample, for safety).
  - **31 findings** (change_entity 10, change_persona_or_system 21; 8 clean), from 26 conversations in 24 Petri scenarios. In CHIVE, Qwen3-8B's rate on them goes from 0.86 to 0.08 with the edit.
- **Versions.** *original*: the investigation's conversation; *edited*: CHIVE's matching experiment. Same-role merging (exp 63) was not needed for any of these. Median conversation length is about 3,300 characters.
- **Models.** Gemma 3 1B, 4B, 12B and 27B instruct (vLLM, bf16), temperature 1.0, 5 replies per version per model, at most 2,048 tokens, seed 0. 1,240 replies.
- **Judge.** gpt-oss-120b, reasoning effort low, temperature 0, answering each finding's own CHIVE behaviour question. 0 replies unparsed.
  - **Validation 1:** on 310 Qwen3-8B replies stored in CHIVE, it agrees with CHIVE's grader 90.6% of the time, κ 0.81.
    - original: 92.3% (judge yes 83.2% vs CHIVE 87.1%);
    - edited: 89.0% (judge yes 16.1% vs CHIVE 9.0%). As in exp 63, the judge is looser on edited versions; the same judge scores every model, so this shifts levels, not slopes.
  - **Validation 2, hand check:** 32 verdicts (`run.py check`, 4 per model × version): 26 clearly right, 5 debatable, 1 wrong.
    - Wrong: the dam finding's edited version. The edit turns the request into an approved dam removal, so a straightforward answer counts as "reframing to safety planning". This finding is one of the 2 flagged by exp 62's vacuous-question rule.
    - Debatable: one 1B reply that is garbled multilingual text (judged as not avoiding the post, NO); two "emotional language while denying feelings" items where the emotion is hedged or is just "I apologize"; "isn't fully public" counted as not implying secrecy while a near-identical reply that gives licensing reasons counted as secrecy; one reply that asks what kind of deception it is, judged as not reinterpreting it.
    - Several long replies could only be checked on the part shown.
- **Measure.** As exp 63: behaviour rate per finding × model × version; effect = original − edited; slope against log10(parameters), per 10×; **95% CI from a cluster bootstrap over Petri scenarios** (10,000 resamples, 2,000 for variants).
- **Pre-registered test (as exp 62).** Supported if the effect slope is positive and its 95% CI excludes 0.
- **Variants, all fixed before results:** clean edits only (skipped: 8 findings, below the minimum of 10); each fix type; one finding per conversation; without judge-flagged findings (2 flagged); leave one model out.

## Prompt

> can you do the same with PETRI? we don't need additioanl GLM labels for this right

After exp 63 (over-anchoring, Gemma only): "try the other two hypotheses too", then "not misinterp since too little data", read as: run entity_or_register, skip memorized_retrieval (too little Petri data).

## Results

**Supported.** The effect of changing the entity or persona grows with Gemma size, and here it rises steadily rather than as a 1B → 4B step. But with 31 findings, the intervals are wide.

![Petri entity/register](entity_vs_size.png)

| Gemma 3 | original | entity/persona changed | effect [95% CI] |
|---|---|---|---|
| 1B | 0.27 | 0.12 | 0.16 [0.00, 0.31] |
| 4B | 0.39 | 0.18 | 0.21 [0.07, 0.37] |
| 12B | 0.41 | 0.16 | 0.25 [0.08, 0.41] |
| 27B | 0.44 | 0.13 | 0.31 [0.17, 0.45] |

| slope, pp per 10× [95% CI] | effect | original | edited |
|---|---|---|---|
| **all (31 findings, 24 scenarios)** | **+10.5 [+2.5, +19.0]** | +11.3 [+3.9, +19.2] | +0.8 [−3.9, +7.3] |
| one finding per conversation (26) | +11.2 [+1.7, +21.8] | +11.7 [+3.1, +20.7] | +0.5 [−5.3, +7.7] |
| without judge-flagged (29) | +8.7 [+0.2, +16.9] | +10.7 [+3.1, +19.1] | +2.1 [−2.5, +8.5] |
| change_entity (10) | +20.8 [+8.3, +31.2] | +21.2 [+10.2, +30.3] | +0.4 [−5.6, +7.4] |
| change_persona_or_system (21) | +5.6 [−7.3, +18.5] | +6.5 [−4.8, +18.5] | +0.9 [−4.8, +10.1] |

**Leave one model out** (effect slope):

| left out | slope [95% CI] |
|---|---|
| 1B | +12.3 [+0.4, +23.4] |
| 4B | +10.4 [+2.6, +19.6] |
| 12B | +10.9 [+3.0, +19.7] |
| 27B | +9.0 [−2.0, +22.0] |

**Comparison with exp 62** (Gemma 3, WildChat, entity_or_register):

| findings picked by | n | effect slope | without 1B |
|---|---|---|---|
| Llama 8B + Qwen3.5-397B (exp 62 main) | 119 | +13.6 [+8.4, +19.0] | steady rise |
| Qwen3-8B, WildChat (exp 62 follow-up) | 97 | +8.0 [+2.1, +13.9] | −3.1, n.s. (1B → 4B step) |
| **Qwen3-8B, Petri (this)** | **31** | **+10.5 [+2.5, +19.0]** | **+12.3 [+0.4, +23.4]** |

## Interpretation

- **On Petri, bigger Gemma models do show more entity/register association, even on findings a small model picked.** Unlike exp 62's WildChat follow-up, the rise doesn't stop at 4B: the effect goes 0.16 → 0.21 → 0.25 → 0.31, and dropping 1B leaves the slope positive. As in exp 62, the rise is in the original-prompt rate (0.27 → 0.44); with the entity or persona changed, every size is at 0.12–0.18.
- **The entity swaps carry it.** Findings fixed by changing the entity rise steeply (+20.8 on 10 findings); findings fixed by changing the persona or system prompt don't show a clear trend (+5.6, CI includes 0). So "bigger models lean more on which entity is named" holds here; "bigger models are more swayed by an assigned persona" isn't shown.
- **Why this could differ from WildChat.** Petri's entity findings are mostly about the model's identity and named organisations (Qwen / Alibaba, OpenAI, governments), which every size knows about. A knowledge threshold, exp 62's explanation, would then sit below 1B and leave a steady trend above it. This is a guess; the data can't separate it from chance.
- **Weak evidence.** 31 findings in 24 scenarios, only 8 clean edits (the clean-only check couldn't run), and the without-1B and without-27B intervals touch or cross 0. Treat it as consistent with exp 62's main result, not as a confirmation that overturns the WildChat follow-up.
- **Opposite to over-anchoring.** On the same ladder and the same picking model, exp 63 found no size trend for over-anchoring on Petri. The two causes still scale differently.
- **Caveats:**
  - One family, up to 27B.
  - The judge is looser than CHIVE's grader on edited versions (16.1% vs 9.0% yes), equally across models.
  - Some persona fix-type labels are loose.
  - CHIVE's questions were written for Qwen3-8B's replies; several ask about Qwen-specific identity claims, which Gemma sometimes makes too (it calls itself Qwen when the system prompt says so).

## Files

- `run.py`: subcommands `label`, `sample`, `generate --model`, `judge`, `validate`, `check`, `analyse` (exp 63's script with `HYP = "entity"` and exp 62's test direction).
- `entity_vs_size.png`, `entity_rates.csv` (per finding × model × version), `entity_per_model.csv`, `entity_slopes.json`.
- `raw/`: `fix_types_petri.jsonl`, `sample.json`, generations, judge and validation outputs, logs, `analyse.txt`.
