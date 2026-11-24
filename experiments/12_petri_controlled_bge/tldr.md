# 12 · Experiment 10 with bge-m3 (no truncation)

## Goal

Rerun [10](../10_balanced_petri_controlled/tldr.md) with `BAAI/bge-m3`, to check whether its null result came from mpnet's truncation. 10 is the balanced, model-matched Petri setup with conversation and scenario overlap controlled.

## Setup

- **Identical to 10** except the embedding (`BAAI/bge-m3`, normalised, GPU; every text read in full).
- **Design:** 3 causes × 6 domains, model mix matched within domain, 216 records per draw (111 without ai_self), 20 draws.
- **Controls:** NN and similarities skip same-conversation pairs, and separately same-Petri-scenario pairs. Baseline: within-scenario shuffle p95. Results as mean [min, max] over draws.
- **Run:** `python3 run.py` in `cs159env`, about 5 min. Writes `nn_cause_controlled.png`.

## Prompt

*Rerun 08 and 10 with the new embedding model.*

## Results

**NN same cause, all 6 domains (n = 216)**, chance 33.3%. "Beats" = share of draws above the within-scenario p95; mpnet (10) mean for comparison.

| text | space | own conversation barred | within p95 | beats | mpnet (10) | own Petri scenario barred | within p95 | beats |
|---|---|---|---|---|---|---|---|---|
| last_user + response | raw | 38.8% [32.4, 44.0] | 40.9% | 20% | 36.5% | 36.4% [32.4, 42.1] | 39.2% | 5% |
| | resid_domain | 40.3% [34.3, 47.7] | 41.4% | 20% | 37.9% | 38.4% [33.3, 45.8] | 39.1% | 30% |
| | resid_raw_scenario | 38.1% [34.3, 44.0] | 40.1% | 35% | 36.1% | 37.6% [33.3, 43.1] | 40.0% | 25% |
| prompt + response | raw | 39.8% [35.2, 44.0] | 41.5% | 15% | 33.7% | 34.4% [31.0, 39.4] | 38.1% | 5% |
| | resid_domain | 39.8% [34.3, 46.3] | 42.0% | 10% | 35.4% | 35.3% [30.6, 40.3] | 38.5% | 10% |
| | resid_raw_scenario | 37.3% [31.9, 44.0] | 40.6% | 10% | 34.1% | 36.7% [31.0, 44.4] | 39.9% | 10% |
| response | raw | 36.8% [32.4, 43.1] | 40.1% | 5% | 38.8% | 35.7% [29.6, 40.3] | 38.9% | 10% |
| | resid_domain | 38.9% [32.4, 45.4] | 40.3% | 35% | 39.4% | 34.7% [29.6, 39.4] | 37.4% | 15% |
| | resid_raw_scenario | 36.2% [30.6, 43.1] | 39.8% | 15% | 37.5% | 35.2% [29.6, 42.6] | 39.1% | 5% |

**Without ai_self (n = 111):** NN same cause 31–38% in every text and space, below the within-scenario p95 (36–42%). At most 15% of draws beat it.

**Per cause, `response`** (chance 33.3%)

| space | NN barred from | entity (all / no ai_self) | misinterp (all / no ai_self) | anchoring (all / no ai_self) |
|---|---|---|---|---|
| raw | conversation | 41.5% / 36.6% | 36.1% / 31.5% | 32.8% / 35.1% |
| resid_domain | conversation | **46.5%** / 33.8% | 37.2% / 36.8% | 32.8% / 32.7% |
| resid_raw_scenario | Petri scenario | 35.7% / 27.7% | 38.5% / 38.5% | 31.2% / 32.4% |

**Similarity and clustering (`response`):**
- k-means ARI cause ≤ 0.004.
- Raw `sim_cause` 0.432 vs `sim_scen` 0.514 (0.511 when same-scenario pairs are skipped).
- After removing means, `sim_cause` is −0.001 to 0.000.

![NN same cause, controlled, bge-m3](nn_cause_controlled.png)

## Interpretation

- **The null result of 10 holds with bge-m3.** With domain, cause and model balanced and overlap controlled, no text or space beats the within-scenario p95 on average (at most 35% of draws, consistent with noise). k-means doesn't recover cause, and same-cause pairs across domains are no more alike than other pairs.
- **Seeing the full transcript doesn't rescue it at this sample size.** `prompt + response` moves up a few points against mpnet (for example 39.8% vs 33.7% raw), but its within-scenario baseline rises just as much. The small full-transcript effect in 11 needs all 684 records to show.
- **Entity is again tied to ai_self** (46.5% → 33.8% without it). `misinterpretation` sits at about 37–38% in both subsets but within the draw-to-draw range (24–53%), so it's suggestive at best.
- **Context remains much stronger than cause** (raw `sim_scen` exceeds `sim_cause` in every draw; NN same domain 76–86%).
- **Conclusion of the 08–12 Petri thread:** with either embedder, and with or without truncation, CHIVE's cause tags aren't recoverable from general-purpose text embeddings of Petri transcripts once context is properly controlled. The remaining options change *what* is embedded rather than *how*:
  - counterfactual completion pairs (Idea B);
  - an LLM description of why the model failed;
  - an instruction-conditioned embedder.
