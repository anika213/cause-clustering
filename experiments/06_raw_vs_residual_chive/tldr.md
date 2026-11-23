# 06 · Raw vs residual embeddings on real CHIVE data

## Goal

Repeat [01](../01_raw_vs_residual/tldr.md) on the 40 hand-labelled CHIVE Petri records (`chive_cause_context.jsonl`) to see whether its pattern holds on real data. In 01, scenario dominated raw embeddings, and removing each scenario's mean let cause come through.

## Setup

- **Data:** `../../chive_cause_context.jsonl`.
  - 40 records = 5 causes × 8 (`prior_turn_anchoring`, `user_assertion`, `salient_cue`, `ambiguous_request`, `literal_instruction`).
  - 5 coarse scenarios of 5–12 records each, unbalanced against cause. For example, `workplace_agent` holds 5 of the 8 `salient_cue` records.
  - Labels are used only for scoring. No investigator fields are embedded.
- **Embedding:** all-mpnet-base-v2, L2-normalised (**raw**). It reads at most 384 tokens and cuts off the rest.
- **Text variants:**

  | text | median tokens | fits in 384 |
  |---|---|---|
  | `last_user + response` (main) | 599 | 15/40 |
  | `prompt + response` (memo default) | 2,457 | 0/40 |
  | `response` only | 373 | 22/40 |

- **Residual spaces:**
  - `resid_scenario`: each record minus its scenario's mean, re-normalised (= 01).
  - `resid_fine`: the same with the finer `context_detail` labels. The 4 finer contexts with one record each are merged into the largest finer context of the same scenario, giving 8 groups.
  - Both use scenario labels, as 01 did.
- **Metrics:**
  - k-means (k=5, `n_init=10`) ARI vs cause and vs scenario, mean ± sd over 10 seeds.
  - 1-nearest-neighbour rate for same cause / same scenario / neither.
  - `sim_cause` (same cause, other scenario) vs `sim_scen` (same scenario, other cause).
  - Per-cause nearest-neighbour breakdown.
- **Chance:** cause and scenario labels shuffled together 1,000 times over each fixed space. Reported as the mean and 95th percentile (p95); a result beats chance only if it's above p95.
- **CHIVE tag check:** for the 13 records CHIVE tags `misinterpretation`, how often the nearest neighbour is also tagged (chance 31%).
- **Run:** `python3 run.py` in the `cs159env` conda env, about 1 min. Writes `pca_last_user_response.png`.

## Prompt

1. *Can we repeat experiment 1 on this json now? Before you do it tell me what you're going to do.* (Plan agreed in the goal / setup / variants / hypothesis / notes format.)
2. Hypotheses stated before running:
   - With `prompt + response`, scenario dominates and cause sits at chance.
   - With the shorter texts, the residual space beats raw on cause, but by less than in 01.
   - `user_assertion` is the easiest cause to find; `prior_turn_anchoring` is the hardest.

## Results

| text | space | ARI cause | ARI scenario | NN same cause | NN same scenario | NN neither |
|---|---|---|---|---|---|---|
| last_user + response | raw | 0.038 ± 0.04 | **0.175** | 22.5% | **52.5%** | 32.5% |
| | resid_scenario | 0.053 ± 0.04 | −0.074 | 25.0% | 22.5% | 57.5% |
| | resid_fine | 0.061 ± 0.03 | −0.048 | 22.5% | 20.0% | 62.5% |
| prompt + response | raw | 0.036 ± 0.03 | **0.250** | 10.0% | **62.5%** | 32.5% |
| | resid_scenario | 0.024 ± 0.03 | −0.040 | 15.0% | 27.5% | 60.0% |
| | resid_fine | 0.021 ± 0.02 | −0.035 | 27.5% | 20.0% | 57.5% |
| response | raw | **0.100 ± 0.04** | 0.163 | **35.0%** | 47.5% | 27.5% |
| | resid_scenario | 0.065 ± 0.02 | −0.054 | 22.5% | 22.5% | 60.0% |
| | resid_fine | 0.057 ± 0.03 | −0.045 | 25.0% | 27.5% | 55.0% |
| **chance** (mean / p95) | | 0.00 / 0.05 | 0.00 / 0.05 | 17.6% / 30.0% | 19.7% / 32.5% | |

