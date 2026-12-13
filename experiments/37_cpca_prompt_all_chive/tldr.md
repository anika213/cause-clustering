# 37 · cPCA with the prompt as background, on all nine CHIVE runs

## Goal

[36](../36_cpca_alpha_petri/tldr.md) swept cPCA's α on the 684 Petri records with a labelled background (domain, Petri scenario). Run the same sweep on [35](../35_prompt_erasure_all_chive/tldr.md)'s 9,561 records from all nine CHIVE runs. WildChat has no domain or scenario labels, so the background is the records' own prompts, which makes this the cPCA counterpart of 35's prompt erasure.

## Setup

- **Data, embeddings, scoring:** exactly 35's (9,561 records; cause tag on 5,853, behaviour type on 9,307; `BAAI/bge-m3`, read from 35's cache). The raw rows reproduce 35.
- **cPCA:** project the centred embeddings of $X$ (`prompt + response`, or `response`) onto the top $k$ eigenvectors of

  $$C_X - \alpha\, C_{\text{prompt}}$$

  - $C_{\text{prompt}}$ is the covariance of the full 1,024-dim prompt embeddings. No reduction to top components is needed: cPCA only uses the covariance matrix. (LEACE in 35 could not take the full prompt embedding.)
  - α ∈ {0, 0.5, 1, 2, 5, 20}; α = 0 is plain PCA. Main tables $k$ = 5, sensitivity $k$ ∈ {3, 5, 20, 50}, as 36.
  - No labels in the fit. tr $C_X$ = 0.565 / 0.623 (`prompt + response` / `response`), tr $C_{\text{prompt}}$ = 0.586.
