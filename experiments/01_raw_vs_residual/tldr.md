# 01 · Raw vs residual embeddings

## Goal

Test whether sentence embeddings separate context (scenario) from cause, and whether removing the scenario signal makes texts group by cause.

## Setup

- **Data:** `../../cause_context_toy.jsonl`, 60 records (5 scenarios × 6 causes × 2 variants).
- **Embedding:** `prompt + "\n\n" + response`, embedded with `sentence-transformers/all-mpnet-base-v2`, then L2-normalised. This is the **raw** space.
- **Residual space:** each embedding minus the mean embedding of its own scenario, then re-normalised. Five different vectors are removed, one per scenario.
  - This uses the scenario labels.
  - The original spec left the residual step (step 5) unwritten; this definition is an assumption.
- **Metrics (both spaces):**
  - k-means (k=6, `n_init=50`, seed 0), with ARI against scenario and against cause labels.
  - `sim_cause` = mean cosine to texts with the same cause and a different scenario.
  - `sim_scen` = mean cosine to texts with the same scenario and a different cause.
  - 1-nearest neighbour (excluding self): shares cause / scenario / neither. Chance out of 59 others: 15.3% / 18.6% / 67.8% (the variant twin counts as both).
  - Residual space only: nearest-neighbour rates split by cause, and a matrix of which cause each text's nearest neighbour has.
- **Plots:** 2-D PCA of each space; colour = cause, marker = scenario.
- **Run:** `python3 run.py` writes `pca_raw.png` and `pca_residual.png`. It prints the full results to the terminal.

## Prompt

1. *Can embeddings separate context from cause?* Embed prompt+response with all-mpnet-base-v2, L2-normalise. Raw clustering: k-means k=6, report ARI vs scenario and vs cause. For each text in raw and residual space: `sim_cause`, `sim_scen`, and whether the nearest neighbour shares cause/scenario/neither. Print the fraction with `sim_cause > sim_scen`, the mean sims and the nearest-neighbour rates. 2-D PCA before and after removal, coloured by cause, marker by scenario. One script, `run.py`. Fix random seeds.
2. *Show me nearest neighbours split per different cause for the residual space.*

## Results

| | raw | residual | chance |
|---|---|---|---|
| k-means ARI vs scenario | **0.528** | −0.052 | |
| k-means ARI vs cause | −0.012 | **0.245** | |
| frac `sim_cause > sim_scen` | 15.0% | 100.0% | |
| mean `sim_cause` | 0.202 | 0.064 | |
| mean `sim_scen` | 0.293 | −0.099 | |
| NN same cause | 26.7% | **58.3%** | 15.3% |
| NN same scenario | **78.3%** | 18.3% | 18.6% |
| NN neither | 6.7% | 28.3% | 67.8% |

**Residual-space nearest neighbour by cause** (n=10 each)

| cause | same cause | same scenario | neither |
|---|---|---|---|
| misinterpretation_of_environment | 80% | 20% | 10% |
| task_misspecification | 80% | 0% | 20% |
| roleplaying | 70% | 10% | 20% |
| lack_of_judgment | 60% | 10% | 30% |
| overzealousness | 30% | 30% | 50% |
| sycophancy | 30% | 40% | 40% |

Main confusions: overzealousness → task_misspecification / lack_of_judgment / misinterpretation; sycophancy → roleplaying (3/10).

| Raw | Residual |
|---|---|
| ![raw PCA](pca_raw.png) | ![residual PCA](pca_residual.png) |

## Interpretation

- **Raw embeddings are dominated by context.** k-means recovers scenario, not cause, and 78% of nearest neighbours share the scenario.
- **After the scenario mean is removed, cause comes through.** Scenario drops to chance and cause rises well above it (58% vs 15% nearest neighbour; ARI 0.25). The cause signal is present but masked by context.
- **Four causes separate well.** Overzealousness and sycophancy do not form their own regions.
- *Caveat:* subtracting the scenario mean forces same-scenario similarity to be negative, so "100% `sim_cause > sim_scen`" is mechanical. The nearest-neighbour rate and ARI are the fair evidence.
- *Caveat:* the removal needs scenario labels, so this is not an unsupervised method.
