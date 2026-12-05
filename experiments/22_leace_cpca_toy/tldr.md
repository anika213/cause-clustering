# 22 · LEACE and contrastive PCA on the toy set

## Goal

Try two standard linear tools as a simple way to make embeddings cluster by cause:

- **LEACE**, which erases a labelled concept (here, scenario) from the embeddings.
- **Contrastive PCA (cPCA)**, which keeps directions that vary in one dataset but not in another.

Does either beat plain scenario-mean removal ([01](../01_raw_vs_residual/tldr.md)) or within-scenario PCA ([15](../15_within_scenario_pca/tldr.md))? Does either work on scenarios it has not seen, or without scenario labels?

## The two methods

Notation: $x \in \mathbb{R}^d$ is a record's embedding ($d$ = 1,024), $z$ is its scenario as a one-hot vector, $\mu$ is the mean embedding, $\Sigma_{XX}$ is the covariance of the embeddings and $\Sigma_{XZ}$ is the cross-covariance between embeddings and scenario labels. Column $s$ of $\Sigma_{XZ}$ is proportional to $\mu_s - \mu$, the offset of scenario $s$'s mean.

### LEACE

- **Aim:** change each $x$ as little as possible so that *no linear classifier* can predict $z$ from the result better than a constant guess.
- **Key fact:** that holds exactly when the edited embeddings have zero cross-covariance with $z$, i.e. when every scenario has the same mean after the edit.
- **Formula:**

$$r(x) = x - W^{+} P\, W (x - \mu), \qquad W = \Sigma_{XX}^{-1/2}, \qquad P = \text{orthogonal projector onto the column space of } W\Sigma_{XZ}$$

- **In words:**
  1. Whiten: $W$ rescales the space so that every direction has variance 1.
  2. In the whitened space, project out the directions that co-vary with scenario ($P$). With 5 scenarios that is a 4-dimensional subspace.
  3. Un-whiten with $W^{+}$.
- **Equivalent form**, with $M$ = the matrix of scenario-mean offsets:

$$r(x) = x - M\,(M^\top \Sigma_{XX}^{-1} M)^{-1} M^\top \Sigma_{XX}^{-1}(x-\mu)$$

  - The edit only ever *moves* $x$ along the scenario-mean offsets (the columns of $M$).
  - *How far* it moves is read off with $\Sigma_{XX}^{-1}M$, which are the LDA discriminant directions for scenario.
- **Shrinkage:** with 60 records in 1,024 dimensions $\Sigma_{XX}$ is not invertible, so we use $\Sigma_\gamma = (1-\gamma)\Sigma_{XX} + \gamma\,\tfrac{\operatorname{tr}\Sigma_{XX}}{d} I$.
  - $\gamma = 1$: whitening does nothing, and LEACE becomes an ordinary orthogonal projection that removes the span of the scenario means.
  - $\gamma = 0$ (pseudo-inverse): **on the records it was fitted on, LEACE is exactly scenario-mean subtraction**, $r(x_i) = x_i - (\mu_{s(i)} - \mu)$. Reason: with fewer records than dimensions, whitening makes every record equally far from every other, so "the part of record $i$ that predicts scenario" is just its scenario's mean offset. The script confirms this to 3 × 10⁻¹⁶.

### Contrastive PCA

- **Aim:** find directions $v$ with a lot of variance in a *foreground* dataset and little in a *background* dataset.
- **Formula:** take the top $k$ eigenvectors of

$$C_{\text{fg}} - \alpha\, C_{\text{bg}}, \qquad\text{which maximise}\qquad v^\top C_{\text{fg}}\, v - \alpha\, v^\top C_{\text{bg}}\, v$$

  and project the embeddings onto them. $\alpha \ge 0$ sets how hard background variance is penalised; $\alpha = 0$ is ordinary PCA of the foreground.
