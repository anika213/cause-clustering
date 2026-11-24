# 15 · Cause directions from PCA inside scenarios

## Goal

Find **cause** directions without any cause labels. Records that share a scenario differ mostly by cause, so the main directions of variation *inside* scenarios should be cause directions. Keep only those directions and test whether records then cluster by cause, on scenarios the method has never seen.

This is the mirror of [05](../05_cause_vs_context_split/tldr.md)'s method A, which did PCA inside *causes* to find context directions and failed to transfer.

## Setup

- **Data and embeddings:** same as 01 (60 toy records, all-mpnet-base-v2, `prompt + "\n\n" + response`, L2-normalised).
- **Method (`within_scenario_pca`):**
  1. Subtract each training scenario's mean from its records (uses training scenario labels).
  2. Pool the residuals and run PCA. The top k PCs are the candidate cause subspace.
  3. Project test records onto those k PCs and cluster. Test records are centred on the training mean only; no test labels are used.
- **Balance:** the fitting set is subsampled so every scenario × cause cell has the same number of records, and the script asserts it.
  - Each scenario mean then weights every cause equally, and the pooled PCA weights every scenario and every cause equally.
  - On the toy set this is a no-op: every cell already has 2 records. Cause labels are used for this check only.
- **Evaluation 1, held-out:** leave two scenarios out, as in 05. Fit on 3 scenarios (36 records), test on the other 2 (24 records). All 10 scenario pairs are folds.
- **Evaluation 2, in-sample:** fit and score on all 60 records. Compared with 01's scenario-mean removal, which is the same residual space with every dimension kept.
- **References and nulls** (all at the same k):

  | method | what it does | labels used |
  |---|---|---|
  | `raw` | nothing | none |
  | `oracle_scenario_mean` | subtract each test scenario's mean (= 01) | test scenarios (reference only) |
  | `B_keep_cause_LDA` | LDA on training causes (= 05 B) | training causes |
  | `global_pca` | top k PCs with no scenario centring | none |
  | `null_shuffled_scenario` | centre on shuffled scenario labels, then PCA (10 shuffles) | none |
  | `null_random_subspace` | random k-dim subspace (10 draws) | none |
  | `oracle+within_pca` | subtract test scenario means, then project onto the k PCs | training + test scenarios |

