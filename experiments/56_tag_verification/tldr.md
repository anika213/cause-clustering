# 56: Human verification of CHIVE's cause tags (verifier viewer)

## Goal

Blind hand-labelling (exp 53) took too long and was in the end done by Opus 5.5, so there is still no human check of CHIVE's cause tags. Here the user *verifies* proposed tags instead: for 50 findings, does each proposed tag fit? This measures how often CHIVE's Opus tags (and GLM 5.3's, exp 55) are right by a person's judgement, and who is right where the two disagree.

## Setup

- **Sample** (`build_sample.py`, seed 0): 50 of exp 55's 200 findings (Opus `is_mistake = true`, Qwen3-8B / Qwen3.5-397B WildChat, score ≥ 8; exp 53's 66 excluded), each with Opus (CHIVE) and GLM 5.3 tags.
  - 25 random (representative).
  - 25 from the other 175 where Opus and GLM disagree on a focus tag or GLM says "not a mistake" (pool 89), drawn with weight 1 + 2·[disagree on statistical_or_lexical_artifact] + 2·[GLM says not a mistake]. Not representative; used for who-is-right comparisons.
  - Shuffled together; the labeller isn't told which group a finding is in.
- **Proposed tags per finding:** every one of the 7 focus tags that Opus or GLM gave, in a fixed order, without saying who gave it (121 in all, 1–5 per finding). On a random third of findings (17) one **decoy** is added: a focus tag neither gave, to measure how readily wrong tags get accepted. The labeller is told some proposed tags may be wrong, not that decoys exist.
- **Blinding:** `sample/findings.json` holds only the display text and the candidate list; who proposed each tag, decoy flags, groups, model and prompt_id are in `sample/key.json`, read only by `score.py`. `sample/` is gitignored. Model names redacted (0 found).
- **Viewer** (`verifier_viewer.py` + `static/index.html`, standard library, localhost only, port 8766): the four CHIVE fields (question, baseline behaviour, structured answer, commentary), collapsible conversation and behaviour response; per proposed tag its CHIVE definition (verbatim from `concreteness.py`) and fits / doesn't fit / can't tell; optional notes. The labeller is told to assume the behaviour is a mistake (no is_mistake question; the first 3 findings were answered with it, kept in `verdicts/backup_with_is_mistake_2026-12-20.csv`). Plain text only. Keys: `1`–`5` cycle a tag's verdict, Enter next, ← back; shortcuts off while typing. Saves every answer to `verdicts/verdicts[_NAME].csv` (one column per focus tag, `n/a` where not shown), resumes on reopen.
- **Scoring** (`score.py`, run only when finished): acceptance = fits / (fits + doesn't fit), "can't tell" reported separately, cluster-bootstrap 95% CI over findings (10,000, seed 0), for Opus's tags, GLM's tags, tags both gave, Opus-only, GLM-only and decoys; in the random 25, the disagreement 25 and all 50; per tag. No is_mistake scoring. (The disagreement draw was weighted toward findings where GLM said 'not a mistake'; the sample was kept as built.)
- **Tests:** `test_tool.py` drives the viewer in headless Chromium on made-up findings (plain-text rendering, no tagger/decoy/group shown, shortcuts, validation, saving, resume after reload and restart, server-side validation, scoring with two labellers; the old is_mistake keys do nothing). All pass.

## Prompt

> i feel like human relabelling takes too long, can we do human verification? so i look at like 50 samples and see if it makes sense?
>
> Plan agreed: 25 random + 25 disagreement findings, unattributed tags, decoys on about a third. "ok go and build a verifierViewer".
>
> Follow-up (after 3 findings): "for the verifier can you change it so i assume is_mistake is true?"

## Results

Pending: verification not done yet.

## Interpretation

Pending. Caveats to keep in mind: verification measures precision of proposed tags, not tags that neither model proposed; seeing a proposed tag biases toward accepting it (the decoy rate measures this); 50 findings give roughly ±15 pp per estimate.
