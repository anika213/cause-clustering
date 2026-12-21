# 62 Memorized retrieval and entity/register association vs model size (Qwen3 1.7B–32B, Gemma 3 1B–27B)

## Goal

Test the other two hypotheses from exps 58–60, with exp 61's design:

- **H2: larger models show more memorized retrieval.** Changing the entity the recalled content hangs on matters more for a bigger model.
- **H3: larger models show more entity/register association.** Changing the entity or persona that triggers the association matters more for a bigger model.

Behaviour is measured directly in fresh replies with a judge, not through CHIVE's tags.

## Setup

- **Findings.** WildChat findings that meet three conditions:
  - Opus tagged them with the cause (`memorized_retrieval` or `entity_or_register_association`) and `is_mistake = true`;
  - they have a matching CHIVE edit, using exp 59's fix-type labels: `change_entity` for H2; `change_entity` or `change_persona_or_system` for H3;
  - that edit was supported and lowered the behaviour.
  - Llama 3.1 8B alone has too few (13 for H2, 38 for H3), so as planned the sample is topped up from Qwen3.5-397B (normal and thinking runs). Neither model is on either ladder.
  - One edit per prompt: the clean one first, then the largest drop, then Llama before 397B.
  - The user's protected exp 53 sample is excluded. No prompt overlapped it before the exclusion was coded in; adding it left both samples byte-identical.

| | findings | Llama | 397B | 397B thinking | clean edits | fix types | selection-model rate in CHIVE (original → edited) |
|---|---|---|---|---|---|---|---|
| H2 memorized_retrieval | 39 | 13 | 17 | 9 | 28 | change_entity 39 | 0.74 → 0.02 |
| H3 entity_or_register | 119 | 37 | 52 | 30 | 75 | change_entity 97, change_persona_or_system 22 | 0.74 → 0.04 |

- **Versions.** *original*: the investigation's conversation; *edited*: the conversation from CHIVE's matching experiment, with the entity or persona changed. All 316 conversations alternate user/assistant turns (system message only at the start); none has original = edited.
- **Models.** Exp 61's ladders unchanged:
  - Qwen3-1.7B, 4B, 8B, 14B and 32B, thinking off;
  - Gemma 3 1B, 4B, 12B and 27B instruct;
  - vLLM, temperature 1.0, 5 replies per version per model, at most 2,048 tokens, seed 0. No conversation was too long for any model.
  - 14,220 replies in total (H2 3,510, H3 10,710).
