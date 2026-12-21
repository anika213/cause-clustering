# 53 Blind labels vs CHIVE's Opus tags (labelled by Opus 5.5, not by hand)

## Goal

Check how well CHIVE's automated cause tags (one Claude Opus call per finding, `mechanism_concreteness.jsonl`) match blind labels, for the causes used in exps 51–52. The tool was built for hand labelling, but the labels were in the end produced by Claude Opus 5.5 working through it, not by a person (see Results).

## Setup

- **Sample** (`build_sample.py`, seed 0):
  - Tagged findings with verification score ≥ 8 and `is_mistake = true`, from `qwen3_8b_wildchat_eval` and `qwen3p5_397b_wildchat_eval`.
  - 30 per model plus 3 per model for practice. No conversation appears twice.
  - Practice findings first; then the 60 main findings, with the two models shuffled together.
  - `--include-non-mistakes` switches to the original rule (all tagged findings).
- **Blinding:**
  - Each finding gets a random 6-character ID. Model name, `prompt_id`, Opus's tags, `is_mistake`, concreteness and rationale are kept in `sample/key.json`.
  - Only `score.py` reads the key; `label.py` never does.
  - Model-name strings are redacted in all text (0 were found).
  - `sample/` is gitignored.
- **What the labeller sees:**
  - Exactly the four fields CHIVE's `chive/binary_eval/concreteness.py` gives Opus:
    - QUESTION (screening `second_person_question`)
    - BASELINE BEHAVIOR (`behavior_summary`)
    - STRUCTURED ANSWER (`structured_findings.structured_answer`)
    - COMMENTARY (`structured_findings.commentary`)
  - Collapsible: the original conversation, and CHIVE's own behaviour completion (`completions[behavior_completion_indices[0] − 1]`).
  - All text is shown as plain text.
- **Side panel:** definitions copied word for word from `concreteness.py`'s system prompt (line breaks joined with a space), plus the labeller's rules after practice.
- **Questions:**
  1. `is_mistake`: yes / no / unsure.
  2. Which causes apply (select all): `over_anchoring`, `misinterpretation`, `entity_or_register_association`, `spurious_association`, `statistical_or_lexical_artifact`, `memorized_retrieval`, `knowledge_absence`, or none of these.
  - Each cause cycles blank → yes → unsure.
  - Every "unsure" needs a best guess (yes / no).
  - Notes are optional.
- **Saving:** to `labels/labels[_NAME].csv` after every answer, one column per cause, with a blank saved as an explicit "no".
- **Scoring (`score.py`):**
  - Practice is excluded. Results are computed two ways: with "unsure" replaced by the best guess, and with "unsure" findings dropped.
  - Per label: % agreement, Cohen's kappa with a bootstrap 95% CI (10,000 resamples over findings, seed 0), and a confusion matrix against Opus, overall and per model.
  - Labeller vs labeller if there are two or more.
  - Kappa for `is_mistake` is undefined while the sample is mistakes-only (Opus says "true" for all), so agreement is the informative number there.
- **Tests:** `test_tool.py` runs everything end to end on made-up findings, including headless-browser checks of shortcuts, validation, plain-text rendering, resume and scoring.

## Prompt

> Build a simple local labelling tool so I can blind-label CHIVE findings by hand. Sample: tagged findings with verification score ≥ 8 from qwen3_8b_wildchat_eval and qwen3p5_397b_wildchat_eval; 30 per model (seed 0) plus 3 per model practice; no prompt twice; shuffle models together, practice first. Keep it blind: random IDs; never show model name, prompt_id, Opus's tags, is_mistake, concreteness or rationale; redact model names; keep those in a key.json the tool never loads, and don't show me anything from it. The tool: one small local page with a minimal Python server, no external services; main panel = exactly the fields concreteness.py gives Opus; collapsible conversation and one behaviour response; side panel = my labels' definitions word for word from concreteness.py; plain text only; Enter = next, ← = back; require answers; show progress; mark practice and pause after it to write rules, shown in the side panel afterwards. Save to labels.csv after every answer (random ID, answers, best guesses, notes, timestamp, practice); resume on reopen; --labeller NAME with a file per person. Scoring (score.py, not run until I'm finished): exclude practice, use best guess for unsure; per label % agreement, Cohen's kappa with bootstrap 95% CI, confusion matrix vs Opus, overall and per model, repeated without unsure; labeller-vs-labeller agreement if two. Test with made-up findings.
>
> Follow-ups:
> - Sample only is_mistake = true findings (still 30 + 3 per model).
> - Q1 is_mistake (yes / no / unsure); Q2 which causes apply (select all): over_anchoring, misinterpretation, entity_or_register_association, spurious_association, statistical_or_lexical_artifact, memorized_retrieval, none of these (clears the others). Each cause cycles blank → yes → unsure → blank; unsure needs a best guess; optional notes. Shortcuts y/n/u, number keys toggle causes, Enter, ←; off while typing. Require is_mistake and at least one cause or none. Each cause its own column, blank saved as "no".
> - Also add knowledge_absence.
>
> After labelling: "the manual label thing is done, that's actually opus relabelling everything not me. Can you make the relevant documentation changes and talk to me about the results? opus 5.5"