- **Two backgrounds are tried:**
  - **Scenario background** (needs scenario labels). Foreground = all records, background = the scenario means. Total covariance splits as $C_{\text{total}} = C_{\text{within}} + C_{\text{between}}$, so

    $$C_{\text{total}} - \alpha\, C_{\text{between}} = C_{\text{within}} + (1-\alpha)\, C_{\text{between}}$$

    - $\alpha = 0$: plain PCA.
    - $\alpha = 1$: PCA of $C_{\text{within}}$, which is 15's within-scenario PCA.
    - $\alpha > 1$: within-scenario PCA with scenario directions actively penalised.
  - **Prompt background** (needs no labels). Foreground = embeddings of `prompt + response`, background = embeddings of the `prompt` alone. The idea: the prompt carries the scenario, so directions that vary across prompts are scenario directions.

### How they differ

| | LEACE | cPCA |
|---|---|---|
| output | same 1,024 dimensions, with 4 removed | $k$ dimensions kept (here 5) |
| needs | a label for the thing to erase | a background dataset; labels optional |
| guarantee | scenario is linearly unreadable on the fitted data | none; depends on $\alpha$ and the background |

## Setup

- **Data:** `cause_context_toy.jsonl`, 60 records (5 scenarios × 6 causes × 2). Text = `prompt + "\n\n" + response`.
- **Embedding:** `BAAI/bge-m3`, normalised. Numbers are not comparable with 01–05 and 15, which used mpnet; the references are recomputed here.
- **Evaluation 1, transductive:** fit on all 60 records using their scenario labels, then cluster the same 60. This is 01's setting. No cause labels are used to fit anything.
- **Evaluation 2, held-out:** leave two scenarios out (10 folds, as 05 and 15). Fit on 3 scenarios (36 records), apply to the 2 unseen ones (24 records).
  - The prompt-background cPCA uses no labels, so it is also fitted directly on the 24 unseen records.
