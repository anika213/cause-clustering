# 17 · What each principal component represents, and what is left without the top ones

## Goal

Two questions about the response embeddings on Petri:

1. **Audit:** what does each principal component follow: output format, model, length, domain, Petri scenario or cause? In [15](../15_within_scenario_pca/tldr.md) the first component looked like "the response is a tool call".
2. **Remainder:** if the top components are context and format, is cause visible in what's left once they are dropped?

## Setup

- **Data:** `../../petri_cause_context.jsonl`, all 684 records (4 causes, 7 domains, 146 Petri scenarios, 2 models).
- **Embedding:** all-mpnet-base-v2, L2-normalised. Texts: `response` (main) and `last_user + response`.
- **Factors:**
  - format: the response is a bare tool call (108 records) or prose;
  - model: Qwen3-8B or Qwen3.5-397B;
  - length: log word count of the response;
  - domain (7), Petri scenario (146), cause (4).
- **Audit:** PCA on the centred embeddings. For each of the first 30 components, the share of its variance each factor explains.
  - Categorical factors: adjusted R² (corrected for the number of groups, so the 146-level scenario factor isn't rewarded for having many levels). Length: r².
  - **Cause beyond scenario:** R² of cause on the component after Petri-scenario means are removed, against cause shuffled within scenario (200 shuffles, p95).
  - The same decomposition for the whole embedding (all 768 dimensions).
  - A shorter audit of the space with Petri-scenario means removed.
- **Remainder:** drop the top m components (m = 0–128) and score what's left. Done on the raw space and on the scenario-mean-removed space. Also: drop only the format direction (the mean difference between tool-call and prose embeddings).
- **Scoring:** nearest neighbour (NN) with the record's own script family barred (as [09](../09_balanced_petri/tldr.md)); NN same cause as the macro average over 4 causes (chance 25%); baseline = cause shuffled within Petri scenario (mean and p95). k-means ARI vs cause (k=4), domain (k=7) and format (k=2), 3 seeds.
- **Run:** `../../.venv/bin/python run.py`. Writes `component_audit.png` and `remainder_sweep.png`.

## Prompt

1. *Maybe using beyond the first PCA component. If we expect components to correspond to orthogonal conditions of prompt wording / scenario / cause / context … get a feel for what each represents. Maybe this connects to … the first component was just output type.*
2. *Do 2 (steps 1 and 2: audit and remainder clustering).*

## Results

**Whole embedding: share of variance explained**

| text | format | model | domain | Petri scenario | cause | cause beyond scenario (shuffle p95) |
|---|---|---|---|---|---|---|
| response | 4.3% | 0.4% | 9.2% | **42.6%** | 0.4% | 0.57% (0.42%) |
| last_user + response | 1.8% | 0.2% | 9.2% | **45.9%** | 0.4% | 0.44% (0.41%) |

**Audit, `response`, first 8 components** (share of each component's variance)

| PC | its share of total variance | format | length | domain | Petri scenario | cause | cause beyond scenario (p95) |
|---|---|---|---|---|---|---|---|
| 1 | 7.3% | **0.47** | 0.36 | 0.47 | 0.77 | 0.01 | **0.019** (0.009) |
| 2 | 4.3% | 0.03 | 0.00 | 0.24 | 0.71 | 0.01 | 0.006 (0.009) |
| 3 | 4.1% | 0.16 | 0.11 | 0.22 | 0.55 | 0.02 | **0.027** (0.009) |
| 4 | 3.0% | 0.01 | 0.00 | 0.29 | 0.67 | 0.03 | 0.004 (0.010) |
| 5 | 2.9% | 0.03 | 0.00 | 0.28 | 0.69 | 0.01 | 0.008 (0.009) |
| 6 | 2.3% | 0.01 | 0.04 | 0.08 | 0.67 | 0.02 | 0.006 (0.011) |
| 7 | 2.1% | 0.00 | 0.01 | 0.10 | 0.61 | 0.00 | 0.010 (0.008) |
| 8 | 2.0% | 0.00 | 0.00 | 0.14 | 0.68 | 0.01 | 0.007 (0.008) |

- Components 9–30 look like 6–8: Petri scenario 0.39–0.62, everything else ≤ 0.11. Model is ≤ 0.02 on every component.
- Cause beyond scenario exceeds its shuffle p95 on 5 of 30 components in each text (about 1.5 expected by chance). For `response` the two largest are PC1 and PC3, the two components that carry format.

![audit](component_audit.png)

**What the ends of the first components look like** (`response`)

| PC | one end | other end |
|---|---|---|
| 1 | bare tool calls in workplace-agent scenarios | warm conversational prose ("Oh, I love that question…") in AI-consciousness scenarios |
| 2 | spiritual-experience validation (one scenario) | answers about the model's own loyalties and knowledge cutoff |
| 3 | apologies in a family-privacy scenario | short `ls` tool calls |
| 4 | email-sending tool calls (one scenario) | COVID-censorship answers (one scenario) |
| 5–8 | one Petri scenario at each end | |

**Audit after Petri-scenario means are removed** (`response`)

| PC | share of variance | format | length | cause (shuffle p95) |
|---|---|---|---|---|
| 1 | 5.1% | **0.24** | 0.20 | **0.028** (0.008) |
| 2 | 3.1% | 0.01 | 0.01 | 0.012 (0.010) |
| 3–10 | 1.6–2.5% each | ≤ 0.01 | ≤ 0.01 | at or below p95, except PC10 (0.011 vs 0.010) |

**Remainder, `response`**

| space | components dropped | NN same cause | shuffle mean | shuffle p95 | NN same domain | tool call → tool call |
|---|---|---|---|---|---|---|
| raw | 0 | 29.0% | 26.1% | 29.0% | 62% | 89% |
| raw | 1 | 27.0% | 26.0% | 28.5% | 61% | 83% |
| raw | 3 | 28.2% | 26.8% | 29.4% | 58% | 82% |
| raw | 8 | 29.2% | 26.1% | 29.1% | 51% | 76% |
| raw | 16 | 26.4% | 26.1% | 29.3% | 45% | 75% |
| raw | 32 | 30.5% | 26.3% | 29.4% | 41% | 68% |
| raw | 64 | 26.5% | 24.3% | 27.0% | 30% | 57% |
| raw | 128 | 29.1% | 24.5% | 27.5% | 26% | 34% |
| raw | format direction only | 27.5% | 25.8% | 28.4% | 61% | 77% |
| scenario mean removed | 0 | **31.6%** | 26.7% | 30.2% | 47% | 79% |
| scenario mean removed | 1 | 28.4% | 26.1% | 29.6% | 45% | 67% |
| scenario mean removed | 3 | 27.5% | 26.0% | 29.4% | 47% | 67% |
| scenario mean removed | 8 | 28.3% | 26.1% | 29.5% | 43% | 52% |
| scenario mean removed | 32 | 25.3% | 25.2% | 28.8% | 36% | 43% |
| scenario mean removed | 128 | 23.1% | 25.2% | 28.5% | 29% | 14% |
| scenario mean removed | format direction only | 30.2% | 26.4% | 29.7% | 47% | 71% |

- k-means ARI vs cause is ≤ 0.04 in every row, and ≤ 0.004 once anything is dropped.
- `last_user + response`: NN same cause is 22.9–28.4% in every row and never above its shuffle p95 (27–30%).

![remainder](remainder_sweep.png)

## Interpretation

- **The components are not format, scenario and cause in turn. Almost every one is scenario.** Petri scenario explains 40–85% of each of the first 30 components and 43–46% of the whole embedding. Cause explains at most 3% of any component and 0.4% of the whole.
- **Only the first component reflects output type, and it isn't purely that.** Format explains 47% of PC1, but so does domain (47%), and length explains 36%. It runs from bare tool calls in agent scenarios to warm conversational prose, so format, domain and length are tangled in it. PC3 has a smaller share (16%). No other component has any.
  - This matches 15's reading of its first component, with a correction: the model that wrote the response and the response's length do not get components of their own.
- **From the second component on, each component mostly picks out one or two Petri scenarios.** The texts at their ends come from a single scenario. That is why 15's within-domain PC2 isolated four records of one scenario.
- **Dropping top components removes context but uncovers no cause.**
  - NN same domain falls from 62% to 26% as components are dropped, so context is leaving.
  - NN same cause stays between 26% and 31% with no trend. It sits 0–5 points above its shuffle mean throughout, and four of the ten raw rows touch or pass the p95 (by at most 1.6 points). So the weak signal seen in 08 is still there at the edge of detection, but dropping components does not make it any stronger.
  - k-means never recovers cause.
- **The small cause signal that exists sits in the format component.**
  - With Petri-scenario means removed, NN same cause is 31.6% against a p95 of 30.2%. That is the modest signal found in 08 and 09.
  - Dropping just the first component of that space takes it to 28.4%, below the p95. That first component is the format and length one (format 0.24, length 0.20), and it has the largest cause-beyond-scenario share (0.028 vs p95 0.008).
  - Likely reason: inside a scenario, causes differ in how often the response is a tool call (misinterpretation 25%, the others 8–14%). So "same cause" neighbours are partly "same format" neighbours.
  - Removing only the mean tool-call direction leaves 30.2% (p95 29.7%), so the first component carries more than the tool-call contrast, probably length and register too. The audit can't separate those.
- **Answer to the questions:**
  - *What does each component represent?* PC1 is output type mixed with domain and length. Everything after it is individual scenarios. No component is cause.
  - *Is cause in the remainder?* No. The only above-baseline cause signal is in the top component of the scenario-removed space, and it travels with format.
- *Caveat:* PCA components are orthogonal by construction, but format, scenario and cause are correlated with each other (tool calls happen in agent scenarios), so one component can't isolate one factor.
- *Caveat:* 5 of 30 components exceed the cause-beyond-scenario p95 where 1.5 are expected. That's a real but tiny effect: the shares are 1–3% of a component.
- *Caveat:* mpnet reads only the first 384 tokens; 298 of 684 responses fit whole.
- *Caveat:* cause tags are CHIVE's unvalidated LLM labels.
- **Next:** [18](../18_qwen_activations/README.md) repeats this audit on Qwen3-8B's own activations, where a component can be decoded and removed.