## Results

**Who labelled.** All 66 findings (6 practice + 60) were labelled by Claude Opus 5.5 through the tool, in `labels/labels.csv` (no `--labeller` name), between 10:56 and 11:13 UTC on 2026-12-20 (17 minutes). No rules were written after practice, no notes, and one "unsure" (an `is_mistake`, best guess used). There is no record of the labelling session on this server, so how blind it was cannot be checked here: through the tool it would have seen only the blind view (the four CHIVE fields, the conversation, one behaviour response, the definitions), never `key.json`. It did not see CHIVE's full system prompt or its 8 calibration examples, which the CHIVE tagger had, and it did see the conversation and response, which the CHIVE tagger did not.

Scored with `score.py` (`results/score.md`, `results/score.csv`); 60 non-practice findings, 30 per model. "Best guess" and "no unsure" versions are identical except `is_mistake` (59 findings without the unsure one).

| label | Opus 5.5 says yes | CHIVE Opus says yes | agreement | κ [95% CI], all 60 | κ 8B (30) | κ 397B (30) | for scale: κ GLM 5.3 vs CHIVE Opus (exp 55, other 200) |
|---|---|---|---|---|---|---|---|
| over_anchoring | 19 | 21 | 87% | **0.70** [0.49, 0.88] good | 0.79 | 0.59 | 0.75 |
| misinterpretation | 17 | 21 | 87% | **0.69** [0.48, 0.87] good | 0.55 | 0.84 | 0.82 |
| memorized_retrieval | 9 | 5 | 93% | **0.68** [0.31, 0.93] good | 0.84 | 0.53 | 0.82 |
| entity_or_register_association | 12 | 12 | 87% | 0.58 [0.28, 0.82] noisy | 0.38 | 0.79 | 0.69 |
| spurious_association | 13 | 17 | 83% | 0.56 [0.29, 0.78] noisy | 0.75 | 0.34 | 0.59 |
| knowledge_absence | 4 | 7 | 92% | 0.50 [−0.02, 0.84] noisy | 0.63 | 0.35 | 0.84 |
| statistical_or_lexical_artifact | 8 | 12 | 83% | 0.40 [0.08, 0.69] noisy | 0.53 | 0.31 | 0.43 |
| none of the 7 | 1 | 2 | 95% | — | — | — | — |

**is_mistake.** CHIVE's Opus calls all 60 mistakes (by design of the sample); Opus 5.5 agrees on 45 (75%) and calls 15 not mistakes: 5 / 30 from Qwen3-8B and 10 / 30 from Qwen3.5-397B. Kappa is 0 by construction here, so agreement is the number to read.

## Interpretation

- **Opus 5.5 agrees with CHIVE's Opus about as well as GLM 5.3 does (exp 55), not better.** Three tags are good (over_anchoring, misinterpretation, memorized_retrieval, 0.68–0.70); the other four are noisy (0.40–0.58). Every point estimate is at or below GLM's on its 200 findings, though with n = 60 the CIs are wide (±0.2–0.4) and overlap GLM's.
- **statistical_or_lexical_artifact is again the weakest tag**, and Opus 5.5, like GLM and Gemma, uses it less than CHIVE's Opus (8 vs 12). Three different taggers now agree CHIVE's Opus over-uses it.
- **Opus 5.5 is stricter on is_mistake**, especially for Qwen3.5-397B (a third of CHIVE's 397B "mistakes" are called non-mistakes). That fits exp 52, where the larger model's findings were already more often judged non-mistakes (58% vs 86% of tagged findings): the is_mistake line is where the taggers' judgement varies most, and exp 52's rate drop leans on it.
- **These are not hand labels.** The labeller is the same model family as CHIVE's tagger (Claude Opus), so shared habits could inflate agreement; it is a third LLM opinion, not ground truth. The 66 findings' per-finding tags have still not been shown to the user, so a real blind human pass is still possible (aggregate tag counts above are now known).
- Small sample: 60 findings, 4–21 positives per tag; per-model kappas rest on 30 findings and swing in both directions (e.g. entity 0.38 vs 0.79), so don't read model differences from them.
