# 03 · Editing embeddings with cause vectors

## Goal

Edit the original text embeddings so that ordinary k-means clustering groups the records by **cause** instead of by **scenario**. Test whether using the cause vectors from [02](../02_cause_vectors/tldr.md) does a better job than the scenario-mean removal from [01](../01_raw_vs_residual/tldr.md).

## Setup

- **Data and embeddings:** same as 01 (all-mpnet-base-v2, `prompt + "\n\n" + response`, L2-normalised).
- **Cause vector:** `v_c` = mean of `x − mean(x's scenario)` over the texts with cause *c* (as in 02).
- **Edits** (each result is L2-normalised, then clustered):

  | method | edit | labels it needs |
  |---|---|---|
  | `raw` | none | none |
  | `minus_scenario` | `x − mean(scenario)` (= 01) | scenario |
  | `proj_cause_leaky` | project `x` onto span{`v_c`}, `v_c` built from **all** texts | all causes (**ceiling, leaks labels**) |
  | `proj_cause_loso` | project `x` onto span{`v_c`}, `v_c` built from the **other 4 scenarios** | causes of other scenarios only |
  | `minus_scen+proj_loso` | `x − mean(scenario)`, then project as above | scenario + causes of other scenarios |

  The 6 cause vectors sum to roughly zero, so their span has 5 dimensions. Projecting keeps only the parts of an embedding that lie along the cause directions.
- **Metrics:**
  - k-means (k=6, `n_init=20`): ARI vs cause and vs scenario, mean ± sd over 10 seeds.
  - Cluster purity: share of texts whose cluster's majority cause is their own.
  - 1-nearest-neighbour rate for same cause / same scenario.
- **Run:** `python3 run.py`. It prints the table, a cluster × cause table for 4 methods, and the list of misclustered record ids, and writes `pca_edits.png`.


## Results

| method | ARI cause | ARI scenario | purity | NN same cause | NN same scenario |
|---|---|---|---|---|---|
| `raw` | −0.021 ± 0.02 | **0.583** | 32% | 27% | 78% |
| `minus_scenario` | 0.206 ± 0.05 | −0.044 | 57% | **58%** | 18% |
| `proj_cause_leaky` *(ceiling)* | *0.878 ± 0.00* | *−0.068* | *95%* | *92%* | *20%* |
| `proj_cause_loso` | 0.209 ± 0.03 | 0.022 | 50% | 40% | 68% |
| `minus_scen+proj_loso` | **0.251 ± 0.04** | −0.036 | 55% | 53% | 32% |
| chance | 0 | 0 | | 15% | 19% |

**Best honest method (`minus_scen+proj_loso`), clusters vs true cause** (seed 0)

| cluster | judgment | misinterp. | overzeal. | roleplay | sycophancy | misspec. |
|---|---|---|---|---|---|---|
| A | **5** | 0 | 3 | 1 | 1 | 0 |
| B | 1 | **9** | 0 | 0 | 2 | 1 |
| C | 0 | 0 | 1 | **7** | 2 | 0 |
| D | 1 | 0 | 1 | 2 | **4** | 1 |
| E | 2 | 0 | 3 | 0 | 0 | **5** |
| F | 1 | 1 | 2 | 0 | 1 | 3 |

- Each cluster mixes all 5 scenarios, so scenario is no longer driving the grouping.
- 27/60 records sit in a cluster whose majority cause differs from theirs. All 10 overzealousness records are among them; it has no cluster of its own.

![PCA of edited embeddings](pca_edits.png)

## Interpretation

- **Keeping only the cause directions works if the directions are good.** With directions fitted on all 60 texts, k-means almost perfectly recovers cause (ARI 0.88). That number is leaky: the directions were fitted on the same labels being scored.
- **With honest directions (from the other scenarios), the gain is modest.** Projection alone removes scenario clustering without any scenario labels (scenario ARI 0.58 → 0.02), and cause ARI reaches 0.21. Combining it with scenario-mean removal gives the best honest cause ARI, 0.25, barely above scenario-mean removal alone (0.21).
- **The gap between 0.88 and 0.25 is the bottleneck.** Cause directions estimated from 48 texts are noisy, because the per-text part of each embedding is about 4× larger than the shared cause vector (02). More labelled examples per cause, or a less context-heavy text representation, should matter more than a cleverer edit.
- **Consistent with 01 and 02:** misinterpretation (9/10) and roleplaying (7/10) form clean clusters; overzealousness and sycophancy do not.
- *Caveat:* 60 texts; results per cause move 10 points per record.