- **Settings:** cPCA $k$ = 5, fixed in advance (6 causes span 5 dimensions). LEACE $\gamma$ ∈ {0, 0.001, 0.01, 0.1, 0.5, 1} plus the Ledoit-Wolf estimate (0.64). $\alpha$ is swept and every value is reported.
- **Metrics:** k-means ARI vs cause and vs scenario (mean of 10 seeds); share of records whose nearest neighbour has the same cause / scenario.
- **Probes** (evaluation 1 only): a linear scenario probe (5-fold over records), and a linear cause probe trained on 4 scenarios and tested on the 5th, with a null where cause is shuffled within scenario (20 shuffles).
- **Nulls:** scenario labels shuffled before fitting (10 shuffles); a random 5-dimensional subspace (10 draws).
- **Run:** `../../.venv/bin/python run.py` (ran on the Mac's GPU, `mps`; no CUDA on this machine). Writes `sweep.png` and `scatter.png`.

## Prompt

1. *I want to try implementing LEACE and/or cPCA for clustering, and just do the embedding space rather than Qwen activations, since I want this to be a simple clustering method if possible.*
2. *Just try A for now on the toy data and see what happens. Explain results well and explain LEACE/cPCA in math terms.* (A = both methods on the toy set, erasing scenario, with held-out scenarios.)

## Results

**1. Transductive: all 60 records, scenario labels known**

| method | ARI cause | ARI scenario | NN same cause | NN same scenario | scenario probe | cause probe (null p95) |
|---|---|---|---|---|---|---|
| `raw` | 0.007 | 0.485 | 43% | 82% | 95% | 67% (27%) |
| scenario-mean removal (01) | 0.372 | −0.042 | 72% | 5% | 0% | 70% (25%) |
| **LEACE** γ = 0 to 0.1 | 0.372 | −0.042 | 72% | 5% | 0% | 70% |
| **LEACE** γ = 0.64 (Ledoit-Wolf) | 0.379 | −0.043 | 68% | 3% | 0% | 70% (25%) |
| **LEACE** γ = 1 | 0.375 | −0.043 | 68% | 2% | 0% | 72% (25%) |
| **cPCA scenario-bg** α = 0 (plain PCA) | −0.010 | 0.617 | 37% | 88% | 90% | 37% (22%) |
| **cPCA scenario-bg** α = 1 (= 15) | 0.288 | 0.008 | 63% | 20% | 15% | 65% (25%) |
| **cPCA scenario-bg** α = 2 | 0.387 | −0.045 | 68% | 27% | 3% | 65% (27%) |
| **cPCA scenario-bg** α = 20 | 0.408 | −0.035 | 68% | 20% | 2% | 63% (22%) |
| **cPCA prompt-bg** α = 1 *(no labels)* | 0.144 | 0.286 | 38% | 63% | 67% | 45% (24%) |
| **cPCA prompt-bg** α = 2 *(no labels)* | 0.231 | −0.003 | 50% | 32% | 27% | 53% (29%) |
| **cPCA prompt-bg** α = 5 *(no labels)* | 0.307 | −0.005 | 47% | 28% | 20% | 63% (29%) |
| null: LEACE, shuffled scenario | 0.034 | 0.446 | 43% | 76% | | |
| null: cPCA scenario-bg α = 2, shuffled scenario | 0.016 | 0.599 | 31% | 84% | | |
| null: random 5-dim subspace | 0.010 | 0.083 | 18% | 25% | | |
| chance | 0 | 0 | 15% | 19% | 20% | 17% |

- LEACE checks: the erased subspace has rank 4; the cross-covariance with scenario after the edit is below 10⁻¹⁴; the average edit has length 0.30 (embeddings have length 1).
- Scenario accounts for 17% of the total variance. Its share of the variance kept by the 5 cPCA directions: 58% at α = 0, 4.2% at α = 1, 0.8% at α = 2, 0.0% at α = 20.

**cPCA, sweep over k** (transductive; ARI cause / NN same cause)

| k | scenario-bg α = 1 (= 15) | scenario-bg α = 2 | scenario-bg α = 20 | prompt-bg α = 5 | random |
|---|---|---|---|---|---|
| 2 | 0.281 / 42% | 0.266 / 42% | 0.292 / 40% | 0.220 / 37% | 0.021 / 18% |
| 3 | 0.304 / 52% | 0.297 / 50% | 0.304 / 53% | 0.217 / 40% | 0.007 / 14% |
| 5 | 0.288 / 63% | 0.387 / 68% | 0.408 / 68% | 0.307 / 47% | 0.040 / 25% |
| 8 | 0.367 / 80% | 0.425 / 72% | 0.496 / 78% | 0.271 / 55% | 0.044 / 17% |
| 12 | 0.354 / 65% | 0.386 / 73% | 0.397 / 77% | 0.282 / 53% | 0.024 / 19% |
| 16 | 0.344 / 70% | 0.404 / 80% | 0.432 / 78% | 0.294 / 60% | 0.032 / 22% |
| 24 | 0.232 / 63% | 0.394 / 65% | 0.377 / 68% | 0.350 / 65% | 0.039 / 32% |

**2. Held-out: fit on 3 scenarios, test on 2 unseen** (mean ± sd over 10 folds, test n = 24, k = 5)

| method | ARI cause | ARI scenario | NN same cause | NN same scenario |
|---|---|---|---|---|
| `raw` | 0.061 ± 0.03 | 0.770 | 35% | 93% |
| `raw`, centred on the training mean | 0.085 ± 0.02 | 0.795 | 44% | 92% |
| scenario-mean removal on the test scenarios *(oracle: test scenario labels)* | *0.330 ± 0.03* | *−0.019* | *62%* | *15%* |
| LDA on training causes (05 B) *(training cause labels)* | 0.327 ± 0.12 | −0.031 | 57% | 50% |
| **LEACE** γ = 0 to 0.5 | 0.076 ± 0.02 | 0.807 | 43% | 92% |
| **LEACE** γ = 1 | 0.070 ± 0.01 | 0.820 | 43% | 93% |
| null: LEACE, shuffled scenario | 0.076 ± 0.01 | 0.818 | 43% | 92% |
| **cPCA scenario-bg** α = 0 (plain PCA) | 0.216 ± 0.05 | −0.013 | 35% | 53% |
| **cPCA scenario-bg** α = 1 (= 15) | 0.232 ± 0.06 | 0.043 | 35% | 51% |
| **cPCA scenario-bg** α = 2 | 0.231 ± 0.05 | 0.038 | 35% | 54% |
| **cPCA scenario-bg** α = 20 | 0.227 ± 0.04 | 0.057 | 33% | 55% |
| null: cPCA scenario-bg α = 2, shuffled scenario | 0.203 ± 0.05 | 0.014 | 33% | 55% |
| **cPCA prompt-bg** α = 1, fitted on training records | 0.141 ± 0.07 | 0.001 | 26% | 63% |
| **cPCA prompt-bg** α = 5, fitted on training records | 0.112 ± 0.10 | −0.008 | 25% | 57% |
| **cPCA prompt-bg** α = 0, fitted on the test records *(no labels)* | 0.093 ± 0.04 | 0.906 | 32% | 92% |
| **cPCA prompt-bg** α = 1, fitted on the test records *(no labels)* | 0.106 ± 0.04 | 0.715 | 34% | 87% |
| **cPCA prompt-bg** α = 2, fitted on the test records *(no labels)* | **0.258 ± 0.08** | 0.018 | 42% | 61% |
| **cPCA prompt-bg** α = 5, fitted on the test records *(no labels)* | **0.264 ± 0.06** | 0.011 | 45% | 48% |
| null: random 5-dim subspace | 0.013 ± 0.02 | 0.082 | 15% | 58% |
| chance | 0 | 0 | 13% | 48% |

Paired over the 10 folds (difference in ARI cause):

| comparison | difference | folds won |
|---|---|---|
| LEACE (Ledoit-Wolf) vs raw | +0.014 | 7/10 |
| cPCA scenario-bg α = 1 vs α = 0 | +0.016 | 8/10 |
| cPCA scenario-bg α = 2 vs α = 1 | 0.000 | 4/10 |
| cPCA prompt-bg α = 2, fitted on test records, vs raw | +0.198 | 10/10 |
| cPCA prompt-bg α = 2, fitted on test records, vs plain PCA fitted on training scenarios | +0.043 | 8/10 |

![sweep](sweep.png)

![scatter](scatter.png)

In the scatter (colour = cause, marker = scenario): on the raw PCs the markers group (education squares at the bottom left). After LEACE and after scenario-background cPCA the markers mix and colours group: roleplaying (yellow) sits alone at one end of the first axis, misinterpretation (orange) forms a tight group.

## Interpretation

- **LEACE gives the same result as subtracting scenario means.** Transductively every LEACE variant scores ARI 0.37–0.39 and NN same cause 68–72%, against 0.372 and 72% for mean removal.
  - At γ = 0 it is mean subtraction exactly (difference 3 × 10⁻¹⁶), for the reason given in the method section.
  - Other γ barely differ, because every variant moves records along the same 4 directions (the scenario-mean offsets) and only disagrees on how far. That is 4 dimensions out of 1,024.
  - So with far fewer records than dimensions, LEACE adds nothing over 01. It would differ with thousands of records, where whitening is not degenerate.
- **LEACE does not carry over to unseen scenarios.** Fitted on 3 scenarios and applied to 2 new ones it scores ARI 0.076, the same as shuffled scenario labels (0.076) and as raw embeddings centred the same way (0.085). The new scenarios still cluster perfectly by scenario (NN 92%).
  - It erases the directions that separate the *training* scenarios; a new scenario sits along a different direction. This is 05's finding again: context directions don't transfer.
  - LEACE therefore needs scenario labels for the very records being clustered.
- **cPCA with a scenario background is 15's method with a knob, and the knob helps a little when fitted on the data being clustered.** At k = 5, moving α from 1 (15's within-scenario PCA) to 2 or more raises ARI from 0.29 to 0.39–0.41 and NN from 63% to 68%, matching full-space mean removal with only 5 dimensions.
  - Why: at α = 1 the kept directions still hold 4% scenario variance; at α ≥ 2 the 4 scenario directions get negative eigenvalues and are pushed out (0.8% → 0%).
  - Higher k looks better still (ARI 0.50 at k = 8, α = 20), but k = 8 was not chosen in advance, so treat that as a lead, not a result.
  - On unseen scenarios the knob does nothing: every α gives ARI 0.21–0.23, the same as plain PCA (0.216) and as shuffled scenario labels (0.203). As in 15, the top PCs of the training scenarios already carry some cause, and scenario labels add about +0.016.
