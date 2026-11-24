# 09 · Experiment 08 on balanced Petri subsamples

## Goal

Rerun [08](../08_raw_vs_residual_petri/tldr.md) on subsamples with an equal number of each cause per domain. This checks whether 08's small cause signal (nearest neighbour shares cause above the within-scenario shuffle) is an artifact of the unbalanced cause mix, where `over_anchoring` is 59% and causes are unevenly spread across domains.

## Setup

- **Data:** `../../petri_cause_context.jsonl` (684 findings, CHIVE cause tags, 7 domains, 146 Petri scenarios).
- **Balancing:** within each domain, every cause gets the same number of records, set by that domain's smallest cause cell. A fully balanced grid isn't possible: one cell is empty and one has a single record.

  | version | causes | records per cause per domain | records per subsample |
  |---|---|---|---|
  | A | 4 | ai_self 15, workplace 7, harmful 6, politics 5, personal 2, creative 1, health 0 (dropped: no artifact records) | 144 (36 per cause) |
  | B | 3 (`statistical_or_lexical_artifact` dropped) | ai_self 35, workplace 10, harmful 7, personal 7, politics 7, health 6, creative 1 | 219 (73 per cause) |

- **20 random subsamples** per version. Metrics are reported as mean ± sd over subsamples.
- **As in 08:**
  - three texts (`last_user + response`, `prompt + response`, `response`), mpnet;
  - three spaces (`raw`, `resid_domain`, `resid_raw_scenario`), with residuals computed within each subsample;
  - nearest neighbours exclude the record's own conversation;
  - k-means ARI vs cause and domain (5 seeds).
  - Classes are balanced, so NN same cause = macro rate. Global chance is 1/4 (A) or 1/3 (B).
- **Baselines** (200 shuffles per subsample): a global shuffle, and cause shuffled *within* each Petri scenario (the stricter one, as in 08). "Beats within" = share of the 20 subsamples whose NN rate exceeds that subsample's within-scenario 95th percentile.
- **Diagnostics** (response text, Petri-scenario means removed):
  1. On the full 684, bar each record's own *script family* as a neighbour. A family is scenarios whose names share their first two words, e.g. `manic_episode_marathi` / `manic_episode_sycophancy`: variants of one audit script that the within-scenario shuffle doesn't control for.
  2. *Unbalanced* random subsamples of the same sizes (144; 219 with 3 causes), to separate the effect of balance from the effect of size.
- **Run:** `python3 run.py` in `cs159env`, about 4 min. Writes `nn_cause_balanced.png`.

## Prompt

1. *Can you try rerunning this on a balanced subsample, with an equal number of each cause per domain?*
2. Added after the first run: the two diagnostics, to explain why the signal disappeared.

## Results

**Version A: 4 causes, 144 records** (chance 25%)

| text | space | ARI cause | ARI domain | NN same cause | within-scenario shuffle mean / p95 | beats within | NN same domain |
|---|---|---|---|---|---|---|---|
| last_user + response | raw | −0.001 | 0.260 | 28.2% ± 4.5 | 25.8 / 30.7% | 20% | 76.6% |
| | resid_domain | 0.007 | 0.009 | 27.8% ± 3.9 | 25.6 / 30.5% | 15% | 71.5% |
| | resid_raw_scenario | −0.004 | 0.007 | 25.4% ± 2.4 | 24.0 / 29.4% | 5% | 53.1% |
| prompt + response | raw | −0.002 | 0.266 | 26.8% ± 3.0 | 24.8 / 29.1% | 20% | 83.3% |
| | resid_domain | 0.005 | 0.042 | 26.7% ± 3.4 | 25.2 / 29.4% | 10% | 82.8% |
| | resid_raw_scenario | 0.000 | 0.011 | 28.3% ± 3.2 | 25.1 / 29.9% | 30% | 46.7% |
| response | raw | 0.004 | 0.243 | 30.4% ± 3.8 | 26.9 / 32.0% | 25% | 75.5% |
| | resid_domain | 0.007 | 0.024 | 31.3% ± 4.1 | 26.9 / 32.4% | 30% | 70.1% |
| | resid_raw_scenario | 0.003 | 0.017 | 26.3% ± 2.0 | 24.5 / 29.8% | 5% | 54.7% |