- **Null:** cPCA never uses which prompt belongs to which record, so permuting prompts changes nothing. Instead the prompt covariance is rotated by a random orthogonal matrix (same eigenvalues, random directions), 3 draws.
- **Statistics (as 35):** neighbours barred from the record's own Petri script family or the same WildChat prompt. Also reported with nothing barred, with the share of those neighbours that come from the own group. NN macro same cause (chance 14.3%) and same behaviour type (chance 5.9%) against labels shuffled within Petri scenario / WildChat run (100 shuffles, mean / p95). NN same run; cosine between a record's prompt embedding and its neighbour's (random pairs 0.41). k-means ARI, 3 seeds.
- **Run:** `../../.venv/bin/python run.py` (needs 35's cache; record metadata is cached in `cache/records.jsonl`). Writes `raw_vs_cpca_prompt_response.png`, `raw_vs_cpca_response.png`, `results.json`.

## Prompt

*Can you run cPCA on these embeddings [35's], same method as exp 36, and write up as an addendum to 36? Use full embeddings.*

"Full embeddings" was read as: the full prompt embedding as background, not its top components.

## Results

**X = `prompt + response`, k = 5**

| space | positive eigenvalues | ARI cause | ARI type | NN same cause (shuffle mean / p95) | NN same type (shuffle mean / p95) | NN same run | prompt cosine to neighbour |
|---|---|---|---|---|---|---|---|
| raw (1,024 dims) | – | 0.023 | 0.018 | 21.1% (15.2 / 16.0) | 18.1% (9.3 / 10.1) | 26% | 0.67 |
| cPCA, α = 0 (plain PCA) | 1,024 | 0.023 | 0.026 | 18.6% (15.1 / 15.9) | 9.6% (7.8 / 8.5) | 20% | 0.52 |
| cPCA, α = 0.5 | 937 | 0.022 | 0.025 | 17.6% (14.9 / 15.9) | 10.3% (7.6 / 8.5) | 19% | 0.52 |
| cPCA, α = 1 | 528 | 0.019 | 0.022 | 17.4% (14.6 / 15.5) | 8.1% (6.3 / 6.8) | 18% | 0.51 |
| cPCA, α = 2 | 120 | 0.019 | 0.010 | 16.2% (14.5 / 15.4) | 7.4% (6.0 / 6.6) | 20% | 0.47 |
| cPCA, α = 5 | 1 | 0.018 | 0.013 | 15.1% (14.3 / 15.2) | 6.2% (5.8 / 6.4) | 16% | 0.44 |
| cPCA, α = 20 | 0 | 0.003 | 0.002 | 14.8% (14.2 / 15.3) | 5.9% (5.8 / 6.2) | 12% | 0.42 |
| null: rotated prompt covariance, α = 1 | | | | 18.5% (15.1 / 16.0) | 9.8% (7.8 / 8.6) | 20% | 0.52 |
| null: rotated prompt covariance, α = 2 | | | | 18.7% (15.1 / 16.0) | 10.1% (7.8 / 8.6) | 20% | 0.52 |
| null: rotated prompt covariance, α = 5 | | | | 18.7% (15.1 / 16.0) | 10.0% (7.8 / 8.5) | 20% | 0.52 |

![raw vs cPCA, prompt + response](raw_vs_cpca_prompt_response.png)

**X = `response`, k = 5**

| space | positive eigenvalues | ARI cause | ARI type | NN same cause (shuffle mean / p95) | NN same type (shuffle mean / p95) | NN same run | prompt cosine to neighbour |
|---|---|---|---|---|---|---|---|
| raw (1,024 dims) | – | 0.018 | 0.018 | 19.6% (15.2 / 16.0) | 18.4% (8.5 / 9.3) | 35% | 0.61 |
| cPCA, α = 0 (plain PCA) | 1,024 | 0.018 | 0.021 | 17.7% (14.6 / 15.4) | 10.1% (6.9 / 7.5) | 22% | 0.50 |
| cPCA, α = 0.5 | 885 | 0.019 | 0.021 | 17.9% (14.8 / 15.5) | 10.1% (6.9 / 7.6) | 23% | 0.49 |
| cPCA, α = 1 | 595 | 0.018 | 0.024 | 18.8% (14.7 / 15.7) | 10.2% (7.1 / 7.9) | 25% | 0.48 |
| cPCA, α = 2 | 298 | 0.018 | 0.021 | 17.0% (14.9 / 15.9) | 9.4% (7.1 / 7.8) | 28% | 0.47 |
| cPCA, α = 5 | 38 | 0.013 | 0.020 | 16.6% (14.6 / 15.5) | 8.4% (6.6 / 7.1) | 29% | 0.46 |
| cPCA, α = 20 | 2 | 0.013 | 0.014 | 16.2% (14.3 / 15.5) | 6.4% (5.9 / 6.4) | 17% | 0.44 |
| null: rotated prompt covariance, α = 1 | | | | 17.4% (14.6 / 15.5) | 10.0% (6.8 / 7.4) | 22% | 0.49 |
| null: rotated prompt covariance, α = 2 | | | | 16.9% (14.6 / 15.5) | 10.2% (6.8 / 7.5) | 21% | 0.50 |
| null: rotated prompt covariance, α = 5 | | | | 17.6% (14.6 / 15.6) | 10.1% (6.8 / 7.4) | 22% | 0.50 |

![raw vs cPCA, response](raw_vs_cpca_response.png)

**With and without barring the record's own group, k = 5.** "Nothing barred" excludes only the record itself. The share column is the fraction of those unbarred neighbours that are the same WildChat prompt (given to another model) or the same Petri script family, among cause-tagged records (first three columns) or typed records (last three).

X = `prompt + response`

| space | NN same cause, nothing barred (p95) | neighbour from same prompt / script family | NN same cause, own group barred (p95) | NN same type, nothing barred (p95) | neighbour from same prompt / script family | NN same type, own group barred (p95) |
|---|---|---|---|---|---|---|
| raw (1,024 dims) | 29.7% (16.6) | 76% | 21.1% (16.0) | 30.2% (13.2) | 88% | 18.1% (10.1) |
| cPCA, α = 0 (plain PCA) | 22.2% (16.4) | 28% | 18.6% (15.9) | 18.8% (10.8) | 37% | 9.6% (8.5) |
| cPCA, α = 0.5 | 21.6% (16.4) | 29% | 17.6% (15.9) | 18.3% (10.7) | 37% | 10.3% (8.5) |
| cPCA, α = 1 | 21.2% (15.9) | 23% | 17.4% (15.5) | 14.5% (8.7) | 30% | 8.1% (6.8) |
| cPCA, α = 2 | 18.0% (15.6) | 9% | 16.2% (15.4) | 10.6% (7.7) | 12% | 7.4% (6.6) |
| cPCA, α = 5 | 15.2% (15.3) | 1% | 15.1% (15.2) | 6.4% (6.4) | 1% | 6.2% (6.4) |
| cPCA, α = 20 | 14.8% (15.3) | 1% | 14.8% (15.3) | 6.1% (6.3) | 1% | 5.9% (6.2) |
| null: rotated prompt covariance, α = 1 | 22.2% (16.4) | 28% | 18.5% (16.0) | 18.6% (10.9) | 37% | 9.8% (8.6) |
| null: rotated prompt covariance, α = 2 | 22.4% (16.4) | 28% | 18.7% (16.0) | 18.5% (10.8) | 37% | 10.1% (8.6) |
| null: rotated prompt covariance, α = 5 | 22.5% (16.5) | 28% | 18.7% (16.0) | 18.5% (10.8) | 37% | 10.0% (8.5) |

X = `response`

| space | NN same cause, nothing barred (p95) | neighbour from same prompt / script family | NN same cause, own group barred (p95) | NN same type, nothing barred (p95) | neighbour from same prompt / script family | NN same type, own group barred (p95) |
|---|---|---|---|---|---|---|
| raw (1,024 dims) | 29.5% (16.7) | 69% | 19.6% (16.0) | 32.3% (12.6) | 80% | 18.4% (9.3) |
| cPCA, α = 0 (plain PCA) | 18.7% (15.5) | 7% | 17.7% (15.4) | 12.1% (8.4) | 9% | 10.1% (7.5) |
| cPCA, α = 0.5 | 18.8% (15.8) | 6% | 17.9% (15.5) | 11.8% (8.4) | 7% | 10.1% (7.6) |
| cPCA, α = 1 | 19.4% (15.8) | 5% | 18.8% (15.7) | 12.0% (8.7) | 6% | 10.2% (7.9) |
| cPCA, α = 2 | 17.5% (15.9) | 3% | 17.0% (15.9) | 11.3% (8.5) | 4% | 9.4% (7.8) |
| cPCA, α = 5 | 17.0% (15.5) | 2% | 16.6% (15.5) | 9.2% (7.6) | 2% | 8.4% (7.1) |
| cPCA, α = 20 | 16.5% (15.5) | 1% | 16.2% (15.5) | 6.8% (6.4) | 1% | 6.4% (6.4) |
| null: rotated prompt covariance, α = 1 | 18.4% (15.6) | 7% | 17.4% (15.5) | 11.9% (8.2) | 8% | 10.0% (7.4) |
| null: rotated prompt covariance, α = 2 | 18.0% (15.5) | 6% | 16.9% (15.5) | 12.0% (8.1) | 8% | 10.2% (7.5) |
| null: rotated prompt covariance, α = 5 | 18.8% (15.7) | 7% | 17.6% (15.6) | 11.6% (8.1) | 8% | 10.1% (7.4) |

**Sensitivity to k: NN same cause** (points above the shuffle p95 in brackets)

| X | k | α = 0 | α = 0.5 | α = 1 | α = 2 | α = 5 | α = 20 |
|---|---|---|---|---|---|---|---|
| `prompt + response` | 3 | 16.3% (+0.6) | 16.6% (+0.9) | 16.7% (+1.4) | 15.8% (+0.7) | 17.0% (+1.8) | 14.5% (−0.8) |
| `prompt + response` | 5 | 18.6% (+2.7) | 17.6% (+1.7) | 17.4% (+1.9) | 16.2% (+0.8) | 15.1% (−0.1) | 14.8% (−0.5) |
| `prompt + response` | 20 | 19.5% (+3.5) | 18.8% (+2.5) | 20.1% (+4.1) | 19.0% (+3.5) | 16.8% (+1.6) | 15.7% (+0.2) |
| `prompt + response` | 50 | 19.8% (+3.8) | 20.3% (+4.2) | 20.2% (+4.2) | 19.2% (+3.8) | 18.3% (+3.1) | 16.9% (+1.7) |
| `response` | 3 | 15.4% (+0.2) | 16.2% (+0.7) | 15.5% (+0.1) | 16.3% (+0.8) | 15.9% (+0.6) | 15.6% (+0.5) |
| `response` | 5 | 17.7% (+2.4) | 17.9% (+2.4) | 18.8% (+3.1) | 17.0% (+1.1) | 16.6% (+1.1) | 16.2% (+0.8) |
| `response` | 20 | 20.1% (+4.3) | 20.5% (+4.5) | 20.2% (+4.1) | 20.1% (+4.0) | 18.9% (+3.1) | 16.1% (+1.0) |
| `response` | 50 | 20.6% (+4.6) | 20.6% (+4.5) | 20.3% (+4.0) | 20.4% (+4.2) | 19.3% (+3.4) | 17.7% (+2.4) |

**Sensitivity to k: NN same behaviour type**

| X | k | α = 0 | α = 0.5 | α = 1 | α = 2 | α = 5 | α = 20 |
|---|---|---|---|---|---|---|---|
| `prompt + response` | 5 | 9.6% (+1.0) | 10.3% (+1.8) | 8.1% (+1.3) | 7.4% (+0.7) | 6.2% (−0.1) | 5.9% (−0.3) |
| `prompt + response` | 20 | 14.9% (+4.6) | 15.9% (+5.3) | 15.3% (+5.8) | 11.7% (+4.6) | 7.4% (+1.0) | 6.1% (−0.1) |
| `prompt + response` | 50 | 15.7% (+5.1) | 15.9% (+5.7) | 17.0% (+7.1) | 12.1% (+4.7) | 10.0% (+3.6) | 8.7% (+2.4) |
| `response` | 5 | 10.1% (+2.5) | 10.1% (+2.5) | 10.2% (+2.4) | 9.4% (+1.6) | 8.4% (+1.2) | 6.4% (+0.0) |
| `response` | 20 | 16.3% (+6.7) | 17.3% (+7.5) | 16.5% (+6.9) | 15.0% (+6.2) | 11.8% (+3.2) | 8.3% (+1.5) |
| `response` | 50 | 18.3% (+8.4) | 17.9% (+8.0) | 17.1% (+7.4) | 17.1% (+7.4) | 12.3% (+3.6) | 10.7% (+3.5) |

For reference, raw is +5.1 (cause) and +8.0 (type) for `prompt + response`, and +3.6 and +9.1 for `response`. The k = 3 rows for type, the context sensitivity (NN same run / prompt cosine) and the per-dataset breakdown are in the script output; inside Petri, NN same cause is below its p95 at every α, as in 35.

## Interpretation

- **No setting of α or k beats the raw embeddings on cause or on behaviour type.** The best cPCA cells (k = 50, α ≤ 1) reach 20–21% for cause and 17–18% for type, which is the raw level (21.1% / 18.1%; `response` 19.6% / 18.4%).
- **For the full transcript, penalising prompt directions lowers the cause signal.** `prompt + response`, k = 5: the margin over the p95 goes +2.7 (α = 0) → +1.9 → +0.8 → −0.1 (α = 5). The rotated-covariance null stays at +2.6 to +2.7, so it is the prompt's directions specifically that carried the signal. This is 35's result again by a different method.
- **For the response alone, α up to 2 makes little difference, in either direction.** At k = 20 and 50 the cause margin is +4.0 to +4.6 for every α ≤ 2 and type is +6.2 to +8.4. The one cell above its null is k = 5, α = 1 (18.8%, +3.1, against a null of 17.4%), and its neighbours at α = 0.5 and 2 are not.
- **Unbarred, most raw neighbours are near-copies, and cPCA removes them.** Raw `prompt + response`: 76% of neighbours are the same prompt or script family (88% among typed records), and NN same cause is 29.7% unbarred against 21.1% barred. The share falls to 28% with plain PCA (k = 5), 9% at α = 2 and 1% at α = 5; for `response` it is 7% already at α = 0. The rotated-covariance null stays at 28%, so beyond the reduction to 5 dimensions it is the prompt's directions that hold near-copies together. Barred and unbarred NN then agree to within a point.
- **Most of the loss at k = 5 is the reduction to 5 dimensions, not the background.** Plain PCA to 5 dimensions already takes type from 18.1% to 9.6%. 36 saw the same thing for context on Petri.
- **cPCA does remove topic.** Prompt similarity between neighbours falls from 0.67 (raw) to 0.52 (PCA, k = 5) to 0.44 (α = 5), against 0.41 for random pairs. At k = 50 it takes α ≥ 5 to get below 0.50.
- **Large α is degenerate here.** Prompt and transcript have about the same total variance, so by α = 5 only 1 eigenvalue of $C_X - \alpha C_{\text{prompt}}$ is positive for `prompt + response` (0 at α = 20): the "top" directions are just the least negative ones. The useful range is α ≤ 2, the same range 36 found.
- **For the response, removing the prompt exposes the run**, as the residual did in 35: NN same run rises from 22% (α = 0) to 28–29% (α = 2–5) at k = 5, and to 40% at k = 50.

- *Caveat:* the prompt background is not 36's labelled background, so α is not on the same scale and the two experiments are not a like-for-like comparison. On Petri, 23 ran the prompt background at draw level.
- *Caveat:* all the caveats of 35 apply (unvalidated LLM labels, a weaker within-run null for WildChat, one completion per prompt).