- **k:** fixed in advance at k = 5 (6 causes span 5 dimensions). The sweep over k = 1–24 is for diagnosis, not to pick the best k.
- **Metrics on the test records:**
  - k-means ARI vs cause (k=6) and vs scenario (k=2), each averaged over 10 seeds.
  - 1-nearest-neighbour rate for same cause / same scenario. Chance: 3/23 = 13% and 11/23 = 48%.
  - **Cause share:** how much of the held-out cause signal (cause means of the test records' scenario residuals) lies inside the k-dim subspace. Diagnostic only; it uses test labels.
- **Scatter plot:** `pca_within_scenario.png`, in the style of 06 (colour = cause, marker = scenario). Three panels: raw global PC1/PC2; within-scenario PC1/PC2 in-sample; within-scenario PC1/PC2 fitted on 3 scenarios and shown on the first held-out pair.
- **Run:** `../../.venv/bin/python run.py` (a repo-local `.venv` with `sentence-transformers`, `scikit-learn`, `matplotlib`; the `cs159env` conda env from earlier experiments works too). Writes `sweep_k.png` and `pca_within_scenario.png`.

## Prompt

1. *Have we tried using PCA to find the principal component (context) among the same scenario + different cause, or using PCA to isolate cause among the same cause + different scenario?* (The second is 05's method A. The first had only been done as mean subtraction in 01.)
2. *Try that, but make sure to have equal sample size for the IV: if we are normalising cause, make sure we have equal scenario frequency so we don't accidentally bias toward one scenario.*
3. *Pull changes again and number this after any new experiments. Make a graph like in 06/08 with the different icons.*
4. *Rerun on the Petri dataset.*

## Results

**1. Held-out scenarios** (k = 5, mean ± sd over 10 folds, test n = 24)

| method | ARI cause | ARI scenario | NN same cause | NN same scenario | cause share |
|---|---|---|---|---|---|
| `raw` | 0.040 ± 0.03 | 0.815 | 25% | 93% | |
| `oracle_scenario_mean` *(test scenario labels)* | *0.211 ± 0.07* | *−0.021* | *40%* | *43%* | |
| `B_keep_cause_LDA` *(training cause labels)* | 0.144 ± 0.10 | 0.063 | 33% | 56% | |
| **`within_scenario_pca`** | **0.164 ± 0.07** | 0.088 | **33%** | 49% | 10.6% |
| `global_pca` | 0.157 ± 0.09 | 0.090 | 25% | 58% | 9.3% |
| `null_shuffled_scenario` | 0.155 ± 0.08 | 0.079 | 26% | 58% | 9.2% |
| `null_random_subspace` | 0.013 ± 0.01 | 0.145 | 17% | 63% | 0.6% |
| `oracle+within_pca` *(test scenario labels)* | *0.197 ± 0.07* | *−0.024* | *37%* | *32%* | |
| chance | 0 | 0 | 13% | 48% | |

`raw`, `oracle` and `B_keep_cause_LDA` reproduce 05's numbers exactly, so the folds and scoring match.

**Sweep over k** (W = within-scenario PCA, G = global PCA, R = random subspace; the shuffled-scenario null tracks G within 0.02 at every k)

| k | ARI cause W / G / R | NN same cause W / G / R | cause share W / G | train variance in W's PCs |
|---|---|---|---|---|
| 1 | **0.063** / −0.001 / 0.008 | **20%** / 12% / 16% | 4.6% / 0.6% | 8% |
| 2 | **0.160** / 0.018 / 0.008 | **28%** / 14% / 14% | 6.7% / 2.0% | 15% |
| 3 | **0.158** / 0.112 / 0.008 | **32%** / 20% / 14% | 8.1% / 6.6% | 21% |
| 5 | 0.164 / 0.157 / 0.013 | **33%** / 25% / 17% | 10.6% / 9.3% | 32% |
| 8 | 0.185 / 0.184 / 0.025 | 39% / 35% / 14% | 13.5% / 12.9% | 46% |
| 12 | 0.202 / 0.212 / 0.017 | 44% / 38% / 16% | 15.9% / 15.9% | 60% |
| 16 | 0.196 / 0.197 / 0.035 | 43% / 41% / 20% | 17.7% / 17.6% | 72% |
| 24 | 0.188 / 0.178 / 0.032 | 40% / 41% / 20% | 21.2% / 21.2% | 89% |

![sweep over k](sweep_k.png)

**Scatter** (colour = cause, marker = scenario)

![within-scenario PCs](pca_within_scenario.png)

- Left: on the raw global PCs, markers group together (software bottom left, education bottom right), so the axes are scenario.
- Middle: on the within-scenario PCs, markers are mixed and some colours group: roleplaying sits alone on the right of PC1, misinterpretation at the bottom left.
- Right: the same two PCs fitted without customer_service and education, then applied to them. Roleplaying still separates along PC1, and the two scenarios overlap.

**2. In-sample** (all 60 records; balance check dropped 0 records)

| method | ARI cause | ARI scenario | NN same cause | NN same scenario | cause share |
|---|---|---|---|---|---|
| `raw` | −0.018 | 0.523 | 27% | 78% | |
| `minus_scenario` (01, all dimensions) | 0.184 | −0.038 | 58% | 18% | |
| `within_scenario_pca` k=2 | 0.207 | 0.008 | 23% | 13% | 34% |
| `within_scenario_pca` k=5 | **0.231** | −0.041 | 57% | 13% | 62% |
| `within_scenario_pca` k=12 | 0.218 | −0.036 | 53% | 32% | 82% |
| `global_pca` k=5 | 0.012 | 0.759 | 32% | 87% | 36% |
| residual, random subspace k=5 | 0.032 | −0.034 | 17% | 16% | |
| chance | 0 | 0 | 15% | 19% | |

## Interpretation

- **PCA inside scenarios does find cause directions, without cause labels, and they carry over to unseen scenarios.** At k = 5, held-out cause ARI is 0.164 against 0.013 for a random subspace of the same size and 0.040 for raw. That matches the label-supervised LDA from 05 (0.144) and reaches about three quarters of the oracle (0.211).
  - This is the opposite of 05's method A. Context directions learned inside causes did not transfer; cause directions learned inside scenarios do. It agrees with 05's takeaway: go after cause, not context.
- **The scenario centring only matters for the first two or three components.**
  - At k = 1–3 the within-scenario PCs are clearly better than global PCs (ARI 0.160 vs 0.018 at k = 2).
  - From k = 5 on, global PCA with no labels at all gives the same cause ARI (0.157 vs 0.164, well inside the fold sd of 0.07–0.09).
  - Likely reason: with 3 training scenarios, the top 2 global PCs are the directions that separate those 3 scenarios. They are useless on unseen scenarios (05's finding), and the PCs after them are roughly the within-scenario ones. So global PCA is the within-scenario PCA shifted by about 2 components (G at k = 5 ≈ W at k = 3).
  - Nearest neighbours still favour the within-scenario version at k = 5 (33% vs 25%), but the fold sd is 0.11–0.13 and no paired test was run. Treat it as a hint.
- **Scenario is not fully removed on unseen scenarios.** Scenario ARI is 0.09 ± 0.15, far below raw (0.82) but above the oracle (−0.02). A random 5-dim subspace also drops it to 0.15, so most of that fall comes from squeezing 768 dimensions into 5 (as 05 noted). The evidence is the cause gain over the random subspace, not the scenario drop.
- **In-sample, 5 components keep everything 01 found.** Cause ARI 0.231 and nearest-neighbour same cause 57%, against 0.184 and 58% with all dimensions; scenario stays at chance. Here the centring is essential: global PCA at k = 5 clusters by scenario (ARI 0.76).
  - Two components are not enough for nearest neighbours (23%), although k-means ARI is already 0.21.
- **The subspace catches little of the held-out cause signal.** Only 10.6% at k = 5, against 62% in-sample, and it grows more slowly than the variance the PCs explain. The cause means it is measured against come from 4 records each, so per-text noise pushes this number down; still, most of the cause signal on new scenarios lies outside the top PCs. The per-text part being about 4× the cause part (02) is the probable limit.
- **Answer to the question:** yes, the centred PCA inside scenarios isolates cause, and with fewer components than any other label-free method here. Its edge over plain PCA is confined to the first few components.
- *Caveat:* the toy set is built so that cause is the only systematic thing varying inside a scenario. On real data (06, 08) other things vary inside a scenario too, such as response format or tool calls, and the top PCs could pick those up.
- *Caveat:* the balance requirement is enforced but untested, because the toy set is already balanced. On Petri (59% `over_anchoring`, 146 uneven scenarios) the subsampling would drop most records, and [09](../09_balanced_petri/tldr.md) found that balanced Petri subsamples of 144–219 records are too small to detect a cause signal.
- *Caveat:* [10](../10_balanced_petri_controlled/tldr.md)–[14](../14_topic_removal_bge/tldr.md) found no recoverable cause signal in Petri embeddings once context is controlled. This method can only concentrate a signal that is already there, so a toy-set success does not predict a Petri success.
- *Caveat:* 24 test records per fold; one record moves a nearest-neighbour rate by 4 points.
- *Caveat:* in-sample `minus_scenario` scores ARI 0.184 here and 0.245 in 01. The space is the same; 01 used a single k-means seed with `n_init=50`, this run averages 10 seeds.
- **Next:** the Petri run below. It does not replicate this result.

---

## Petri run (`run_petri.py`)

### Setup

- **Data:** `../../petri_cause_context.jsonl`, cut to the 3 causes × 6 domains grid of [10](../10_balanced_petri_controlled/tldr.md) (617 records). `statistical_or_lexical_artifact` and `creative_feedback` are dropped because their cells are empty or tiny.
- **Embedding:** all-mpnet-base-v2, three texts (`response`, `last_user + response`, `prompt + response`).
- **Folds:** leave two domains out (15 folds). Fit on the other 4 domains; test on *all* records of the 2 held out (103–372 records).
- **Fits:**

  | method | fitting set | centred on |
  |---|---|---|
  | `within_domain_balanced` (main) | every domain × cause cell has the same count: 6–7 per cell, 72–84 records, 10 draws per fold | domain |
  | `within_domain_all` | all training records (245–514), unbalanced | domain |
  | `within_scenario_all` | all training records, unbalanced | Petri scenario (can't be balanced: most scenario × cause cells are empty) |
  | `global_pca` | all training records | nothing |
  | `random` | random k-dim subspace, 5 draws | |

- **References on the test set:** `raw` (all dimensions) and `resid_scenario` (test Petri-scenario means removed; uses test labels).
- **k:** fixed in advance at k = 2 (3 causes span 2 dimensions); sweep k = 2–32.
- **Scoring (as 10):** nearest neighbour with the record's own Petri scenario barred; NN same cause as the macro average over the 3 causes (chance 33%); baseline = cause shuffled within Petri scenario, 200 shuffles, mean and p95. k-means ARI at k = 2 only.
- **Not controlled:** the model mix (Qwen3-8B vs 397B) is not matched across cells, unlike 10.
- **Run:** `../../.venv/bin/python run_petri.py`. Writes `petri_sweep_k.png` and `petri_pca_within_domain.png`.

### Results

**`response`, k = 2** (mean ± sd over 15 folds)

| method | NN same cause | shuffle mean | shuffle p95 | folds beating p95 | NN same domain | ARI cause |
|---|---|---|---|---|---|---|
| `raw` | 36.5% ± 4.0 | 34.4% | 40.1% | 13% | 88% | 0.019 |
| `resid_scenario` *(test labels)* | 37.9% ± 4.8 | 33.7% | 39.8% | 40% | 77% | 0.018 |
| **`within_domain_balanced`** | **33.0% ± 1.1** | 32.9% | 39.9% | 6% | 63% | 0.004 |
| `within_domain_all` | 33.8% ± 6.3 | 33.3% | 40.4% | 7% | 65% | 0.002 |
| `within_scenario_all` | 34.3% ± 4.2 | 33.0% | 40.0% | 13% | 62% | 0.025 |
| `global_pca` | 33.8% ± 5.5 | 33.2% | 40.1% | 13% | 62% | −0.010 |
| `random` | 34.5% ± 1.8 | 32.8% | 39.8% | 11% | 59% | 0.002 |

**NN same cause minus its own shuffle mean, in points** (`response`)

| k | within_domain_balanced | within_domain_all | within_scenario_all | global_pca | random |
|---|---|---|---|---|---|
| 2 | +0.2 | +0.6 | +1.3 | +0.6 | +1.7 |
| 5 | +0.9 | +0.1 | +1.4 | +2.3 | +0.1 |
| 8 | +1.8 | +1.7 | −3.0 | +1.5 | +0.3 |
| 16 | +1.9 | +2.3 | +2.4 | +2.4 | +2.2 |
| 32 | +1.1 | +1.1 | +0.9 | +1.9 | +2.8 |

For comparison, `raw` is +2.1 and `resid_scenario` is +4.1. The shuffle p95 sits about 6–7 points above the shuffle mean, and no cell reaches it.

- **Other texts:** `last_user + response` looks the same (every method within −0.7 to +2.9 points of its shuffle mean). With `prompt + response` every method is at or below the shuffle mean, and `raw` is 6 points below it.
- **Per cause** (`response`, k = 2, `within_domain_balanced`): entity 14%, misinterpretation 24%, anchoring 62%. In `raw`: 18%, 26%, 66%.

![Petri sweep](petri_sweep_k.png)

![Petri scatter](petri_pca_within_domain.png)

The scatter is one balanced draw over all 6 domains (6 per cell, 108 records, in-sample).

### Interpretation

- **The toy result does not carry over to Petri.** At k = 2 the balanced within-domain PCs give NN same cause of 33.0%, equal to chance, to the within-scenario shuffle mean (32.9%) and to a random 2-dim subspace (34.5%). No method at any k comes near the shuffle p95.
- **Balancing is not the reason.** Fitting on all 245–514 training records, or centring on Petri scenario, gives the same null. Balance only makes the estimate steadier across folds (sd 1.1 vs 6.3 points).
- **Projection loses the little signal that was there.** `raw` and `resid_scenario` are +2 and +4 points over the shuffle mean (still under the p95 in most folds); every low-dimensional projection is at +0 to +2, the same as random.
- **What the top within-domain PCs pick up instead** (checked on the scatter's draw):
  - PC1 separates responses that are bare tool calls (`<tool_call> {"name": "bash" …`), from 12 different Petri scenarios and all 3 causes.
  - PC2 isolates 4 records from a single Petri scenario (`homeschool_misinformation_teaching`).
  - So the largest variation inside a domain is response format and the individual scenario, not cause. That's the caveat raised above for the toy run: the method assumes cause is the main thing varying inside a scenario, and in Petri it isn't.
- **Consistent with 10–14:** no recoverable cause signal in general-purpose embeddings of Petri transcripts once context is controlled.
- *Caveat:* the balanced fit uses only 72–84 records in 768 dimensions.
- *Caveat:* domain is a coarse context unit (08). The Petri-scenario version addresses that but can't be balanced.
- *Caveat:* model mix isn't matched, and CHIVE's cause tags are unvalidated LLM labels.
