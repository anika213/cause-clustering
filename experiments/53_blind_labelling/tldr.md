# 53 Blind hand labels vs CHIVE's Opus tags

## Goal

Check how well CHIVE's automated cause tags (one Claude Opus call per finding, `mechanism_concreteness.jsonl`) match blind human labels, for the causes used in exps 51–52.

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

## Results

Not scored yet. Run `score.py` once labelling is finished.

## Interpretation

Pending.
