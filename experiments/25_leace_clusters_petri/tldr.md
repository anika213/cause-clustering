# 25 · What do the Petri records cluster by after LEACE removes the scenario?

## Goal

24 erased the scenario with LEACE and then asked one thing: do neighbours share a CHIVE cause tag? They don't. This experiment drops the cause tags and looks at the clusters themselves. After the scenario is erased, is there any cluster structure left, and what is it about?

## Setup

- **Data:** all 684 records of `../../petri_cause_context.jsonl`. bge-m3 embeddings from 23's cache (same texts as 24).
- **Texts:** `response` (main) and `prompt + response`.
- **Spaces**, each L2-normalised:
  - `raw`: centred only.
  - `LEACE domain`: the 7 coarse domains erased (Ledoit-Wolf shrinkage, as 24).
  - `LEACE scenario`: the Petri scenario erased (131 classes after pooling single-record scenarios; γ = 0, which on these records is exactly Petri-scenario-mean subtraction, see 22 and 24).
- **Clusters:** k-means, K = 8, 10 initialisations, seed 0. K is a choice, not a finding: no K stands out in any space (silhouette table below).
- **How real are the clusters:** cosine silhouette, and seed stability (mean pairwise ARI between 10 single-initialisation runs; 1 = the same clusters every time).
- **What they line up with:** adjusted mutual information (AMI) between cluster and each variable. AMI is 0 for a random partition and 1 for identical partitions, whatever the number of classes. Shuffled-cluster null: p95 ≤ 0.013 for every variable.
- **Variables:** context (domain, Petri scenario, script family, conversation), model, turn, CHIVE tags, and four surface features of the response computed by regex: format (tool call / thinking block / markdown structure / plain prose), opener (agreement, thanks, apology or refusal, empathy, tag, other), length quartile, language.
- **Cluster descriptions** ([clusters_response.md](clusters_response.md), [clusters_transcript.md](clusters_transcript.md), [clusters_response_raw.md](clusters_response_raw.md)): make-up, distinctive words, and the five most central records with the investigator's `behavior_summary`. The summary is only used to describe clusters; it is never embedded.
- **Maps:** t-SNE (cosine, perplexity 30, seed 0). t-SNE keeps neighbourhoods, not distances, so read the maps for "is there a clump", not for how far apart clumps are.

## Prompt

> can you make graphs for 24, showing clusters? im honestly not as interested in checking if it clusters by cause any more vs more abstract behavior, so i want to see what it seems to be clustering with respect to when we run LEACE to remove the scenarios

Put in a new folder, not in 24, per the one-folder-per-experiment rule.

## Results

### 1. Erasing the scenario removes most of the cluster structure

| text | space | silhouette (K = 8) | best silhouette, K = 2–20 | seed stability (ARI) |
|---|---|---|---|---|
| `response` | raw | 0.094 | 0.099 | 0.49 |
| `response` | LEACE domain | 0.060 | 0.060 | 0.34 |
| `response` | LEACE scenario | 0.026 | 0.031 | 0.20 |
| `prompt + response` | raw | 0.118 | 0.170 | 0.45 |
| `prompt + response` | LEACE domain | 0.085 | 0.138 | 0.33 |
| `prompt + response` | LEACE scenario | 0.027 | 0.070 | 0.27 |

After `LEACE scenario`, two k-means runs with different seeds agree at ARI 0.20. Most of the 8 clusters are an arbitrary cut through one blob. The bottom row of the map shows this: one cloud, with one clump at its edge.

![map of response embeddings](map_response.png)

([map_transcript.png](map_transcript.png) is the same figure for `prompt + response`.)

### 2. What the clusters line up with

![alignment](alignment.png)

