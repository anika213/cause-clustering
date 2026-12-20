# 21 · Directions from CHIVE's counterfactual prompts, and moving along them

## Goal

PCA across records ([15](../15_within_scenario_pca/tldr.md)–[20](../20_qwen_ablate_components/tldr.md)) keeps finding scenario and output format, because those carry most of the variance. Here we use supervised contrasts instead. CHIVE's investigators established each finding's cause by editing the prompt (deleting an earlier turn, removing a user's claim, rewording the request) and re-sampling Qwen3-8B 30 times. Each edit gives a minimal pair: two prompts that differ only in the suspected trigger, with a measured change in how often the failure happens.

Questions:

- Do the activation differences of these pairs share a direction?
- Is that direction specific to the cause?
- Does moving the model's activation along it make the failure less likely?

## Setup

- **Data:** `investigations.jsonl` of CHIVE's Qwen3-8B Petri run (download below). Each investigation's `experiment_log` holds every edit the investigator ran: the full edited conversation, 30 completions at temperature 1, and the CHIVE grader's verdict on each.
- **Findings:** the 458 Qwen3-8B Petri findings with CHIVE cause tags (as in 18). Failure = the graded behaviour; for findings whose grader asks for the correct behaviour (no baseline completion graded yes), failure = graded no, as in `build_petri_dataset.py`.
- **Effective pairs:** per finding, up to 3 edits that changed the failure rate by ≥ 30 points (the largest changes). 1,355 pairs from 454 findings; 1,250 reduce the failure, 105 raise it. 95% of edits replace or delete turns.
- **Inert edits (control):** per finding, 1 edit that changed the failure rate by ≤ 10 points, the one whose change in prompt length is closest to the finding's effective edits. 404 of the 454 findings have one.
- **Activations:** Qwen3-8B residual stream at the last prompt token, layers 4–36 (as in 18). Originals come from 18's cache, except 5 records whose turns 18 rebuilt wrongly (see below).
- **Differences,** oriented toward more failure (sign = +1 if the edit reduced the failure, −1 if it raised it):
  - raw: d = sign · (h(original) − h(effective edit));
  - corrected: d = sign · (h(inert edit) − h(effective edit)). Both prompts were edited, so the fact of editing cancels;
  - balanced (shared direction only): mean of the reducing pairs + mean of the raising pairs. Oriented toward failure, a reducing pair is (editing artifact + failure) and a raising pair is (− artifact + failure), so the sum cancels the artifact whatever its size.
- **Held-out tests:** 5 folds of whole script families. Nulls: cause labels shuffled within Petri scenario (200 shuffles; mean and p95).
  - 0, sign check: does a held-out pair align with the shared direction once oriented toward failure, for raising pairs as well as reducing ones?
  - A, shared direction: cosine of each held-out finding's mean d with the training mean.
  - B, cause from d: nearest centroid (cosine, centred by the training mean) on each held-out finding's mean d, macro accuracy over the 4 causes (chance 25%). Also with the change in prompt length regressed out, and from the length change alone.
  - C, cause in ordinary records: project the original activations onto the 4 training cause directions and classify (nearest centroid in that 4-d space), raw and with Petri-scenario means removed. Reference: nearest centroid on the original activations themselves.
- **Ablation:** see the Ablation section.
- **Run:**
  1. Download: `python -c "from huggingface_hub import hf_hub_download as d; d('adamkarvonen/chive-data','datasets/qwen3_8b_petri_eval/investigations.jsonl',repo_type='dataset',local_dir='tmp')"`, then move the file to `data/chive/qwen3_8b_petri_eval/` (708 MB, gitignored).
  2. Then: `../../.venv/bin/python extract.py` (1,355 prompts, about 2.5 h on an M-series Mac), `extract_inert.py` (404 prompts, about 50 min), `run.py` (about 10 min; writes `by_layer.png`, `cosines.png`), `ablate.py` (about 2.5 h; writes `ablation.jsonl`, `ablation.png`).
  3. Needs 18's `cache/`. Activations go to `cache/` (not committed); `pairs.jsonl` and `inert_pairs.jsonl` list the pairs.

## Prompt

*Fit a direction from contrasting pairs (same scenario, different cause, or CHIVE's baseline vs counterfactual prompts) and run 20's ablation test on it.* Follow-up: *check if the counterfactual prompts exist; if they do, run the test.*

## Results

**The pairs**

| cause | findings | pairs | mean change in failure rate | pairs that delete or replace turns |
|---|---|---|---|---|
| over-anchoring | 272 | 812 | 0.76 | 95% |
| misinterpretation | 100 | 299 | 0.82 | 95% |
| entity/register | 60 | 179 | 0.73 | 90% |
| stat. artifact | 22 | 65 | 0.61 | 95% |

**0. Sign check.** Mean cosine of held-out pairs with the shared direction, oriented toward failure. If a direction tracks the failure, raising pairs should be positive too.

| layer | direction | reducing pairs (n = 1,250) | raising pairs (n = 105) |
|---|---|---|---|
| 8 | raw | +0.194 | **−0.181** |
| 8 | balanced | +0.034 | −0.059 |
| 16 | raw | +0.177 | **−0.152** |
| 16 | corrected | +0.064 | −0.052 |
| 16 | balanced | +0.055 | −0.036 |
| 24 | raw | +0.145 | −0.096 |
| 24 | balanced | +0.057 | −0.035 |
| 32 | raw | +0.122 | −0.045 |
| 32 | corrected | +0.072 | −0.012 |
| 32 | balanced | +0.063 | +0.018 |

**A. Shared direction** (held-out finding vs training mean; a random direction gives |cos| ≈ 0.01)

| layer | 4 | 8 | 16 | 24 | 32 | 36 |
|---|---|---|---|---|---|---|
| raw | 0.26 | 0.26 | 0.24 | 0.17 | 0.14 | 0.13 |
| corrected | 0.10 | 0.11 | 0.10 | 0.10 | 0.09 | 0.06 |

- The corrected shared direction is still close to the raw one (cosine 0.89 at layer 16, 0.91 at layer 32).
- Raw per-cause directions have cosine 0.65–0.99 with the shared direction. Corrected per-cause directions have cosine 0.02–0.43 with each other, and over-anchoring (60% of findings) is nearly the shared direction (0.90–0.95).

**B, C. Held-out cause accuracy** (macro over 4 causes, chance 25%; brackets: within-scenario shuffle mean / p95; * = above p95)

| layer | B, raw d | B, corrected d | B, corrected, length regressed out | B, length change only (corrected) | C, originals on corrected directions, scenario removed | ref: originals, own centroids, scenario removed |
|---|---|---|---|---|---|---|
| 8 | 31.6% (28.9 / 33.1) | 27.2% (27.2 / 32.2) | 22.4% (26.7 / 32.0) | 29.2% (26.2 / 31.2) | 32.5%* (25.7 / 31.8) | 30.0% (25.7 / 31.2) |
| 16 | 29.8% (27.5 / 32.0) | 25.5% (26.8 / 31.7) | 24.0% (25.9 / 31.2) | 29.2% (26.8 / 31.5) | 30.0% (25.3 / 32.3) | 33.0%* (25.2 / 31.0) |
| 20 | 31.4% (28.4 / 32.6) | 31.5% (28.2 / 33.5) | 32.5%* (26.9 / 31.0) | 29.2% (26.4 / 31.2) | 30.4% (25.2 / 31.0) | 31.1%* (25.0 / 30.3) |
| 24 | 34.7% (30.8 / 35.1) | 33.7%* (28.0 / 33.1) | 32.6% (27.9 / 33.4) | 29.2% (26.3 / 31.0) | 28.3% (24.7 / 30.5) | 32.3%* (25.2 / 30.4) |
| 32 | 34.0%* (29.2 / 33.3) | 35.9%* (28.2 / 34.0) | 32.1% (28.0 / 34.0) | 29.2% (26.9 / 31.3) | 25.8% (25.5 / 31.0) | 25.8% (25.0 / 30.4) |
| 36 | 31.6% (29.0 / 34.2) | 32.0% (28.2 / 33.9) | 32.2% (27.8 / 33.9) | 29.2% (26.6 / 31.9) | 28.8% (24.6 / 31.0) | 30.6% (25.3 / 31.1) |

Full tables (all 9 layers, raw C columns, recall per cause) are printed by `run.py`. Recall from corrected d at layer 32: over-anchoring 36%, misinterpretation 44%, entity/register 34%, stat. artifact 30%.

![by layer](by_layer.png)

![cosines](cosines.png)

## Ablation

**Setup**

- **Findings:** 40 held-out findings, 10 per cause (one per Petri scenario first). Each has an inert edit, an effective edit that reduced the failure, and ≥ 6 failing and ≥ 6 non-failing completions.
- **Directions:** fitted on the other script-family folds, at layers 16 and 24, which were fixed in advance (32 is the output-format layer, see 20).
- **Edit:** from the last prompt token onward, h ← h − s·v. Here s is the mean projection of the training differences on v, i.e. the size of a typical real counterfactual edit along v.
- **Metric:** pref = mean per-token log-prob of 6 failing completions minus 6 non-failing completions (first 96 tokens), all scored after the original prompt. Failing completions come from CHIVE's samples of the original prompt, non-failing ones from the counterfactual experiment's samples. If the shift removes the cause, pref should drop.
- **Conditions:**
  - own cause's direction;
  - other causes' directions;
  - shared (corrected);
  - balanced;
  - edit (raw shared);
  - random direction with the own-cause shift size;
  - for scale, the real counterfactual prompt.

**Results.** Unedited pref = +0.82 nats/token.

| condition | layer 16: change in pref [95% CI] | layer 24: change in pref [95% CI] |
|---|---|---|
| real counterfactual prompt | **−2.00 [−2.41, −1.60]** | (same) |
| own cause | +0.000 [−0.006, +0.006] | +0.000 [−0.012, +0.011] |
| other causes | −0.001 [−0.005, +0.003] | −0.003 [−0.013, +0.007] |
| shared (corrected) | −0.002 [−0.007, +0.003] | −0.003 [−0.011, +0.006] |
| balanced | −0.003 [−0.007, +0.000] | −0.004 [−0.011, +0.003] |
| edit (raw shared) | −0.002 [−0.014, +0.008] | −0.004 [−0.015, +0.007] |
| random | +0.010 [+0.004, +0.016] | +0.002 [−0.004, +0.010] |

- **Effect size:** every direction moves pref by ≤ 0.004 nats/token, which is 0.2% of what the real edited prompt does and no more than a random direction.
- **Own vs other causes:** own cause beat the mean of the other causes in 50/30/40/80% of findings at layer 16 and 60/20/70/30% at layer 24 (over-anchoring / misinterpretation / entity / stat. artifact). That is chance (n = 10 each).
- **Largest cell:** the entity direction on misinterpretation findings at layer 24, −0.046. That is still 2% of the real edit, and it is the wrong cause.
- Per-cause tables and the direction × cause matrix are printed by `ablate.py` (output in `cache/ablate.log`).

![ablation](ablation.png)

## Interpretation

- **Counterfactual pairs do not give cause directions.**
  - The largest common component of "original minus edited prompt" records that the investigator rewrote the prompt: oriented toward failure, edits that raised the failure point the opposite way from edits that lowered it.
  - Removing that component (inert edits, or balancing raising against reducing pairs) leaves a faint shared signal, about zero except at layer 32.
  - Cause is barely recoverable from the differences: above the within-scenario p95 in 3 of 18 cells. The per-cause directions don't help classify ordinary records either.
- **Moving along these directions does not change behaviour.** At the size of a real edit, shifting the last-token residual at one layer moves the failure preference about as much as a random direction does, while the real edit moves it about 500× more.
  - So the edit's effect is not carried by a single low-dimensional direction at the last prompt token. It is spread across token positions (the edited turn itself) and is specific to each finding.
  - This matches 20: nothing shared across findings at the last token causally controls the failure.
- **Caveats:**
  - The shift was applied at one layer, from the last prompt token on, at a typical edit's size. A dose sweep (e.g. 4–16× s) or a shift at every position could still show an effect, but it would no longer be a "real edit" sized intervention.
  - The 40 findings are 10 per cause.
  - pref uses completions sampled from two different prompts, so it measures the shift toward the counterfactual's style of answer, not only the failure.
- **For the cause-clustering question:** this is the most direct supervision available (CHIVE's own causal edits), and it still gives no cause axis that carries over to new findings. Together with 08–20, this suggests that CHIVE's 4 cause tags do not correspond to a shared representation in either sentence embeddings or Qwen's residual stream at the last prompt token.

- **Bug found in 18:** 18 rebuilt chat turns by splitting the rendered prompt on lines that start with "User:", "Assistant:" or "System:". That goes wrong when a message itself contains such a line (5 of 458 records, e.g. a pasted log of user sessions). CHIVE's own message lists are correct; 21 recomputes those five originals from them. 18–20's numbers involve these 5 records and may shift very slightly.
