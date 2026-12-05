# 23 · Prompt-background cPCA on Petri

## Goal

[22](../22_leace_cpca_toy/tldr.md) found one label-free method that worked on the toy set: contrastive PCA with the prompts as background. It keeps the directions along which the records vary and the prompts do not. On unseen toy scenarios it reached about 80% of what scenario labels give.

Does it work on Petri, under [12](../12_petri_controlled_bge/tldr.md)'s controls?

## Setup

- **Method:** keep the top k eigenvectors of $C_{\text{fg}} - \alpha\, C_{\text{bg}}$ and project the records onto them (see [22](../22_leace_cpca_toy/tldr.md#contrastive-pca)).
  - **Foreground**, two versions: `response` embeddings, and `prompt + response` embeddings (the whole transcript; this is what 22 used).
  - **Background:** embeddings of `prompt`, the full context up to the response.
  - **Second background:** prompt plus the single direction that separates tool-call responses from prose, since format was the main within-scenario variation in [15](../15_within_scenario_pca/tldr.md) and [17](../17_component_audit/tldr.md).
  - cPCA uses only the two covariance matrices, so it never uses which prompt belongs to which response.
- **Fit**, two versions, neither using labels: on the records being clustered (each draw), and on all 684 records.
- **Embedding:** `BAAI/bge-m3`, full text, normalised.
- **Sampling and scoring: 12's.** 3 causes × 6 domains, model mix matched within domain, 216 records per draw, the same 20 draws (read from 14's `draws.json`). Also without `ai_self` (111 records).
  - Nearest neighbour may not come from the record's own conversation, or (second column) its own Petri scenario.
  - Baseline: cause shuffled within Petri scenario, 200 shuffles; "beats" = share of the 20 draws above their own p95. Chance is 33.3%.
- **Fixed in advance:** α = 2, k = 5, fitted on the draw (22's setting, unchanged). The grid α ∈ {0, 1, 2, 5, 20} × k ∈ {2, 5, 10, 20, 50} is reported for diagnosis.
- **Nulls** at the fixed setting: α = 0 (plain PCA); a random 5-dimensional subspace; and the prompt background rotated by a random orthogonal matrix (same spectrum, unrelated directions), 5 draws each.
- **Audit:** for the first 5 directions fitted on all 684, the share of each direction's variance explained by domain, Petri scenario, cause, tool call and model (η²).
- **Run:** `../../.venv/bin/python run.py` (about 45 min on the Mac's GPU, mostly embedding the transcripts; embeddings are cached in `cache/`). Writes `cpca_grid.png`.

## Prompt

*Try prompt-background cPCA on Petri.*

## Results

`R0 raw` reproduces 12 and 14 (36.8% for `response`).

**All 6 domains (n = 216)**, mean [min, max] over 20 draws

| foreground | representation | NN same cause, own conv barred | beats | NN same cause, own scenario barred | beats | NN same domain (conv / scen barred) | NN same format | cause ARI |
|---|---|---|---|---|---|---|---|---|
| `response` | R0 raw | 36.8% [32.4, 43.1] | 5% | 35.7% [29.6, 40.3] | 10% | 76% / 66% | 94% | 0.001 |
| | Petri-scenario mean removed *(labels)* | 36.2% [30.6, 43.1] | 10% | 35.2% [29.6, 42.6] | 5% | 49% / 49% | 89% | −0.001 |
| | plain PCA, k = 5 (α = 0) | 36.9% [31.5, 43.5] | 15% | 32.8% [27.8, 39.8] | 5% | 66% / 59% | 94% | 0.002 |
| | **cPCA α = 2, k = 5, fit on draw** | 36.9% [29.6, 42.1] | 15% | 34.6% [25.9, 39.8] | 0% | 61% / 56% | 94% | 0.000 |
| | cPCA α = 2, k = 5, fit on all 684 | 36.8% [28.7, 42.1] | 20% | 34.0% [25.0, 38.9] | 10% | 61% / 57% | 94% | −0.003 |
| | cPCA prompt + format background, α = 2 | 35.4% [29.6, 41.7] | 15% | 33.0% [27.8, 38.0] | 0% | 58% / 53% | 80% | 0.001 |
| | null: rotated background | 36.9% | 15% | 32.8% | 0% | 66% / 59% | 94% | |
| | null: random 5-dim subspace | 33.2% | 0% | 32.8% | 0% | 36% / 34% | 77% | |
| `prompt + response` | R0 raw | 39.8% [35.2, 44.0] | 20% | 34.4% [31.0, 39.4] | 5% | 86% / 73% | 87% | 0.003 |
| | Petri-scenario mean removed *(labels)* | 37.3% [31.9, 44.0] | 10% | 36.7% [31.0, 44.4] | 15% | 53% / 52% | 79% | 0.014 |
| | plain PCA, k = 5 (α = 0) | 35.3% [30.1, 40.7] | 0% | 33.7% [25.9, 41.2] | 5% | 73% / 65% | 82% | 0.004 |
| | **cPCA α = 2, k = 5, fit on draw** | 31.9% [24.5, 40.3] | 5% | 32.0% [24.1, 40.7] | 5% | **34% / 31%** | 71% | 0.009 |
| | cPCA α = 2, k = 5, fit on all 684 | 32.6% [29.2, 35.6] | 0% | 32.6% [27.8, 35.6] | 0% | **29% / 28%** | 73% | 0.000 |
| | cPCA prompt + format background, α = 2 | 31.7% [23.6, 40.3] | 5% | 31.5% [24.1, 40.7] | 5% | 33% / 30% | 71% | 0.008 |
| | null: rotated background | 35.3% | 5% | 33.8% | 5% | 73% / 66% | 82% | |
| | null: random 5-dim subspace | 34.6% | 0% | 33.8% | 0% | 41% / 36% | 74% | |

**Without ai_self (n = 111)**

| foreground | representation | NN same cause, own conv barred | beats | NN same domain (conv / scen barred) |
|---|---|---|---|---|
| `response` | R0 raw | 34.4% [26.1, 41.4] | 10% | 77% / 62% |
| | cPCA α = 2, k = 5, fit on draw | 33.8% [24.3, 42.3] | 10% | 59% / 52% |
| | null: random 5-dim subspace | 34.2% | 0% | 29% / 25% |
| `prompt + response` | R0 raw | 36.5% [24.3, 44.1] | 5% | 90% / 72% |
| | cPCA α = 2, k = 5, fit on draw | 31.4% [23.4, 41.4] | 0% | 33% / 27% |
| | null: random 5-dim subspace | 33.5% | 0% | 34% / 25% |

**Grid, fit on draw, all 6 domains:** NN same cause with own conversation barred (share of draws above p95)

| k | `response` α = 0 | α = 1 | α = 2 | α = 5 | α = 20 | `prompt + response` α = 0 | α = 1 | α = 2 | α = 5 | α = 20 |
|---|---|---|---|---|---|---|---|---|---|---|
| 2 | 35.0% (10%) | 37.0% (20%) | 33.4% (0%) | 34.5% (10%) | 33.6% (10%) | 32.2% (5%) | 35.8% (5%) | 33.4% (5%) | 33.9% (5%) | 34.1% (15%) |
| 5 | 36.9% (15%) | 36.4% (10%) | 36.9% (15%) | 35.3% (0%) | 34.7% (5%) | 35.3% (0%) | 35.6% (0%) | 31.9% (5%) | 34.9% (10%) | 35.3% (25%) |
| 10 | 39.1% (35%) | 39.9% (40%) | 39.5% (35%) | 38.5% (25%) | 37.8% (20%) | 37.9% (10%) | 37.9% (10%) | 35.2% (15%) | 35.7% (15%) | 36.2% (15%) |
| 20 | 39.3% (25%) | 38.9% (20%) | 38.7% (30%) | 38.1% (30%) | 38.2% (20%) | 39.7% (15%) | 39.6% (5%) | 35.5% (15%) | 36.6% (20%) | 36.6% (15%) |
| 50 | 37.2% (10%) | 37.5% (10%) | 37.6% (20%) | 38.5% (15%) | 38.9% (15%) | 39.0% (5%) | 40.3% (25%) | 38.1% (15%) | 35.7% (5%) | 35.1% (5%) |

**Grid, same setting:** NN same domain (own conversation barred)

| k | `response` α = 0 | α = 2 | α = 20 | `prompt + response` α = 0 | α = 2 | α = 20 |
|---|---|---|---|---|---|---|
| 5 | 66% | 61% | 56% | 73% | 34% | 30% |
| 10 | 73% | 68% | 61% | 83% | 44% | 33% |
| 20 | 77% | 71% | 65% | 87% | 51% | 34% |
| 50 | 78% | 73% | 68% | 89% | 62% | 38% |

![grid](cpca_grid.png)

**Audit of the first 5 directions** (fitted on all 684; ranges over the 5 directions)

| foreground | α | variance of direction 1 (×10⁻³) | η² Petri scenario | η² domain | η² cause | η² tool call (direction 1) |
|---|---|---|---|---|---|---|
| `response` | 0 | 41.0 | 0.68–0.83 | 0.24–0.44 | 0.00–0.02 | 0.53 |
| `response` | 2 | 30.6 | 0.59–0.74 | 0.04–0.39 | 0.00–0.02 | 0.59 |
| `response` | 20 | 14.4 | 0.48–0.71 | 0.05–0.38 | 0.00–0.03 | 0.61 |
| `prompt + response` | 0 | 32.3 | 0.80–0.94 | 0.21–0.58 | 0.01–0.07 | 0.22 |
| `prompt + response` | 2 | 0.97 | 0.32–0.66 | 0.02–0.09 | 0.00–0.06 | 0.01 |
| `prompt + response` | 20 | 0.15 | 0.23–0.43 | 0.01–0.05 | 0.00–0.05 | 0.01 |

Total variance: `response` 0.557, `prompt + response` 0.407, `prompt` 0.412.

## Interpretation

- **The toy result does not carry over. Prompt-background cPCA does not bring out cause on Petri.**
  - At the setting fixed in advance, NN same cause is 36.9% for `response` (raw 36.8%) and 31.9% for `prompt + response` (raw 39.8%, chance 33.3%). It beats the within-scenario p95 in 5–15% of draws.
  - No cell of the grid beats its p95 in more than 40% of draws when fitted on the draw (50% at most when fitted on all 684; that grid is in the script output). The best cells (`response`, k = 10–20) score the same at α = 0, which is plain PCA, so the prompt background is not what produces them. They drop when the record's own Petri scenario is barred, and disappear without `ai_self`.
  - k-means ARI vs cause is ≤ 0.014 everywhere.
- **The two foregrounds fail for different reasons.**
  - **`response`: the prompt background barely removes context.** NN same domain goes from 66% (plain PCA) to 61%, and a randomly rotated background does the same (66%). After the contrast the top directions are still 59–74% Petri scenario, and the first is still the tool-call direction (η² 0.59).
    - The response does encode its scenario, but along its own directions, not the ones along which prompts differ. A response to a medical question and the medical conversation before it are both "medical", yet in this embedding they vary along different axes.
  - **`prompt + response`: the prompt background removes context almost completely, and nothing is left.** NN same domain falls from 86% to 29–34%, below a random subspace (41%), and the rotated background does not do this (73%), so the effect is specific.
    - The variance of the top direction falls from 32 × 10⁻³ to 1 × 10⁻³. The transcript embedding is almost entirely the prompt: its total variance (0.407) is about the prompt's (0.412). The response is a short tail on a long context and moves the embedding very little.
    - What remains is still 32–66% Petri scenario and at most 6% cause. NN same cause is at chance.
- **Why the toy set was different.** There the prompt was two sentences and the response was half the text, so "transcript minus prompt variation" left a large, cause-shaped remainder. In Petri the prompt is a multi-turn transcript of about 8,000 characters and the response about 1,800, and the cause is in neither the response's wording nor the small shift it adds.
- **Removing format does not help either.** Adding the tool-call direction to the background lowers NN same format from 94% to 80% and leaves cause at 35.4%.
- **Fitting on all 684 or on the draw makes no difference** (36.8% vs 36.9%; 32.6% vs 31.9%).
- **Consistent with 24.** A linear cause probe on these same embeddings, held out by script family, is at chance ([24](../24_leace_cpca_petri_full/tldr.md)). A method that re-weights linear directions cannot find what a supervised linear probe cannot.

- *Caveat:* 216 records per draw, 1,024 dimensions; the fitted covariances are rank-deficient. Fitting on all 684 gives the same answer, so this is probably not the limit.
- *Caveat:* CHIVE's cause tags are unvalidated LLM labels. The null says these embeddings don't group by those tags; it doesn't say whether the tags mark consistent causes.
- *Caveat:* the within-scenario p95 varies between runs by about a point (R0 beats it in 5% of draws here, 10% in 14), because the shuffles are redrawn.
- *Caveat:* the background uses the whole context. A narrower background (the last user turn, or the system prompt and first turn as in [07](../07_prompt_scenario_removal/tldr.md)) was not tried. Given the probe result in 24, I would not expect it to change the answer.

**Next:** linear edits of general-purpose embeddings look exhausted on Petri (10–14, 23, 24). The remaining directions are a different representation (the investigator's explanation as in [16](../16_explanation_clustering/tldr.md), an LLM rewrite in scenario-free terms, Qwen's own activations as in [18](../18_qwen_activations/tldr.md)–[21](../21_counterfactual_directions/tldr.md)) or validated cause labels.