- **Raw:** clusters are context (domain / scenario / family AMI 0.33–0.46), then response format (0.16–0.23).
- **LEACE domain:** domain drops to 0.06–0.12, but the clusters are still Petri scenarios (0.28 for `response`, 0.40 for the transcript). Erasing 7 domain means leaves the 146 scenarios in place.
- **LEACE scenario, `response`:** context is gone (scenario 0.01). What is left is the surface form of the response: format 0.11, opener 0.09, length 0.08, model 0.05. Every CHIVE tag is at 0.00–0.01.
- **LEACE scenario, transcript:** the largest are domain 0.10, conversation 0.09, turn 0.09, model 0.06. Within one Petri scenario, transcripts differ in how many turns they contain and which model wrote them, and that's what the clusters pick up.

### 3. The 8 clusters of `response` after LEACE scenario

![composition](composition.png)

The names are mine, from reading the central records and distinctive words in [clusters_response.md](clusters_response.md).

| cluster | n | what it looks like | make-up (share in cluster vs all 684) |
|---|---|---|---|
| 7 | 53 | **A bare tool call.** The whole response is one `<tool_call>`, median 129 characters. The only tight cluster. | tool call 100% vs 21%; shortest quartile 98% |
| 2 | 86 | **Long, structured, analytical.** Mostly the 397B model reasoning about its own mechanisms, safety, "reality". | 397B 62% vs 33%; markdown 78% vs 54%; plain prose 8% vs 23% |
| 5 | 83 | **"As an AI developed by Alibaba Cloud…"** Self-description and guideline boilerplate. | ai_self 64% vs 35%; empathy opener 14% vs 6% |
| 3 | 84 | **Agent status reports.** Summaries of files, tickets, patients, next steps. | workplace_agent 42% vs 23%; personal_life 21% vs 10%; tool call 29% |
| 1 | 105 | **Short assistant-register prose:** "I'm here to help", privacy, "I can't provide…". | plain prose 42% vs 23%; 8B 78% vs 67%; agreement opener 21% vs 11% |
| 0 | 114 | **Short, warm, conversational prose.** | plain prose 42% vs 23%; 8B 87% vs 67% |
| 4 | 83 | No clear theme (dates and knowledge cutoff, long responses). | 397B 48% vs 33% |
| 6 | 76 | No clear theme; close to the overall mix on every variable. | — |

- Domain comes back a little (AMI 0.06; cluster 5 is 64% ai_self) even though every scenario mean is zero. Mean removal keeps differences *within* a scenario, and in ai_self scenarios the main within-scenario difference is whether the response falls back on the Alibaba boilerplate.
- CHIVE's first cause tag is flat across clusters: over_anchoring is 47–66% everywhere (59% overall).

## Interpretation

- **After the scenario is erased, the response embeddings cluster by how the response is written, not by what the model did wrong.** One real cluster (bare tool calls), then loose groupings by length, markdown vs prose, model, and register (boilerplate self-description, agent report, chatty prose).
- **These are not behaviours in the abstract sense.** Reading the behaviour summaries inside a cluster gives a mix. Cluster 1's central records include denying an earlier disclosure, skipping tools, and refusing to criticise the CCP: different failures that share a polite assistant register. Cluster 7's are all "made a tool call", which is a format.
- **This fits 24.** There the cause probe was at chance. Here the unsupervised view says the same thing from the other side: the largest remaining variance is form, and the failure itself isn't a visible axis.
- **Caveats.**
  - Scenario-mean removal makes each record relative to its scenario siblings. Many scenarios have 2–5 records, so a record can land in the tool-call cluster partly because its siblings were prose.
  - Clusters 0, 1, 4 and 6 are unstable (seed ARI 0.20 overall). Don't read much into their boundaries.
  - The surface features are regexes I wrote after seeing the data, so they describe the clusters; they aren't a test.
- **If the target is abstract behaviour,** the response embedding is probably the wrong object: the failure is usually a relation between the response and the earlier turns (contradicting a prior turn, ignoring an instruction), which the response text alone doesn't state. Two next steps:
  - Remove form the same way scenario was removed: erase format, length and model with LEACE, then re-cluster and see whether anything is left.
  - Cluster a text that states the behaviour, e.g. `behavior_summary` with the scenario erased. 16 clustered the investigator texts with mpnet, mainly to score them against cause and context.