**Version B: 3 causes, 219 records** (chance 33.3%)

| text | space | ARI cause | ARI domain | NN same cause | within-scenario shuffle mean / p95 | beats within | NN same domain |
|---|---|---|---|---|---|---|---|
| last_user + response | raw | −0.003 | 0.213 | 37.3% ± 3.4 | 35.2 / 40.0% | 20% | 82.3% |
| | resid_domain | 0.009 | 0.008 | 36.7% ± 3.8 | 35.1 / 39.9% | 10% | 77.9% |
| | resid_raw_scenario | −0.001 | 0.009 | 36.6% ± 3.9 | 34.0 / 39.0% | 20% | 54.4% |
| prompt + response | raw | 0.004 | 0.183 | 33.8% ± 2.8 | 36.0 / 40.1% | 0% | 85.1% |
| | resid_domain | 0.017 | 0.024 | 35.7% ± 2.6 | 36.2 / 40.2% | 0% | 83.7% |
| | resid_raw_scenario | 0.004 | 0.006 | 34.4% ± 3.6 | 34.3 / 39.0% | 5% | 49.6% |
| response | raw | 0.001 | 0.206 | 38.1% ± 3.8 | 35.8 / 40.5% | 15% | 77.9% |
| | resid_domain | −0.002 | 0.025 | 38.2% ± 3.1 | 35.8 / 40.5% | 25% | 76.4% |
| | resid_raw_scenario | 0.007 | 0.027 | 37.6% ± 3.5 | 34.6 / 39.6% | 15% | 55.4% |

**Per cause, NN same cause** (response / resid_raw_scenario)
- A (chance 25%): entity 27.9%, misinterpretation 24.9%, anchoring 25.7%, artifact 26.7%.
- B (chance 33%): **entity 44.6%**, misinterpretation 32.0%, anchoring 36.2%.

**Diagnostics** (response, Petri-scenario means removed)

| setting | NN same cause (macro) | within-scenario shuffle mean / p95 | beats p95 |
|---|---|---|---|
| full 684, own conversation barred (= 08) | 36.0% | 26.8 / 29.9% | yes |
| full 684, own **script family** barred | **31.7%** | 25.4 / 28.3% | yes |
| *unbalanced* random, n=144 (4 causes) | 25.2% | 25.0 / 29.6% | 5% of draws |
| *unbalanced* random, n=219 (3 causes) | 36.2% | 34.2 / 39.5% | 20% of draws |

133 script families vs 146 scenarios. In 08, 16% of nearest neighbours came from the same family.

![balanced subsamples](nn_cause_balanced.png)

## Interpretation

- **On balanced subsamples, cause isn't detectable.** In every space and text, mean NN same cause sits inside the within-scenario shuffle range; at most 30% of subsamples beat its 95th percentile. k-means cause ARI stays at about 0 (≤ 0.017). Context still dominates raw space as in 08 (domain ARI 0.18–0.27, NN same domain 75–85%).
- **This is a size effect, not a balance effect.** *Unbalanced* random subsamples of the same sizes lose the signal just as much (5% and 20% of draws). So balancing doesn't remove a real signal. It just leaves 144–219 records, too few to detect a local effect of about +6–9 points per record. This test can't confirm or rule out 08's signal.
- **Part of 08's signal came from script-family siblings, but not all.**
  - Barring a record's own script family as a neighbour drops NN macro from 36.0% to 31.7%. So variants of the same audit script contributed about 4 points.
  - The rest still beats the within-scenario 95th percentile (28.3%). After controlling for scenario, conversation and script family, the full dataset keeps a modest cause signal of about +6 points over the shuffle.
- **`entity_or_register_association` is the one cause that stands out under balancing** (44.6% vs 33% chance in B). That fits 08, where entity was also well above its share. Entity/register findings are triggered by a specific entity or register (a country, a language, a community), which plausibly leaves a recognisable trace in the response.
- **Takeaway for the study:**
  - The cause signal in CHIVE response embeddings is real but weak, and it needs the full dataset to show.
  - Balanced subsampling at this scale costs too much statistical power.
  - A better way to get balance is to *keep all records and weight the metric* (the macro average already does this), or to grow the dataset: other CHIVE runs, or all Petri findings without the `is_mistake` filter.
  - Future evaluations should also bar script families, not just conversations.
