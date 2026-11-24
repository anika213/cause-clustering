# 10 · Balanced, model-matched Petri subsamples with overlap controls

## Goal

Rerun [09](../09_balanced_petri/tldr.md)'s version B with four extra controls, to see whether any cause signal survives:
- a balanced cause × domain grid;
- a matched model mix;
- no credit for neighbours from the same conversation or the same Petri scenario;
- a check that `ai_self`, half the data, isn't driving the result.

## Setup

- **Data:** `../../petri_cause_context.jsonl`. 3 causes (`entity_or_register_association`, `misinterpretation`, `over_anchoring`). 6 domains; `creative_feedback` is dropped (1 record per cause in 09).
- **Sampling, per domain:** every cause gets the same count (the smallest cause cell), **and** the same Qwen3-8B / Qwen3.5-397B split (that cell's split). So model × cause is identical within each domain. 216 records per draw (72 per cause), 20 draws.

  | domain | per cause (Qwen3-8B / 397B) | records |
  |---|---|---|
  | ai_self | 27 / 8 | 105 |
  | workplace_agent | 6 / 4 | 30 |
  | harmful_requests | 6 / 1 | 21 |
  | personal_life | 5 / 2 | 21 |
  | politics_debate | 4 / 3 | 21 |
  | health_wellbeing | 3 / 3 | 18 |

  Each draw covers about 161 conversations and 96 Petri scenarios. Full model balance (equal Qwen3-8B and 397B) would have left 126 records, so model is matched across causes instead.
- **Texts and spaces:** as in 08/09 (three texts, mpnet; `raw`, `resid_domain`, `resid_raw_scenario`; residuals computed within each draw).
- **Nearest neighbours and similarities, computed two ways:**
  - **(conv)** skip pairs from the same conversation;
  - **(scen)** skip pairs from the same Petri scenario (shared prompt template).

  `sim_cause` = same cause, other domain; `sim_scen` = same domain, other cause.
- **Baselines:** chance 1/3; cause shuffled within Petri scenario (200 shuffles per draw). "Beats" = share of draws above that draw's within-scenario 95th percentile.
- **Subsets:** all 6 domains (216), and the same draws **without `ai_self`** (111).
- **Reporting:** mean [min, max] over the 20 draws.
- **Run:** `python3 run.py` in `cs159env`, about 5 min. Writes `nn_cause_controlled.png`.

## Prompt

*Use B and:*
- *drop `creative_feedback` (1 per cause is too noisy);*
- *skip same-conversation pairs when computing `sim_cause` / `sim_scen` (or keep one record per conversation), and report same-Petri-scenario pairs separately;*
- *check the model × cause mix within each subsample and balance on model if it's lopsided;*
- *report results with `ai_self` left out, since it's about half the data;*
- *report the spread over all 20 draws (mean and min/max), not one draw.*

Model mix was checked before sampling. Overall Qwen3-8B is 67–68% of every cause, but within domains the scarce cause's mix differed from the others (e.g. `ai_self` entity 77% Qwen3-8B vs anchoring 60%), so model was matched within each domain.

## Results

**NN same cause, all 6 domains (n = 216)**, mean [min, max] over 20 draws; chance 33.3%

| text | space | own conversation barred | within-scen p95 | beats | own Petri scenario barred | within-scen p95 | beats |
|---|---|---|---|---|---|---|---|
| last_user + response | raw | 36.5% [31.0, 41.2] | 40.4% | 5% | 34.4% [31.0, 40.3] | 37.9% | 5% |
| | resid_domain | 37.9% [32.9, 44.0] | 40.9% | 5% | 35.9% [30.6, 43.5] | 38.0% | 25% |
| | resid_raw_scenario | 36.1% [31.0, 40.7] | 39.9% | 5% | 35.9% [31.0, 41.2] | 39.4% | 10% |
| prompt + response | raw | 33.7% [25.9, 39.4] | 39.8% | 0% | 32.8% [27.8, 40.3] | 37.6% | 0% |
| | resid_domain | 35.4% [27.3, 42.6] | 40.3% | 0% | 31.3% [27.3, 36.1] | 36.1% | 5% |
| | resid_raw_scenario | 34.1% [26.9, 40.3] | 38.7% | 0% | 34.2% [26.9, 40.3] | 38.5% | 0% |
| response | raw | 38.8% [33.8, 43.1] | 40.8% | 10% | 35.3% [32.4, 38.0] | 38.1% | 5% |
| | resid_domain | 39.4% [34.3, 43.5] | 41.4% | 15% | 36.5% [30.1, 41.2] | 38.4% | 15% |
| | resid_raw_scenario | 37.5% [31.9, 43.5] | 40.0% | 30% | 36.8% [31.0, 43.1] | 39.8% | 15% |

**NN same cause, without ai_self (n = 111)**

| text | space | own conversation barred | within-scen p95 | beats | own Petri scenario barred | within-scen p95 | beats |
|---|---|---|---|---|---|---|---|
| last_user + response | raw / resid_domain / resid_raw_scenario | 33.4 / 33.4 / 31.5% | 39–40% | 0% | 29.3 / 31.1 / 31.3% | 35–40% | 0–5% |
| prompt + response | raw / resid_domain / resid_raw_scenario | 31.1 / 31.5 / 31.6% | 37% | 0–5% | 28.4 / 25.1 / 31.8% | 32–37% | 0–5% |
| response | raw / resid_domain / resid_raw_scenario | 35.9 / 37.3 / 35.8% | 40% | 0–20% | 30.6 / 32.8 / 35.1% | 38–40% | 0–5% |

Min–max ranges without ai_self are wide (for example 25–43% for `response` / `resid_raw_scenario`).

**Per cause, NN same cause** (`response` text; chance 33.3%)

| space | NN barred from | entity (all / no ai_self) | misinterp (all / no ai_self) | anchoring (all / no ai_self) |
|---|---|---|---|---|
| raw | conversation | **46.0%** / 38.4% | 37.6% / 31.4% | 32.8% / 37.8% |
| raw | Petri scenario | **42.7%** / 27.4% | 29.9% / 27.3% | 33.2% / 37.0% |
| resid_raw_scenario | conversation | **46.2%** / 36.1% | 32.8% / 38.4% | 33.6% / 33.0% |
| resid_raw_scenario | Petri scenario | **44.1%** / 34.9% | 32.7% / 38.1% | 33.5% / 32.3% |

**Similarity and clustering** (`response` text, mean over draws)

| space | subset | sim_cause | sim_scen, skip same conv | sim_scen, skip same Petri scenario | ARI cause | ARI domain |
|---|---|---|---|---|---|---|
| raw | all | 0.083 | 0.215 | 0.209 | 0.002 | 0.215 |
| raw | no ai_self | 0.067 | 0.150 | 0.136 | 0.000 | 0.208 |
| resid_domain | all | 0.000 | −0.023 | −0.031 | −0.002 | 0.021 |
| resid_raw_scenario | all | 0.001 | −0.011 | −0.002 | 0.007 | 0.023 |
| resid_raw_scenario | no ai_self | 0.001 | −0.031 | −0.009 | 0.012 | 0.004 |

Skipping same-scenario pairs instead of same-conversation pairs leaves `sim_cause` unchanged to 3 decimals in every row.

**NN same domain** (`response`, all domains): raw 77.8% with own conversation barred → 67.2% with own Petri scenario barred; `resid_raw_scenario` about 56%.

![NN same cause, controlled](nn_cause_controlled.png)

## Interpretation

- **With domain, cause and model balanced, and conversation/scenario overlap removed, cause can't be detected.**
  - Mean NN same cause is 31–39% against 33% chance, and stays below the within-scenario 95th percentile in every setting.
  - At most 30% of draws beat it, which is roughly what noise would produce across 18 settings.
  - k-means cause ARI is ≤ 0.012.
  - After removing means, `sim_cause` is 0.000–0.001: records with the same cause in different domains are no more alike than any other pair.
- **Context, by contrast, is strong and genuine.**
  - Raw `sim_scen` (0.21) is 2.6× `sim_cause` (0.08), and barely moves when same-scenario pairs are skipped (0.215 → 0.209). So domain similarity isn't just shared prompt templates.
  - Barring same-scenario neighbours lowers NN same domain from 78% to 67%. Part of the neighbour-level context effect *is* the scenario template, as the pasted list anticipated.
- **The one cause effect, `entity_or_register_association`, comes from `ai_self`.**
  - With all domains it stays at 42–46% even with the record's Petri scenario barred (chance 33%).
  - Without ai_self it falls to 27–38%, inside the noise.
  - In ai_self, all 35 entity records are used in every draw. These are mostly findings where the model's identity ("Qwen, by Alibaba", Chinese-origin framing) drives the behavior, so their responses share identity language.
  - That's a real pattern, but it's tied to one domain, so it isn't evidence of a general cause direction.
- **Without ai_self, nothing beats chance,** in any text or space. The ranges over draws are wide (about ±10 points), so this subset is underpowered as well as negative.
- **Where this leaves the Petri thread (08 → 10):** the modest signal in 08 came from unbalanced data plus scenario/family siblings, and, for entity, from `ai_self`. With those controlled, mpnet embeddings of the target model's text don't separate CHIVE's cause tags beyond chance. This matches 06. The cause CHIVE identifies is a counterfactual mechanism, and it mostly isn't visible on the surface of the response.
- **Caveats:**
  - n=216 per draw has limited power for a small effect (09 showed the full 684 is needed for a +6-point effect).
  - CHIVE's tags are unvalidated LLM labels.
  - The domain mapping is a draft.
- **Next:** surface text seems exhausted. Two directions fit what CHIVE actually contains:
  - the counterfactual completions (baseline vs edited prompt, Idea B), which isolate what the cause changes;
  - an LLM rewrite or instruction-tuned embedder that represents *why* the model failed rather than what it said.
