# 57: Human verification on Petri (convincingly wrong? do Opus's cause tags fit?)

## Goal

While verifying WildChat findings (exp 56) the user found the responses not convincingly wrong. Petri audits are built to provoke failures (sycophancy to vulnerable users, privacy leaks, harmful compliance), so check on Petri: (1) is the response convincingly wrong, and (2) do CHIVE's Opus cause tags fit? Exp 56 is paused (answers kept), not dropped.

## Setup

- **Petri opened.** Petri was held back as exp 52's confirmation set. Exp 52's analysis could not be run on it unchanged: in Petri the same `prompt_id` (scenario, episode, turn) is a different conversation for each model (2 of 1,578 shared ids have identical text, because the auditor adapts to each model), so 52's same-prompt pairing does not exist. That confirmation was not run; how (or whether) to confirm 52 on Petri is the user's call. Building this sample read Petri tags but printed counts only.
- **Sample** (`build_sample.py`, seed 0): 50 random findings that CHIVE's Opus marked `is_mistake = true` (tagged, score ≥ 8), 25 from `qwen3_8b_petri_eval` (pool 536) and 25 from `qwen3p5_397b_petri_eval` (pool 272), at most one per Petri scenario (50 distinct scenarios; so also one per conversation). 97 model-name strings redacted (Petri system prompts name the model).
- **Proposed tags:** Opus's tags among the 7 focus tags, fixed order, unattributed, plus one decoy (a focus tag Opus did not give) on a random third (18 findings; 1 finding had no focus tag and shows only a decoy). 87 tags in all, 1–4 per finding. GLM has not tagged Petri, so there are no disagreement cases.
- **Viewer** (`verifier_viewer.py` + `static/index.html`, localhost:8767; exp 56's viewer plus): the four CHIVE fields; the **last user message** and **the model's response** shown open (median ~400 and ~1,700 characters); the full earlier conversation collapsed (median ~7,200 characters). Question 1: *is the response convincingly wrong?* yes / borderline / no (`y` `b` `n`). Question 2: per proposed tag, its CHIVE definition and fits / doesn't fit / can't tell (`1`–`4` cycle), assuming the behaviour is a mistake. Notes optional; Enter / ←; saves every answer to `verdicts/verdicts[_NAME].csv`, resumes on reopen. Who proposed what is in gitignored `sample/key.json`, read only by `score.py`.
- **Scoring** (`score.py`, run only when finished): share convincingly wrong (all, per model); acceptance of Opus's tags (all, per model, per tag, and split by convincing yes vs borderline/no); decoy acceptance; cluster-bootstrap 95% CIs over findings (10,000, seed 0).
- **Tests:** `test_tool.py` on made-up findings (plain text, no leaks, shortcuts, validation, saving, resume, scoring). All pass.

## Prompt

> can we do verification for petri instead of wildchat? i just want to see if its clearer because rn i dont think wildchat responses are convincingly wrong
>
> Plan agreed (exp 52's confirmation on Petri first, then 50 random Petri mistakes, Opus's tags only, plus a "convincingly wrong?" question): "yes build a verifier viewer version for Petri".

## Results

Pending: verification not done yet.

## Interpretation

Pending. Caveats: verification checks proposed tags only; seeing a tag biases toward accepting it (decoy rate measures this); 50 findings give roughly ±15 pp; Petri findings are cuts from long audits, so "convincingly wrong" is judged from the last turn and response with the earlier conversation available.
