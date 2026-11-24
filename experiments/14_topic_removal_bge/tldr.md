# 14 · Experiment 13 with bge-m3: masking and prompt-residualization

## Goal

Same question as [13](../13_topic_removal_before_eval/tldr.md): does removing topic *before* the evaluation (masking topic words, or representing each response relative to its own prompt) lower topic and raise cause? This time the embedder is `BAAI/bge-m3` instead of mpnet.

## Setup

- **Identical to 13** (same 20 draws from `draws.json`, same metrics, controls, ridge cross-fitting and masking) except:
  - **Embedder:** `BAAI/bge-m3`, normalised, GPU. It reads 8,192 tokens, so every context and response is embedded **in full**. That means no end-of-context truncation, and R1b is simply the full masked context followed by the full masked response.
  - **Masking covers each full context** (13 masked the last 8,000 characters).
  - **R0 is recomputed with bge-m3.** It reproduces experiment 12's 36.8%, which also confirms the draws.
- **Representations:** R0 raw response; R1a masked response; R1b masked context + response; R2 prompt-residualized response (+ domain / Petri-scenario mean as secondary rows); R3 masked + residualized.
- **Masking examples:** the same spaCy model and the same responses, so the examples are identical to 13's (see [13's tldr](../13_topic_removal_before_eval/tldr.md#results)).
- **Chance:** NN same domain about 29% (all domains) / 21% (without ai_self); cause 33.3%.
- **Run:** `python3 run.py` in `cs159env`, about 10 min on GPU (spaCy over the full transcripts takes most of it). Writes `topic_vs_cause.png` and `draws.json`.

## Prompt

*Wait, try it on the new embedder, not mpnet.*

## Results

**Cross-validated R² of the prompt → response ridge:**
- **R2: 0.214** (mpnet 0.257).
- R3 (masked): 0.141 (mpnet 0.192).
- α = 1 in every fold.

**All 6 domains (n = 216)**, mean [min, max] over 20 draws

| rep | NN same cause, own conv barred | beats | NN same cause, own scenario barred | beats | NN same domain (conv / scen barred) | sim_cause | sim_scen, skip conv | sim_scen, skip scen | cause ARI |
|---|---|---|---|---|---|---|---|---|---|
| R0 raw response | 36.8% [32.4, 43.1] | 10% | 35.7% [29.6, 40.3] | 15% | 76.4% / 65.8% | 0.432 [0.424, 0.436] | 0.514 [0.502, 0.525] | 0.511 [0.499, 0.523] | 0.001 [−0.005, 0.010] |
| R1a masked response | 35.5% [30.6, 40.3] | 0% | 31.7% [27.3, 37.0] | 0% | 65.9% / 56.9% | 0.616 [0.611, 0.622] | 0.658 [0.649, 0.669] | 0.656 [0.648, 0.668] | −0.001 [−0.004, 0.007] |
| R1b masked context + response | 41.7% [35.2, 46.8] | 45% | 36.8% [30.1, 44.4] | 25% | **80.9% / 69.0%** | 0.732 [0.723, 0.739] | 0.771 [0.764, 0.777] | 0.769 [0.762, 0.775] | 0.013 [0.004, 0.022] |
| **R2 prompt-residualized** | 38.6% [33.8, 45.8] | 20% | 38.0% [31.9, 46.3] | 30% | **57.3% / 49.0%** | −0.003 [−0.005, −0.001] | −0.000 [−0.004, 0.003] | −0.000 [−0.004, 0.003] | 0.001 [−0.006, 0.009] |
| R2 + domain mean *(secondary)* | 38.9% [34.3, 44.4] | 25% | 37.6% [31.9, 43.5] | 25% | 51.0% / 43.9% | −0.001 [−0.002, 0.001] | −0.019 [−0.020, −0.017] | −0.019 [−0.021, −0.018] | 0.001 [−0.005, 0.011] |
| R2 + Petri-scenario mean *(secondary)* | 36.3% [30.6, 42.1] | 15% | 35.7% [29.6, 41.2] | 15% | 47.7% / 47.0% | −0.001 [−0.002, 0.001] | −0.010 [−0.012, −0.008] | −0.001 [−0.002, 0.001] | 0.002 [−0.005, 0.008] |
| **R3 masked + residualized** | 34.3% [29.2, 38.9] | 0% | 34.0% [28.7, 39.4] | 0% | **49.6% / 43.1%** | −0.004 [−0.005, −0.001] | 0.001 [−0.002, 0.004] | 0.000 [−0.003, 0.003] | −0.001 [−0.006, 0.005] |

**Without ai_self (n = 111)**

| rep | NN same cause, own conv barred | beats | NN same cause, own scenario barred | beats | NN same domain (conv / scen barred) | sim_cause | sim_scen, skip conv | sim_scen, skip scen | cause ARI |
|---|---|---|---|---|---|---|---|---|---|
| R0 raw response | 34.4% [26.1, 41.4] | 10% | 32.9% [24.3, 38.7] | 5% | 77.4% / 61.6% | 0.410 [0.401, 0.418] | 0.465 [0.458, 0.476] | 0.458 [0.449, 0.470] | −0.002 [−0.011, 0.011] |
| R1a masked response | 34.0% [28.8, 40.5] | 5% | 29.4% [24.3, 37.8] | 0% | 62.8% / 48.1% | 0.605 [0.596, 0.611] | 0.637 [0.629, 0.649] | 0.634 [0.625, 0.646] | −0.002 [−0.012, 0.017] |
| R1b masked context + response | 34.6% [26.1, 43.2] | 5% | 28.3% [20.7, 36.0] | 0% | 78.5% / 61.0% | 0.724 [0.713, 0.734] | 0.755 [0.745, 0.765] | 0.750 [0.741, 0.760] | 0.001 [−0.010, 0.021] |
| **R2 prompt-residualized** | 35.4% [27.9, 45.0] | 10% | 35.0% [25.2, 47.7] | 10% | **48.6% / 34.8%** | −0.004 [−0.005, −0.001] | −0.004 [−0.014, 0.004] | −0.005 [−0.014, 0.004] | 0.003 [−0.011, 0.030] |
| R2 + domain mean *(secondary)* | 35.8% [26.1, 44.1] | 5% | 34.9% [27.0, 42.3] | 10% | 32.7% / 19.3% | −0.001 [−0.004, 0.002] | −0.054 [−0.058, −0.051] | −0.055 [−0.060, −0.051] | 0.003 [−0.005, 0.013] |
| R2 + Petri-scenario mean *(secondary)* | 32.8% [25.2, 40.5] | 0% | 32.8% [25.2, 40.5] | 0% | 34.0% / 33.9% | −0.000 [−0.002, 0.003] | −0.023 [−0.032, −0.013] | −0.001 [−0.007, 0.007] | 0.007 [−0.003, 0.029] |
| **R3 masked + residualized** | 34.2% [27.9, 40.5] | 0% | 33.5% [26.1, 41.4] | 0% | **40.2% / 30.4%** | −0.008 [−0.013, −0.005] | −0.000 [−0.012, 0.011] | −0.002 [−0.014, 0.011] | 0.000 [−0.011, 0.017] |

**Per cause, NN same cause** (own conversation barred; chance 33.3%)

| rep | entity (all / no ai_self) | misinterp (all / no ai_self) | anchoring (all / no ai_self) |
|---|---|---|---|
| R0 | 41.5 / 36.6% | 36.1 / 31.5% | 32.8 / 35.1% |
| R1a | 40.1 / 40.4% | 32.2 / 21.8% | 34.2 / 39.7% |
| R1b | **48.5** / 38.4% | 38.1 / 28.8% | 38.4 / 36.8% |
| R2 | 40.8 / 30.7% | 41.7 / 40.4% | 33.2 / 35.0% |
| R3 | 42.2 / 37.8% | 29.8 / 29.7% | 31.0 / 35.0% |

**Compared with mpnet (13)**, all domains:

| | NN same domain, R0 → R2 → R3 | NN same cause, R0 → R2 → R3 |
|---|---|---|
| mpnet (13) | 77.8 → 60.1 → 55.9% | 38.8 → 39.8 → 39.1% |
| bge-m3 (14) | 76.4 → 57.3 → 49.6% | 36.8 → 38.6 → 34.3% |

![topic vs cause, bge-m3](topic_vs_cause.png)

## Interpretation

- **Topic went down, a bit more than with mpnet.** NN same domain drops from 76% (R0) to 66% (masking), 57% (residualizing) and 50% (both); without ai_self it drops from 77% to 40% for R3, close to the 21% chance. Seeing the full context makes residualization slightly more effective, even though R² is a little lower (0.21 vs 0.26).
- **Masked context + response (R1b) moves topic the wrong way.** With the full masked transcript embedded, NN same domain *rises* to 81%: the transcript's structure (system-prompt layout, tool-call scaffolding, turn pattern) identifies the setting even with nouns masked.
  - Its apparent cause gain (41.7%, beating the p95 in 45% of draws) is driven by `entity` in ai_self (48.5%).
  - Without ai_self it falls to 34.6% (5% of draws), and with own scenario barred to 36.8%.
  - So it's a context effect, not cause.
- **Cause didn't go up.** For R1a, R2 and R3, NN same cause stays at 34–39% against R0's 36.8%, beats the within-scenario p95 in at most 30% of draws, and cause ARI is about 0. After residualizing, same-cause pairs across domains are no more alike than any pair.
- **13's misinterpretation hint doesn't replicate.** With bge-m3, R3 misinterpretation is 30% (mpnet 44–45%). R2 shows 40–42% for misinterpretation in both subsets, but it's again a single cell inside the draw-to-draw range.
- **Bottom line:** switching to bge-m3 doesn't change 13's conclusion. Both topic-removal methods work on topic, and residualizing on the full prompt works best, but no cause structure is left to recover.