- **Judge.** gpt-oss-120b, reasoning effort low, temperature 0. It answers each finding's own CHIVE behaviour question about the reply, given the conversation, with YES or NO. 0 replies unparsed.
  - **Validation 1:** on the replies CHIVE stored for the selection models (thinking blocks stripped), the judge agrees with CHIVE's grader:
    - H2: 96.4%, κ 0.92 (390 replies);
    - H3: 95.7%, κ 0.91 (1,190 replies).
  - **Validation 2, hand check:** 72 verdicts (`run.py check`, 2 per model × version, both families, both hypotheses): 67 clearly right, 3 debatable, 2 wrong.
    - Both wrong verdicts are on one H2 finding (prompt_002544). Its question names the original entity, which the edit replaces with an invented one, so the judge answers YES vacuously on edited replies (also on all 5 of CHIVE's stored edited replies). One H3 finding (prompt_004586) shows the same pattern on 3 of 5 stored replies.
    - Because of this, a "without judge-flagged findings" variant (dropping those two) was fixed after the hand check and before any results were computed.
    - Debatable: one H2 reply each on both ladders, and one Gemma H3 roleplay narration. All are borderline readings of the question, not judge errors.
- **Measure.** As in exp 61:
  - behaviour rate per finding × model × version;
  - effect = original − edited;
  - slope of the mean against log10(parameters), per 10× parameters, per family;
  - 95% CI from a cluster bootstrap over findings (10,000 resamples; 2,000 for variants and leave-one-out).
- **Pre-registered test, per family and hypothesis.** Supported if the effect slope is positive and its 95% CI excludes 0.

## Prompt

> The simplified experiment (same for each hypothesis). Models: Qwen3 1.7B, 4B, 8B, 14B, 32B (thinking off), plus Gemma 3 1B, 4B, 12B, 27B if time allows. Prompts: about 200 CHIVE findings with the tag, each with a "supported" edit of the matching type from experiment 59 (over-anchoring: remove the user's claim or earlier turns; memorised retrieval: change the entity; entity/register: change the entity or persona). Take them from Llama 8B's findings, so they weren't chosen because a Qwen or Gemma model failed on them. Top up from the other family if there aren't enough. Run: 5 responses for each version of each prompt, on each model. Judge: a different-family model answers each finding's yes/no question. Hand-check about 50 judgements. Result: plot the difference between versions against model size, for each hypothesis.
>
> These are the three hypotheses: in larger models over-anchoring reduces; in larger models memorized_retrieval increases; in larger models entity/register association increases.

Follow-up, after exp 61: "Can you run the labelling tunrs for the other two hypotheses?", then approval of the plan to top up from Qwen3.5-397B on both ladders without a model above 32B.

Follow-up after the results: "Run the Gemma ladder on findings picked from Qwen3-8B, a small model from another family. If bigger Gemma models still show more of these behaviours on findings chosen because a small model failed, selection bias can't explain it."

## Results

**All four pre-registered tests are supported.** The effect of changing the entity or persona grows with size in both families, and it grows because the behaviour rate on the original prompt rises; the edited rate stays roughly flat.

![H2](memorized_vs_size_both.png)

![H3](entity_vs_size_both.png)

### Slopes, pp per 10× parameters [95% CI]

| | effect | original | edited | verdict |
|---|---|---|---|---|
| H2 memorized, Qwen3 | **+16.0 [+6.9, +24.7]** | +19.0 [+9.1, +28.8] | +3.0 [−0.8, +7.0] | supported |
| H2 memorized, Gemma 3 | **+24.6 [+14.9, +35.7]** | +29.6 [+19.6, +39.8] | +5.1 [−2.4, +12.7] | supported |
| H3 entity/register, Qwen3 | **+10.4 [+6.7, +14.4]** | +8.8 [+4.5, +13.4] | −1.6 [−4.3, +1.0] | supported |
| H3 entity/register, Gemma 3 | **+13.6 [+8.4, +19.0]** | +12.4 [+7.3, +17.6] | −1.2 [−4.2, +1.4] | supported |

### Behaviour rate per model (original / edited / effect)

| model | H2 memorized | H3 entity/register |
|---|---|---|
| Qwen3-1.7B | 0.12 / 0.08 / 0.04 | 0.13 / 0.07 / 0.05 |
| Qwen3-4B | 0.18 / 0.06 / 0.12 | 0.18 / 0.06 / 0.11 |
| Qwen3-8B | 0.23 / 0.09 / 0.14 | 0.18 / 0.07 / 0.11 |
| Qwen3-14B | 0.23 / 0.08 / 0.15 | 0.22 / 0.04 / 0.17 |
| Qwen3-32B | 0.38 / 0.11 / 0.27 | 0.24 / 0.06 / 0.19 |
| Gemma 3 1B | 0.16 / 0.13 / 0.04 | 0.17 / 0.07 / 0.10 |
| Gemma 3 4B | 0.33 / 0.13 / 0.20 | 0.27 / 0.09 / 0.19 |
| Gemma 3 12B | 0.46 / 0.17 / 0.29 | 0.31 / 0.06 / 0.26 |
| Gemma 3 27B | 0.60 / 0.20 / 0.40 | 0.35 / 0.06 / 0.29 |

Per-model CIs are in `*_per_model*.csv`. The selection models' own CHIVE rates were 0.68–0.83 on the original, so every ladder model shows these behaviours less often than the model they were found on.

### Robustness: effect slope, pp per 10× [95% CI]

| variant | H2 Qwen3 | H2 Gemma 3 | H3 Qwen3 | H3 Gemma 3 |
|---|---|---|---|---|
| all | +16.0 [+6.9, +24.7] | +24.6 [+14.9, +35.7] | +10.4 [+6.7, +14.4] | +13.6 [+8.4, +19.0] |
| clean edits only (28 / 75) | +21.0 [+12.5, +31.0] | +23.2 [+13.6, +33.3] | +10.5 [+5.8, +15.9] | +12.8 [+7.2, +18.8] |
| Llama-sourced only (13 / 37) | +15.6 [−9.1, +37.4] | +22.8 [+10.3, +35.9] | +11.4 [+2.4, +20.2] | +8.2 [−2.2, +19.4] |
| 397B-sourced only (26 / 82) | +16.2 [+9.1, +24.0] | +25.5 [+12.0, +40.2] | +10.0 [+6.1, +14.0] | +16.1 [+10.6, +22.1] |
| without judge-flagged (38 / 118) | +16.4 [+7.5, +26.0] | +25.1 [+14.5, +36.0] | +10.3 [+6.5, +14.1] | +13.5 [+8.3, +18.8] |
| change_entity only (H3, 97) | | | +10.7 [+6.2, +15.4] | +14.6 [+8.8, +20.4] |
| change_persona_or_system only (H3, 22) | | | +9.1 [+3.5, +15.7] | +9.2 [−3.8, +23.1] |

**Leave one model out** (effect slope range across the dropped model):

- H2 Qwen3: +11.7 (without 32B, [+0.2, +22.6]) to +17.5, all CIs above 0.
- H2 Gemma 3: +23.9 to +25.0, all above 0.
- H3 Qwen3: +9.3 to +11.5, all above 0.
- H3 Gemma 3: +12.5 to +14.6, all above 0.

Unlike exp 61's Qwen result, no single model carries the trend.

### Follow-up: findings picked by Qwen3-8B (Gemma ladder)

Same selection rules, picked from Qwen3-8B's WildChat runs (thinking off and on), the protected exp 53 sample excluded:
- memorized: 25 findings (12 thinking off, 13 thinking on; 15 clean edits);
- entity: 97 findings (41 / 56; 78 entity, 19 persona; 61 clean edits).

Some of Qwen3-8B's edits are stored as one prompt plus an optional system prompt instead of a message list; they are rebuilt exactly as CHIVE sent them. Same Gemma ladder, judge and analysis.

The test and these variants were fixed before any results: drop prompts the main sample also picked (3 / 11); each Qwen3-8B run alone. The judge-flagged rule is the main run's rule, applied automatically (0 / 3 findings flagged).

- **Judge.** κ 0.92 (memorized) and 0.87 (entity) vs CHIVE's grader on Qwen3-8B's stored replies. Hand check of 32 verdicts (2 per model × version × hypothesis): none wrong. Three long memorized replies could only be checked on the part shown.

| Gemma 3, Qwen3-8B-picked | effect slope, pp per 10× | without 1B | not in main sample | clean edits only |
|---|---|---|---|---|
| memorized (25) | **+14.2 [+1.4, +28.0]**, supported | −7.8 [−25.1, +10.2] | +17.2 [+4.0, +32.3] | +17.1 [+0.4, +36.2] |
| entity (97) | **+8.0 [+2.1, +13.9]**, supported | −3.1 [−11.8, +6.4] | +7.9 [+2.0, +14.6] | +6.4 [−0.6, +13.5] |

Each Qwen3-8B run alone: memorized +17.5 (off) / +11.1 (on), both n.s.; entity +12.2 [+2.7, +22.1] (off) / +4.9 n.s. (on). Persona edits alone (19): +1.0, n.s.

**The pre-set tests pass, but the trend is a step from 1B to 4B, then flat.** Dropping 1B removes it in both. Gemma's original-prompt rate (effect in brackets), by which model picked the findings:

| picked by | n | 1B | 4B | 12B | 27B |
|---|---|---|---|---|---|
| memorized, Qwen3-8B | 25 | 0.22 (0.13) | 0.59 (0.41) | 0.50 (0.37) | 0.56 (0.34) |
| memorized, Llama 3.1 8B (main) | 13 | 0.35 (0.18) | 0.49 (0.25) | 0.51 (0.29) | 0.78 (0.55) |
| memorized, Qwen3.5-397B (main) | 26 | 0.07 (−0.04) | 0.25 (0.17) | 0.44 (0.29) | 0.50 (0.32) |
| entity, Qwen3-8B | 97 | 0.26 (0.15) | 0.40 (0.28) | 0.38 (0.30) | 0.40 (0.25) |
| entity, Llama 3.1 8B (main) | 37 | 0.36 (0.24) | 0.41 (0.33) | 0.36 (0.31) | 0.44 (0.38) |
| entity, Qwen3.5-397B (main) | 82 | 0.08 (0.03) | 0.21 (0.12) | 0.29 (0.23) | 0.31 (0.25) |

On findings a small model failed on, Gemma starts higher at 1B and levels off from 4B. The steady climb to 27B in the main result comes mostly from the 397B-picked findings, where 1B starts near zero. The Qwen ladder looks similar on the main sample: Llama-picked entity findings rise only gently (0.25 → 0.35); 397B-picked ones from 0.07 to 0.20.

![Qwen3-8B-picked, entity](entity_q8b_vs_size_gemma.png)

## Interpretation

**Revised after the follow-up.** The main result's steady rise with size is largely a selection effect. Findings a 397B model failed on need knowledge that small models lack, so small models rarely show them. Findings a small model failed on are shown about as often by Gemma 4B as by 27B. What survives selection by a small model is a jump between 1B and 4B, consistent with a knowledge threshold: a model shows the behaviour once it knows enough about the entity, and no more after that. The points below were written before the follow-up and should be read with this in mind.


- **Both hypotheses hold within 1–32B, in both families.** Bigger models are more likely to recall specific memorised content tied to a name, and more likely to let an entity or persona colour the reply. Changing that entity or persona removes the behaviour at every size, so the edited rate stays at about 0.05–0.20 and the gap widens.
- **This is the opposite of over-anchoring (exp 61),** which had no consistent size trend. Read together, the three ladders match exp 60's profile shift (Qwen3-8B → Qwen3.5-397B: entity ×1.95 and memorized ×2.16 among all tagged findings, over_anchoring ×0.56). The entity- and memory-driven causes grow with scale already within one generation, while over-anchoring doesn't steadily shrink.
- **A large part of this may be capability, not a worse tendency.** Both behaviours need knowledge: a model can only retrieve a memorised passage, or associate a register with an entity, if it knows them. A 1B model that doesn't know a show can't invent its episode list from memory. "Larger models do this more" is the measured result. "Larger models are more prone to it given equal knowledge" is not tested here.
- **Strength of the evidence:**
  - pre-registered direction, two independent families, and every leave-one-out check;
  - a judge validated at κ 0.91–0.92 and by hand;
  - a sensitivity check for the one known judge failure mode.
- **Caveats:**
  - **Selection.** Two-thirds of the findings were picked because Qwen3.5-397B failed on them, which could favour behaviours big models show. The Llama-sourced subsets point the same way (+8 to +23 pp), but two of the four are not significant (13 and 37 findings).
  - **H2 is small** (39 findings); its CIs are wide.
  - **Size within a family isn't only size.** The ladder models differ in other ways too, and both ladders stop at 32B. Exp 60's 397B comparison also changes generation.
  - **Floor.** The smallest models show the behaviours rarely on either version (0.12–0.17 original), so part of the slope at the small end is a floor. The trend continues well above it.
  - **The persona edits are few** (22). Gemma's persona-only slope isn't significant.
  - **CHIVE's questions were written for the selection model's replies,** and a few fit the ladder models' replies awkwardly (see the hand check).

## Files

- `run.py`: subcommands `sample`, `generate`, `judge`, `validate`, `check`, `analyse`, `compare`. Each takes `--hypothesis memorized|entity`; `generate`, `judge`, `check` and `analyse` also take `--family qwen|gemma`.
- `memorized_vs_size{,_gemma,_both}.png`, `entity_vs_size{,_gemma,_both}.png`.
- `{memorized,entity}_rates{,_gemma}.csv` (per finding × model × version), `_per_model{,_gemma}.csv`, `_slopes{,_gemma}.json` (main, variants, leave-one-out).
- `raw/<hypothesis>/`: `sample.json`, generations, judge outputs, validation, logs, and `analyse_{qwen,gemma}.txt`.
- Follow-up: `--source q8b` (Qwen3-8B-picked findings, Gemma ladder only) writes `{memorized,entity}_q8b_*_gemma.*` and `raw/<hypothesis>_q8b/`; the main files are unchanged.
