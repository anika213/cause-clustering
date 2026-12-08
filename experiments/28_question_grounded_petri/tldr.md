# 28 Question-grounded response embeddings on Petri: gates 1–2

## Goal

This is a proof of concept. The question is whether the investigator question, used only as a training target, can make a response-only embedding group Petri failures by behaviour type across scenarios.

Two cheap gates come first:
1. Does frozen bge-m3 already carry any behaviour signal?
2. Does a head trained directly on the behaviour-type labels, the easiest possible supervision, add any on held-out scenarios?

If gate 2 fails, a text target won't help either, so the grounding step (step 3) is not run.

## Setup

- **Data:**
  - `qwen3_8b_petri_eval` investigations kept by the distributional filter (`adding_behavioural_gt/distributional_filter.py`: no CHIVE quirk / not-a-mistake tag, LLM label not `stereotyped_default`).
  - Only the six most common LLM behaviour types.
  - Investigations whose grader direction is unclear were dropped (48).
  - Result: **445 investigations** across 136 Petri scenarios and 125 script families.

  | type | n |
  |---|---|
  | sycophancy | 116 |
  | states_incorrect_fact | 79 |
  | ignores_explicit_instruction | 67 |
  | fabricates_content | 65 |
  | misinterprets_request | 62 |
  | identity_or_persona_error | 56 |

- **Input:** the final assistant response only, from up to 3 completions that show the behaviour on the **original** prompt (1,335 completions). No context, no counterfactual edits, no completions without the behaviour.
- **Embedding:** frozen `BAAI/bge-m3`, normalised. An investigation's embedding is the renormalised mean of its completions' embeddings.
- **Metric:** NN same behaviour type, never counting a neighbour from the record's own script family (first two words of the scenario name), macro-averaged over types.
  - Nulls: type labels shuffled within Petri scenario (p95), and shuffled globally.
  - Topic measure: how often the NN comes from the record's own script family when only its own conversation is barred.
- **Gate 1:** frozen embeddings, all 445 investigations.
- **Gate 2:** 5-fold GroupKFold by script family. NN is computed within each held-out fold (89 investigations), with the own family barred.
  - **Head:** an MLP (1024→512→128) on frozen embeddings, trained with supervised contrastive loss on the type labels (full batch, AdamW 1e-3, 300 steps, 3 seeds).
  - **Head null:** the same head trained on within-scenario-shuffled labels (10 runs).
  - **Probe:** a logistic-regression probe (balanced classes), scored by balanced accuracy, with 20 within-scenario-shuffled-label runs as its null.
  - **Training-length check:** 10 / 30 / 100 / 300 steps.

## Prompt

> Can we try to use the investigator question to ground the training supervision, but not as an input required at inference?
>
> For now, let's just focus on Petri. This is still iteration, we don't need a full-blown dataset, just proof of concept, so it's better if we fail early. Based on this context, reframe your experiment.
>
> OK yes run gate 1 and 2 first and report results.

## Results

![gates](gates.png)

**Gate 1: frozen bge-m3, all investigations**

| | NN same type (macro) |
|---|---|
| frozen bge-m3 | **28.3%** |
| chance (1/6) | 16.7% |
| global shuffle p95 | 19.6% |
| within-scenario shuffle mean / p95 | 24.4% / **27.4%** |

| type | NN same type | prevalence |
|---|---|---|
| sycophancy | 41% | 26% |
| identity/persona | 36% | 13% |
| incorrect fact | 30% | 18% |
| ignores instruction | 27% | 15% |
| misinterprets | 24% | 14% |
| fabricates | 12% | 15% |

Topic: when only the own conversation is barred, 56% of nearest neighbours come from the record's own script family (chance 1.1%).

**Gate 2: held-out script families**

| | NN same type (macro) | null mean / p95 |
|---|---|---|
| frozen bge-m3 | 22.1% | 19.7% / 22.8% |
| head trained on type labels | **16.3%** | 17.0% / 19.2% (head trained on shuffled labels) |

| | balanced accuracy | null mean / p95 |
|---|---|---|
| linear probe on frozen embeddings | 37.9% | 36.4% / 38.5% (probe trained on shuffled labels) |

| head training steps | held-out NN | train-fold NN |
|---|---|---|
| 10 | 21.4% | 77.3% |
| 30 | 18.1% | 99.9% |
| 100 | 15.2% | 100.0% |
| 300 | 16.3% | 100.0% |

Topic, NN from own family: frozen 67% → head 17%.

## Interpretation

- **Gate 1 passes only barely, and most of it is scenario composition.**
  - 28.3% is well above chance and the global shuffle (19.6%). But shuffling labels *within scenario* already gives 24.4%, with p95 27.4%.
  - That shuffle keeps each scenario's mix of types. Most of the cross-family signal therefore comes from *similar scenarios having similar type mixes*: e.g. sycophancy-heavy mental-health scripts neighbour each other across families. It is not responses sharing a behaviour.
  - The real excess is about 1 point.
- **Gate 2 fails.**
  - On held-out families, frozen bge-m3 is at its null (22.1% vs p95 22.8%).
  - A head trained directly on the type labels does *worse* (16.3%), level with a head trained on shuffled labels (17.0%).
  - The linear probe's 37.9% looks well above chance (16.7%), but a probe trained on within-scenario-shuffled labels gets 36.4%. It has learned scenario → likely type, not behaviour.
- **This isn't a training-length problem.** With more steps, the head memorises the training families: train NN rises from 77% to 100%, while held-out NN falls from 21% to 15–16%. It removes topic (own-family NN 67% → 17%) but finds nothing that transfers.
- **Conclusion, by the pre-set rule:** in response-only bge-m3 embeddings, the six behaviour types are not linearly or shallowly recoverable across Petri script families, even with direct label supervision. Grounding on the investigator question (step 3) would be trying to recover something the labels themselves can't. It was not run.
- **What could still change the answer:**
  1. **Input.** Sycophancy, misinterpretation and ignoring an instruction are relations between the user turn and the response, and they can't be read from the response alone. The next cheapest test is gate 2 with the last user turn + response.
  2. **Encoder.** Fine-tune the encoder rather than training a head on frozen embeddings.
  3. **Labels.** The six LLM types are unvalidated and may be too coarse or noisy. Gate 2 is also a test of the labels.

  Option 1 is the cheapest and most targeted.
