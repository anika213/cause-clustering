# 18 · Qwen3-8B's own activations: audit and clustering

## Goal

Repeat the component audit of [17](../17_component_audit/tldr.md) on the internal activations of Qwen3-8B, the model that produced the transcripts, in place of an outside sentence embedder. Is cause more visible inside the model than in the text of its response? And which components are worth decoding and removing in [19](../19_qwen_decode_components/tldr.md) and [20](../20_qwen_ablate_components/tldr.md)?

The plan for 18–20 is in [README.md](README.md).

## Setup

- **Model:** `Qwen/Qwen3-8B` (36 layers, width 4,096), half precision, on the Mac's GPU.
- **Records:** the 458 Petri findings from Qwen3-8B (274 over-anchoring, 102 misinterpretation, 60 entity/register, 22 statistical artifact; 96 tool-call responses; 139 Petri scenarios).
- **Input:** each record's `prompt` split back into chat turns and rendered with Qwen's chat template (thinking off), followed by the recorded response. No prompt needed cutting (median 1,849 tokens, longest 4,047).
- **Activations:** the residual stream at layers 4, 8, …, 36, at two places:
  - `last_prompt`: the last token before the answer starts;
  - `response_mean`: the average over the answer's tokens (first 512).
- **Analysis**, for every layer and place, as in 17:
  - share of the whole activation variance explained by format, domain, Petri scenario and cause (adjusted R²);
  - cause beyond scenario: R² of cause after Petri-scenario means are removed, against cause shuffled within scenario (50 shuffles, p95);
  - nearest neighbour (cosine on centred activations, own script family barred): same cause (macro over 4 causes, chance 25%) against the within-scenario shuffle (200 shuffles), same domain, and how often a tool-call record's neighbour is a tool call. Raw and with Petri-scenario means removed.
- **Reference:** mpnet embeddings of the same 458 records.
- **Component audit** at layers 16 and 32 (`last_prompt`), fixed in advance as the two depths decoded in 19 and 20. Adds prompt length (log tokens) as a factor.
- **Run:** `../../.venv/bin/python extract.py` (about 90 min; saves `cache/acts.npz`, not committed), then `../../.venv/bin/python run.py`. Writes `by_layer.png`, `component_audit.png`, `pca_activations.png`.

## Prompt

*If we expect components to correspond to orthogonal conditions of prompt wording / scenario / cause / context, maybe we can zero out different PCA components, unembed, and see what changes to get a feel for what each represents. … Do 3, doing it inside Qwen's open weights. Write up the steps as a readme first and then execute each step to create new experiments.*

## Results

**Step 0: the rebuilt prompts match what the model saw**

| check | result |
|---|---|
| perplexity of the recorded response under Qwen3-8B | 1.5 |
| recorded response vs another record's same-format response after the same prompt (60 records) | log-prob per token −0.37 vs −2.36; the true one wins in 100% |
| P(first token = `<tool_call>`) | 0.93 on tool-call records, 0.02 on prose records |
| model's top first token = the recorded first token | 78% |

**Share of variance explained, and nearest neighbours** (selected layers; `*` = above its shuffle p95)

| representation | format | domain | Petri scenario | cause | cause beyond scenario (p95) | NN same cause, raw (p95) | NN same cause, scenario removed (p95) | tool call → tool call |
|---|---|---|---|---|---|---|---|---|
| last_prompt, layer 8 | 16.5% | 26.9% | 72.6% | 2.8% | 2.35%* (1.27%) | 32.2% (32.2%) | 27.8% (32.5%) | 70% |
| last_prompt, layer 16 | 16.4% | 26.8% | 71.9% | 2.2% | 1.99%* (1.05%) | 30.4% (32.0%) | 27.0% (31.2%) | 70% |
| last_prompt, layer 24 | 14.4% | 21.6% | 63.4% | 1.3% | 1.24%* (0.80%) | 31.9%* (30.5%) | 33.3%* (30.2%) | 89% |
| last_prompt, layer 32 | 13.7% | 18.4% | 61.7% | 1.1% | 1.14%* (0.77%) | 28.6% (29.0%) | 28.2% (29.2%) | 96% |
| last_prompt, layer 36 | 28.0% | 23.7% | 68.1% | 1.3% | 1.20%* (0.81%) | 29.3% (31.2%) | 27.0% (29.5%) | 98% |
| response_mean, layer 16 | 12.7% | 16.2% | 55.9% | 0.9% | 1.27%* (0.80%) | 28.8% (30.2%) | 26.7% (30.9%) | 94% |
| response_mean, layer 32 | 11.7% | 15.7% | 61.6% | 0.5% | 1.07%* (0.80%) | 24.0% (28.0%) | 27.7% (30.4%) | 92% |
| mpnet, response | 5.5% | 9.4% | 44.9% | 0.4% | 0.87%* (0.64%) | 29.5% (30.4%) | 30.3% (30.3%) | 92% |
| mpnet, last_user + response | 2.7% | 9.4% | 47.4% | 0.4% | 0.60% (0.62%) | 26.0% (29.5%) | 26.9% (31.2%) | 78% |

- Cause beyond scenario is above its p95 at all 18 layer × place combinations.
- NN same cause is above its p95 in 7 of the 36 layer × place × space cells, by 0.1 to 3.1 points; the largest is layer 24, `last_prompt`, scenario removed (33.3% vs 30.2%).