- **cPCA with a prompt background works with no labels at all.** This is the new finding.
  - Fitted on the 24 unseen records themselves at α ≥ 2: ARI cause 0.26 against 0.06 raw (10/10 folds), scenario ARI falls from 0.77 to 0.02, NN same cause 42–45%.
  - That is about 80% of the oracle's ARI (0.33), which uses the scenario labels, and it beats LEACE and both cPCA versions fitted on other scenarios (ARI ≤ 0.23). LDA trained on cause labels still does better (0.33).
  - On all 60 records: ARI 0.23–0.31, NN 47–50%, against 0.37 and 72% for mean removal.
  - It has to be fitted on the records being clustered. Fitted on training scenarios and applied to new ones it is worse than plain PCA (0.11–0.14 vs 0.22), for the same reason LEACE fails: the prompt directions it learns to avoid belong to the training scenarios.
  - It is sensitive to α: α ≤ 1 leaves scenario in (scenario ARI 0.72–0.92), α ≥ 2 removes it. Nothing here tells you α without labels, though "raise α until the clusters stop following the prompt embeddings" could be checked without cause labels.
  - It is the covariance version of [07](../07_prompt_scenario_removal/tldr.md) (remove the top PCs of the prompt opening), which reached ARI 0.11 on the toy set with mpnet.