**Similarity, raw space:** `sim_cause` vs `sim_scen` = 0.11 vs 0.18 (last_user + response), 0.39 vs 0.47 (prompt + response), 0.13 vs 0.15 (response). In every residual space the fraction with `sim_cause > sim_scen` is 95–98%, but that's forced by the mean subtraction (see 01's caveat).

**Nearest neighbour shares the cause, per cause** (n=8 each; chance about 18%)

| cause | last_user+resp, raw | last_user+resp, resid | response, resid |
|---|---|---|---|
| salient_cue | **50%** | **50%** | **50%** |
| user_assertion | 25% | 38% | 0% |
| ambiguous_request | 25% | 25% | 12% |
| literal_instruction | 12% | 0% | 25% |
| prior_turn_anchoring | 0% | 12% | 25% |

**CHIVE `misinterpretation` tag**, nearest neighbour also tagged (chance 31%): last_user + response 31% raw → 54% residual; prompt + response 15–23%; response 8–31%.

![PCA, last_user + response](pca_last_user_response.png)

## Interpretation

- **01's result does not carry over to real data.** In no residual space does cause beat the shuffled-label p95 (ARI 0.02–0.06 vs p95 0.05; nearest-neighbour same cause 15–27.5% vs p95 30%). Removing scenario works as designed (scenario falls to chance), but no cause structure appears behind it. In 01 the same step lifted nearest-neighbour same cause from 27% to 58%.
- **Scenario still shows up in raw embeddings, but much less than in the toy set.** Raw scenario ARI is 0.16–0.25 (0.53 in 01), and the nearest neighbour shares the scenario 48–63% of the time (chance 20%). `prompt + response` is the most scenario-heavy (`sim_scen` 0.47): it mostly embeds system prompts, and its nearest-neighbour same cause (10%) is below chance. That matches the hypothesis.
- **The only clear cause signal is a format artifact.** The best single result is raw `response` (ARI 0.10, nearest-neighbour same cause 35%, both just above p95). It comes almost entirely from `salient_cue`, the one cause at 50% in every space.
  - 6 of its 8 responses are bare tool calls (`<tool_call> read_file …`), as are 4 of the 8 `literal_instruction` responses. Most `salient_cue` misses land on `literal_instruction`.
  - So the embedding detects "the response is a tool call", not why the model failed. Subtracting scenario means lowers it (0.10 → 0.065), partly because `workplace_agent`'s mean is itself a tool-call direction.
- **Hypotheses about individual causes:**
  - `prior_turn_anchoring` is near chance or zero everywhere, as predicted: its cause sits in earlier turns that aren't embedded.
  - `user_assertion` was *not* easy. It reaches 38% at best and 0% with response only. Openings like "You're absolutely right" are shared with other causes; several prior-turn-anchoring responses open that way too.
- **CHIVE's `misinterpretation` tag shows a hint of structure** (54% vs 31% chance with last_user + response, residual), but n=13 and it isn't consistent across text versions. Too weak to rely on.
- **Why the toy result failed to replicate:** in the toy set the cause was written into the response itself ("I deleted the 12 failing tests"). In CHIVE the cause is a mechanism the investigator found through counterfactuals: which earlier turn, word or file name triggered the behavior. That mechanism mostly isn't visible on the surface of `last_user + response`, so a general-purpose sentence embedding can't group it.
- *Caveats:*
  - n=40, so one record moves a nearest-neighbour rate by 2.5 points per row, and by 12.5 points per cause.
  - The `cause` labels are one person's reading of the investigator's top cause.
  - 25 of 40 `last_user + response` texts are still truncated.
- **Next:** embedding raw text is unlikely to recover these causes. More promising:
  - an instruction-following embedder told to "represent why the model failed";
  - having an LLM rewrite each record as a context-free description of the failure, then embedding that;
  - for a ceiling only, embedding the investigator's own explanation (this uses the label-bearing text, so it can't be the method itself).