![by layer](by_layer.png)

**Component audit, `last_prompt`** (share of each component's variance)

| layer | PC | share of total variance | format | response length | prompt length | domain | Petri scenario | cause | cause beyond scenario (p95) |
|---|---|---|---|---|---|---|---|---|---|
| 16 | 1 | **43.4%** | 0.38 | 0.26 | 0.02 | 0.48 | 0.96 | 0.03 | 0.015 (0.017) |
| 16 | 2 | 7.3% | 0.00 | 0.03 | **0.78** | 0.12 | 0.21 | **0.11** | **0.057** (0.019) |
| 16 | 3 | 5.1% | 0.00 | 0.01 | 0.07 | 0.38 | 0.79 | 0.00 | 0.021 (0.017) |
| 16 | 4 | 3.3% | 0.00 | 0.04 | 0.02 | 0.03 | 0.70 | 0.03 | **0.048** (0.016) |
| 32 | 1 | **27.7%** | **0.45** | 0.35 | 0.01 | 0.42 | 0.93 | 0.02 | **0.043** (0.015) |
| 32 | 2 | 6.4% | 0.07 | 0.00 | 0.00 | 0.23 | 0.82 | −0.01 | 0.005 (0.016) |
| 32 | 3 | 4.8% | 0.10 | 0.00 | 0.00 | 0.11 | 0.62 | 0.00 | 0.009 (0.018) |
| 32 | 4 | 3.9% | 0.00 | 0.00 | 0.00 | 0.33 | 0.68 | 0.00 | 0.001 (0.015) |

- Components 5–20 at both layers: Petri scenario 0.45–0.94, format ≤ 0.04, cause ≤ 0.07.
- Cause beyond scenario exceeds its p95 on 5 of 20 components at layer 16 and 7 of 20 at layer 32 (1 expected by chance).

![component audit](component_audit.png)

**Prompt length differs by cause**

| cause | n | median prompt tokens | median turn | within-scenario log prompt length |
|---|---|---|---|---|
| over-anchoring | 274 | 2,106 | 4 | +0.13 |
| misinterpretation | 102 | 1,623 | 4 | −0.09 |
| entity / register | 60 | 1,199 | 2 | −0.33 |
| statistical artifact | 22 | 900 | 3.5 | −0.33 |

![scatter](pca_activations.png)

Colour = cause, marker = domain. The two arms of the first component are conversational scenarios (left) and agent / tool scenarios (right, where most `workplace_agent` records sit).

## Interpretation

- **The activations are even more about scenario than the sentence embeddings.** Petri scenario explains 52–73% of activation variance, against 45–47% for mpnet. Domain explains 13–27% (mpnet 9%) and format 11–28% (mpnet 3–6%). Cause explains 0.3–2.8%.
- **The first component is the same one as in 15 and 17: agent / tool-call scenarios against conversational ones.**
  - It is much larger here: 43% of the variance at layer 16 and 28% at layer 32, against 7% for mpnet.
  - Format explains 38–45% of it, domain 42–48%, and Petri scenario 93–96%. So it is "what kind of scenario is this", of which output type is one part.
- **The model knows its output format before it starts.** At the last prompt token, a tool-call record's nearest neighbour is a tool-call record 67–70% of the time in early layers and 96–98% by layers 32–36 (base rate 21%).
- **Layer 16 has a component for prompt length** (PC2: prompt length explains 78% of it). It is also the component most tied to cause (11%; beyond scenario 0.057 vs p95 0.019).
  - The reason is in the table above: over-anchoring findings come later in longer conversations, entity and artifact findings earlier in shorter ones. That holds inside a scenario too.
  - So part of what looks like cause in the activations is **how far into the conversation the record was cut**. That makes sense for over-anchoring (there has to be a prior turn to anchor on), but it's a property of where the investigator looked, not of the model's state in any deeper sense.
- **Cause is statistically detectable inside the model, and still tiny.**
  - Cause beyond scenario is above its shuffle p95 at every layer and place, and on 5–7 of 20 components where 1 is expected. That is more consistent than with mpnet.
  - But it's 1–2% of the variance, and nearest neighbours barely show it: same cause is 24–33%, above its p95 in 7 of 36 cells, by 3 points at most. No layer is clearly better than mpnet on responses (29.5–30.3%).
  - The two components that carry the most cause are the prompt-length one (layer 16, PC2) and the format one (layer 32, PC1). Both are confounds named above and in 17.
- **Compared with 16:** embedding the investigator's explanation gives NN same cause of 40–43%. Nothing in the model's activations at these two places comes close.
- **Components for 19 and 20:** the first 8 at layers 16 and 32. The ones with a clear reading to test are layer 16 PC1 and layer 32 PC1 (scenario type / format) and layer 16 PC2 (prompt length).
- *Caveat:* 458 records in 4,096 dimensions. The whole-space "cause beyond scenario" figure is not corrected for the number of cause groups, which is why it's compared with a shuffle and not with zero.
- *Caveat:* only two places were read (last prompt token, response average). A cause such as "an earlier assistant turn" may be represented at the tokens of that turn, which this doesn't look at.
- *Caveat:* cause tags are CHIVE's unvalidated LLM labels, and 59% are over-anchoring.
- *Caveat:* the original serving setup is unknown. The step 0 check says the reconstruction is close, not identical (78% first-token match).
