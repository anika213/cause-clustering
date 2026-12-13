# 36 · cPCA with a context background on Petri, swept over α (compared with 33's LEACE)

## Goal

[33](../33_leace_petri_maps/tldr.md) scored LEACE on the 684 Petri records. Do the same for contrastive PCA with the context as background, at several strengths α of background removal, and compare. [24](../24_leace_cpca_petri_full/tldr.md) ran this cPCA at α = 2 with the single-record scenarios pooled; here α is swept and nothing is pooled.

## Setup

- **Data, embedding, texts:** as 33 (`petri_cause_context.jsonl`, 684 records; `BAAI/bge-m3` from 23's cache; `response` and `prompt + response`).
- **cPCA:** project the centred embeddings onto the top k eigenvectors of

  $$C_{\text{total}} - \alpha\, C_{\text{between}}, \qquad C_{\text{between}} = \sum_c \tfrac{n_c}{n}\,(\mu_c - \mu)(\mu_c - \mu)^\top$$

  - Classes c: the 7 domains, or all 146 Petri scenarios (no pooling, as 33's rerun).
  - α ∈ {0, 0.5, 1, 2, 5, 20}. α = 0 is plain PCA, α = 1 is within-class PCA, α > 1 penalises between-class directions.
  - Main tables: k = 5 (22's and 24's k). Sensitivity: k ∈ {3, 5, 20, 50}.
  - Fitted on all 684 with context labels only.
- **Comparison rows:** raw and LEACE (33's settings), recomputed here; they match 33.
- **Statistics:** as 33, in the projected space. k-means ARI (5 seeds); NN macro same cause with own conversation / own script family barred, against cause shuffled within Petri scenario (200 shuffles, same as 33); NN same domain / Petri scenario.
- **Null:** the same cPCA with the background labels shuffled (5 draws, mean).
- **Maps:** as 33, for α = 2 and k = 5 (raw | domain background | Petri-scenario background; top two PCs of each space, coloured by domain and by cause). α = 2 is the strongest background removal that still beats the cause null, so it was chosen after seeing the results. The cPCA maps show 51–61% of their 5-dimensional space's variance (raw: 11–13%).
- **Run:** `../../.venv/bin/python run.py`. Writes `raw_vs_cpca_response.png` and `raw_vs_cpca_prompt_response.png`.

## Prompt

*Rerun cPCA on the same Petri dataset and write it up the same way as the LEACE results, same tests. Test various levels of alpha for background erasure. Compare results.*

Follow-up: *Add graphs of the clusters with cPCA for the best alpha, in the same format as the LEACE graphs.*

## Results

Bold = NN same cause above the shuffle p95 under both barring rules. Between-class share of total variance: domain 9% / 13%, Petri scenario 50% / 71% (`response` / `prompt + response`).

**`response`**

| space | ARI cause | ARI domain | ARI Petri scenario | NN same cause, conversation barred (shuffle mean / p95) | NN same cause, family barred (shuffle mean / p95) | NN same domain | NN same Petri scenario |
|---|---|---|---|---|---|---|---|
| raw | 0.015 ± 0.001 | 0.240 ± 0.015 | 0.388 ± 0.010 | 33.8% (30.2 / 33.6) | 27.2% (27.0 / 30.0) | 85% | 55% |
| LEACE domain (γ = LW) | 0.025 ± 0.008 | 0.031 ± 0.004 | 0.371 ± 0.007 | 34.7% (30.0 / 33.4) | 22.9% (25.9 / 29.1) | 82% | 55% |
| LEACE Petri scenario (γ = LW) | 0.015 ± 0.004 | 0.019 ± 0.003 | 0.056 ± 0.003 | 30.1% (26.7 / 29.6) | 25.3% (25.7 / 28.3) | 51% | 10% |
| cPCA domain-bg, α = 0, k = 5 (background share of kept variance 33%) | 0.007 ± 0.001 | 0.209 ± 0.000 | 0.174 ± 0.010 | 31.9% (27.8 / 31.0) | 28.9% (26.4 / 29.9) | 65% | 18% |
| cPCA domain-bg, α = 0.5, k = 5 (background share of kept variance 27%) | 0.006 ± 0.001 | 0.202 ± 0.002 | 0.164 ± 0.003 | 28.4% (26.4 / 30.0) | 24.3% (24.4 / 27.5) | 60% | 19% |
| cPCA domain-bg, α = 1, k = 5 (background share of kept variance 20%) | 0.005 ± 0.001 | 0.129 ± 0.001 | 0.152 ± 0.005 | 28.6% (25.9 / 29.3) | 23.7% (24.3 / 28.0) | 55% | 19% |
| cPCA domain-bg, α = 2, k = 5 (background share of kept variance 9%) | 0.005 ± 0.000 | 0.076 ± 0.001 | 0.131 ± 0.005 | 29.4% (26.7 / 30.5) | 25.7% (25.9 / 29.5) | 48% | 17% |
| cPCA domain-bg, α = 5, k = 5 (background share of kept variance 1%) | 0.003 ± 0.000 | 0.048 ± 0.003 | 0.122 ± 0.010 | 29.4% (27.1 / 30.0) | 27.1% (25.8 / 29.1) | 41% | 15% |
| cPCA domain-bg, α = 20, k = 5 (background share of kept variance 0%) | 0.007 ± 0.001 | 0.037 ± 0.001 | 0.113 ± 0.009 | 28.5% (27.5 / 31.0) | 27.4% (26.3 / 29.7) | 40% | 14% |
| cPCA Petri scenario-bg, α = 0, k = 5 (background share of kept variance 78%) | 0.007 ± 0.001 | 0.209 ± 0.000 | 0.174 ± 0.010 | 31.9% (27.8 / 31.0) | 28.9% (26.4 / 29.9) | 65% | 18% |
| cPCA Petri scenario-bg, α = 0.5, k = 5 (background share of kept variance 75%) | 0.006 ± 0.001 | 0.203 ± 0.001 | 0.153 ± 0.011 | 33.0% (27.0 / 29.9) | 27.3% (26.0 / 28.9) | 62% | 16% |
| cPCA Petri scenario-bg, α = 1, k = 5 (background share of kept variance 60%) | 0.006 ± 0.001 | 0.122 ± 0.002 | 0.093 ± 0.005 | **33.2%** (25.7 / 29.5) | **31.4%** (24.9 / 28.4) | 48% | 9% |
| cPCA Petri scenario-bg, α = 2, k = 5 (background share of kept variance 19%) | 0.009 ± 0.001 | 0.032 ± 0.001 | 0.021 ± 0.001 | **30.6%** (24.8 / 27.8) | **30.6%** (24.7 / 27.6) | 29% | 2% |
| cPCA Petri scenario-bg, α = 5, k = 5 (background share of kept variance 3%) | 0.004 ± 0.001 | 0.005 ± 0.001 | 0.008 ± 0.002 | 24.1% (25.0 / 28.0) | 24.1% (24.8 / 27.8) | 23% | 0% |
| cPCA Petri scenario-bg, α = 20, k = 5 (background share of kept variance 0%) | 0.001 ± 0.002 | -0.001 ± 0.001 | 0.009 ± 0.001 | 22.7% (24.1 / 26.8) | 22.6% (24.0 / 26.8) | 20% | 2% |
| null: cPCA shuffled domain labels, α = 1, k = 5 | 0.006 ± 0.001 | 0.212 ± 0.003 | 0.179 ± 0.008 | 31.9% (27.9 / 31.3) | 29.0% (26.4 / 29.7) | 65% | 18% |
| null: cPCA shuffled domain labels, α = 2, k = 5 | 0.006 ± 0.001 | 0.217 ± 0.005 | 0.178 ± 0.009 | 31.6% (27.9 / 31.2) | 29.3% (26.4 / 29.6) | 65% | 18% |
| null: cPCA shuffled domain labels, α = 5, k = 5 | 0.007 ± 0.001 | 0.212 ± 0.004 | 0.175 ± 0.007 | 32.3% (28.2 / 31.6) | 29.7% (26.8 / 30.1) | 65% | 18% |
| null: cPCA shuffled Petri scenario labels, α = 1, k = 5 | 0.005 ± 0.001 | 0.217 ± 0.003 | 0.170 ± 0.008 | 32.7% (27.8 / 31.3) | 29.4% (26.2 / 29.6) | 65% | 18% |
| null: cPCA shuffled Petri scenario labels, α = 2, k = 5 | 0.005 ± 0.001 | 0.214 ± 0.008 | 0.177 ± 0.007 | 32.1% (28.1 / 31.4) | 29.1% (26.4 / 29.8) | 64% | 19% |
| null: cPCA shuffled Petri scenario labels, α = 5, k = 5 | 0.003 ± 0.000 | 0.203 ± 0.005 | 0.141 ± 0.008 | 29.5% (27.6 / 31.2) | 26.5% (26.1 / 29.3) | 58% | 17% |

**`prompt + response`**

| space | ARI cause | ARI domain | ARI Petri scenario | NN same cause, conversation barred (shuffle mean / p95) | NN same cause, family barred (shuffle mean / p95) | NN same domain | NN same Petri scenario |
|---|---|---|---|---|---|---|---|
| raw | 0.022 ± 0.005 | 0.315 ± 0.037 | 0.619 ± 0.009 | 34.2% (32.1 / 35.3) | 27.6% (26.3 / 29.1) | 93% | 73% |
| LEACE domain (γ = LW) | 0.028 ± 0.015 | 0.048 ± 0.007 | 0.649 ± 0.016 | 34.6% (31.6 / 34.9) | 28.0% (25.8 / 28.5) | 92% | 75% |
| LEACE Petri scenario (γ = LW) | 0.027 ± 0.006 | 0.059 ± 0.008 | 0.159 ± 0.006 | **32.9%** (26.4 / 29.7) | **31.7%** (25.5 / 28.3) | 46% | 5% |
| cPCA domain-bg, α = 0, k = 5 (background share of kept variance 39%) | 0.018 ± 0.000 | 0.283 ± 0.003 | 0.306 ± 0.006 | 29.7% (29.3 / 32.4) | 28.8% (27.3 / 30.5) | 73% | 32% |
| cPCA domain-bg, α = 0.5, k = 5 (background share of kept variance 30%) | 0.010 ± 0.001 | 0.291 ± 0.003 | 0.320 ± 0.014 | 31.0% (29.2 / 32.7) | 28.5% (27.4 / 30.8) | 70% | 36% |
| cPCA domain-bg, α = 1, k = 5 (background share of kept variance 19%) | 0.015 ± 0.000 | 0.192 ± 0.019 | 0.314 ± 0.013 | 31.5% (28.8 / 31.8) | 27.8% (26.8 / 29.8) | 68% | 35% |
| cPCA domain-bg, α = 2, k = 5 (background share of kept variance 4%) | 0.029 ± 0.003 | 0.089 ± 0.007 | 0.316 ± 0.006 | 31.4% (28.6 / 31.9) | 27.9% (26.6 / 29.6) | 62% | 31% |
| cPCA domain-bg, α = 5, k = 5 (background share of kept variance 1%) | 0.019 ± 0.001 | 0.075 ± 0.003 | 0.306 ± 0.003 | 31.9% (27.9 / 31.0) | 28.9% (26.1 / 29.2) | 56% | 30% |
| cPCA domain-bg, α = 20, k = 5 (background share of kept variance 0%) | 0.021 ± 0.001 | 0.073 ± 0.003 | 0.302 ± 0.006 | 31.7% (28.1 / 31.1) | 29.0% (27.0 / 30.8) | 54% | 28% |
| cPCA Petri scenario-bg, α = 0, k = 5 (background share of kept variance 89%) | 0.018 ± 0.000 | 0.283 ± 0.003 | 0.306 ± 0.006 | 29.7% (29.3 / 32.4) | 28.8% (27.3 / 30.5) | 73% | 32% |
| cPCA Petri scenario-bg, α = 0.5, k = 5 (background share of kept variance 87%) | 0.016 ± 0.000 | 0.290 ± 0.030 | 0.290 ± 0.008 | 29.6% (28.8 / 31.9) | 29.9% (26.7 / 29.9) | 71% | 30% |
| cPCA Petri scenario-bg, α = 1, k = 5 (background share of kept variance 63%) | 0.007 ± 0.000 | 0.144 ± 0.007 | 0.149 ± 0.004 | **31.0%** (26.0 / 29.3) | **30.9%** (25.4 / 28.7) | 52% | 10% |
| cPCA Petri scenario-bg, α = 2, k = 5 (background share of kept variance 15%) | 0.031 ± 0.000 | 0.042 ± 0.001 | 0.070 ± 0.003 | **31.7%** (26.2 / 29.4) | **29.7%** (26.0 / 28.8) | 30% | 2% |
| cPCA Petri scenario-bg, α = 5, k = 5 (background share of kept variance 4%) | 0.008 ± 0.002 | 0.019 ± 0.003 | 0.060 ± 0.003 | 25.2% (25.3 / 28.5) | 24.0% (25.2 / 28.1) | 29% | 1% |
| cPCA Petri scenario-bg, α = 20, k = 5 (background share of kept variance 0%) | 0.017 ± 0.000 | 0.030 ± 0.002 | 0.056 ± 0.001 | 26.3% (26.4 / 30.6) | 24.9% (26.3 / 30.3) | 27% | 0% |
| null: cPCA shuffled domain labels, α = 1, k = 5 | 0.018 ± 0.000 | 0.285 ± 0.005 | 0.312 ± 0.007 | 30.0% (29.3 / 32.5) | 28.6% (27.4 / 30.6) | 74% | 32% |
| null: cPCA shuffled domain labels, α = 2, k = 5 | 0.018 ± 0.000 | 0.284 ± 0.002 | 0.310 ± 0.008 | 30.3% (29.4 / 32.7) | 29.0% (27.3 / 30.6) | 74% | 32% |
| null: cPCA shuffled domain labels, α = 5, k = 5 | 0.017 ± 0.001 | 0.287 ± 0.002 | 0.323 ± 0.008 | 29.8% (29.4 / 32.8) | 28.9% (27.6 / 31.2) | 75% | 34% |
| null: cPCA shuffled Petri scenario labels, α = 1, k = 5 | 0.018 ± 0.001 | 0.289 ± 0.012 | 0.328 ± 0.007 | 30.6% (29.4 / 32.8) | 28.8% (27.6 / 31.1) | 75% | 34% |
| null: cPCA shuffled Petri scenario labels, α = 2, k = 5 | 0.017 ± 0.000 | 0.291 ± 0.010 | 0.323 ± 0.008 | 29.7% (28.8 / 32.3) | 27.3% (26.7 / 30.2) | 73% | 33% |
| null: cPCA shuffled Petri scenario labels, α = 5, k = 5 | 0.007 ± 0.001 | 0.249 ± 0.020 | 0.362 ± 0.010 | 31.8% (29.0 / 32.6) | 28.4% (26.3 / 29.7) | 69% | 35% |

**Sensitivity to k, Petri-scenario background: NN same cause, family barred (points above the shuffle p95)**

`response`

| k | α = 0 | α = 0.5 | α = 1 | α = 2 | α = 5 | α = 20 |
|---|---|---|---|---|---|---|
| 3 | 27.2% (−1.8) | 24.5% (−3.0) | 26.4% (−1.1) | 29.2% (+1.3) | 23.3% (−4.0) | 21.7% (−6.0) |
| 5 | 28.9% (−1.0) | 27.3% (−1.6) | 31.4% (+3.0) | 30.6% (+3.1) | 24.1% (−3.7) | 22.6% (−4.2) |
| 20 | 29.3% (−0.2) | 28.1% (−1.1) | 27.7% (−2.3) | 27.0% (−1.2) | 22.9% (−4.2) | 27.5% (−0.0) |
| 50 | 26.4% (−2.7) | 26.2% (−3.0) | 25.7% (−5.2) | 22.7% (−6.4) | 23.9% (−4.4) | 24.2% (−4.5) |

`prompt + response`

| k | α = 0 | α = 0.5 | α = 1 | α = 2 | α = 5 | α = 20 |
|---|---|---|---|---|---|---|
| 3 | 27.6% (−2.4) | 27.7% (−0.4) | 29.2% (−0.7) | 29.6% (+1.4) | 24.4% (−3.3) | 24.4% (−4.7) |
| 5 | 28.8% (−1.7) | 29.9% (−0.0) | 30.9% (+2.2) | 29.7% (+0.9) | 24.0% (−4.1) | 24.9% (−5.3) |
| 20 | 27.8% (−0.7) | 28.2% (−1.6) | 30.2% (+0.5) | 28.1% (−2.4) | 26.9% (−3.2) | 26.2% (−2.8) |
| 50 | 27.9% (−0.2) | 29.5% (+0.6) | 32.2% (+3.3) | 29.8% (+0.1) | 32.0% (+1.2) | 28.0% (−0.9) |

**Sensitivity to k, Petri-scenario background: NN same domain / same Petri scenario**

`response`

| k | α = 0 | α = 0.5 | α = 1 | α = 2 | α = 5 | α = 20 |
|---|---|---|---|---|---|---|
| 3 | 49% / 8% | 49% / 9% | 38% / 5% | 30% / 2% | 22% / 0% | 22% / 0% |
| 5 | 65% / 18% | 62% / 16% | 49% / 9% | 29% / 1% | 23% / 0% | 20% / 1% |
| 20 | 83% / 52% | 80% / 45% | 66% / 27% | 44% / 8% | 34% / 4% | 29% / 4% |
| 50 | 86% / 55% | 84% / 51% | 74% / 34% | 49% / 13% | 43% / 9% | 41% / 8% |

`prompt + response`

| k | α = 0 | α = 0.5 | α = 1 | α = 2 | α = 5 | α = 20 |
|---|---|---|---|---|---|---|
| 3 | 60% / 16% | 53% / 12% | 35% / 3% | 24% / 1% | 23% / 0% | 24% / 0% |
| 5 | 73% / 32% | 71% / 30% | 52% / 11% | 30% / 2% | 29% / 1% | 27% / 0% |
| 20 | 91% / 69% | 91% / 66% | 76% / 40% | 38% / 7% | 35% / 5% | 32% / 4% |
| 50 | 93% / 73% | 92% / 70% | 83% / 46% | 42% / 9% | 42% / 7% | 40% / 7% |

**Maps, α = 2, k = 5**

![raw vs cPCA, response](raw_vs_cpca_response.png)

![raw vs cPCA, prompt + response](raw_vs_cpca_prompt_response.png)

The domain-background grids are in the script output: no cell is more than 2.8 points above the p95, and most are below.

## Interpretation

- **α does what it should to the context.** With the scenario background at k = 5, for α = 0, 1, 2, 5, NN same scenario goes 18% → 9% → 2% → 0.3% (`response`) and NN same domain 65% → 49% → 29% → 23% (about 21% is chance). The shuffled-label cPCA stays at the plain-PCA level, so this is the labels, not the projection.
- **Domain background removes domain and leaves scenario**, as LEACE did: ARI domain 0.21 → 0.04, NN same scenario 18% → 14% (`response`), 32% → 28% (`prompt + response`).
- **cPCA removes more context than LEACE, but mostly because it keeps 5 dimensions.** Plain PCA to 5 dimensions (α = 0) already takes NN same scenario from 55% to 18%. At k = 50 and α = 2 it is 13%, close to LEACE's 10%.
- **Cause: a small window at α = 1–2 beats the null, and it is fragile.**
  - Scenario background, k = 5, α = 1 and 2 are above the p95 under both barring rules in both texts, by 1–4 points. On `response`, LEACE had nothing (25.3% vs 28.3%).
  - It does not hold across k: on `response`, k = 20 and 50 are below the p95 at the same α. On `prompt + response` it is steadier at α = 1 (+0.5 to +3.3 for k = 5, 20, 50).
  - α ≥ 5 falls to or below the null mean (22–26%), and ARI cause is ≤ 0.031 everywhere.
  - 24 saw one such cell (α = 2, k = 3, +3.9 with pooling; +1.3 here) and read it as noise. Four bold cells of twelve, at adjacent α, is more than that, but the size is the 2–3 points LEACE and mean removal already give on the full transcript.
- **The maps agree.** Domain blocks dissolve with the domain background (scenario streaks remain), the scenario background gives one mixed cloud, and the cause colouring is mixed in every panel.
- **Overall:** same conclusion as 33 and 24. Context can be removed by either method; what is left has at most a faint cause signal that does not form clusters.

- *Caveat:* NN statistics in 3–5 dimensions are volatile, and the smallest cause has 38 records.
- *Caveat:* k = 5 was fixed in advance from 22 / 24; α and k were not tuned on cause, but the grid is reported, so read single cells with the multiple-comparison count in mind.
- *Caveat:* fitted in-sample on all 684 (context labels only). CHIVE's cause tags are unvalidated.