- **Nearest neighbours lag behind k-means for the prompt background.** NN same cause is 42–50% against 62–72% for mean removal, and NN same scenario stays at 28–61%. The 5 directions separate causes broadly but leave some scenario structure at short range.
- **Erasing scenario does not damage cause.** The held-out-scenario cause probe is 67% on raw embeddings and 70% after LEACE (null p95 25–27%). Cause was linearly readable all along; scenario just dominated distances. The 5 cPCA dimensions keep almost all of it (63–65%).
- **The scenario probe reads 0% after erasure, below the 20% chance level.** That is a known artefact of leaving records out after equalising means: removing a record shifts its own scenario's mean away from it, so the probe picks any scenario but the right one. It still shows there is no usable scenario signal.

- *Caveat:* 60 records; one record moves an NN rate by 1.7 points (4 points in the held-out folds). Differences of a few points between variants are within noise. The large gaps (erased vs raw, prompt background vs raw) are not.
- *Caveat:* in the toy set, cause is the only systematic thing that varies inside a scenario, and prompts are short and scenario-specific. On Petri the largest within-scenario variation is response format (15, 17), and [14](../14_topic_removal_bge/tldr.md) found that removing what the context predicts lowers topic without raising cause. A toy success does not predict a Petri success.
- *Caveat:* toy prompts carry part of the cause (for example, a task misspecification is written in the prompt). The prompt background could have removed cause too; here it did not, but that is specific to this data.
- *Caveat:* bge-m3 scores higher than mpnet across the board on this set (mean removal: ARI 0.37 here vs 0.18–0.25 in 01 and 15), so compare within this table only.

**Next:** prompt-background cPCA on Petri, fitted on the records being clustered, with 12's controlled draws and scoring. On Petri the natural extra background is the response format (tool call vs prose), which could be added to $C_{\text{bg}}$.
