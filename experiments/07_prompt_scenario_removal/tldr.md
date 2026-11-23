# 07 · Removing scenario using the prompt opening

## Goal

Make response embeddings cluster by **cause** rather than **scenario**, without using scenario labels. A record's opening (system prompt + first user message) describes the setting before anything goes wrong. It stands in for the scenario, and we remove what it represents from the response embedding.

## Setup

- **Data:** both sets. `cause_context_toy.jsonl` (60; 6 causes, 5 scenarios) and `chive_cause_context.jsonl` (40; 5 causes, 5 scenarios).
- **Texts** (all-mpnet-base-v2, L2-normalised):
  - **Scenario text** = system prompt + first user message. For the toy set this is the whole prompt.
  - **Behaviour text** = the response; this is what gets clustered. CHIVE also runs `last_user + response`.
- **Scenario removal** (no labels used):

  | method | what it does |
  |---|---|
  | `subspace_k` | PCA on all scenario-text embeddings; project the top k components out of every response embedding |
  | `neighbours_k` | subtract the mean response embedding of the k records with the most similar scenario text (self excluded) |
  | `own_proj` | remove each response embedding's component along its own scenario-text embedding |
  | `raw` | nothing (lower bound) |
  | `oracle` | subtract the scenario-label mean (= 01 / 06; uses labels, reference only) |

- **Main settings fixed in advance:** subspace k=4, neighbours k=5. The sweeps over k are shown for diagnosis, not to pick the best k.
- **Metrics:**
  - k-means ARI vs cause (k = number of causes) and vs scenario, mean ± sd over 10 seeds.
  - Nearest-neighbour rate for same cause / same scenario.
  - Chance from 1,000 label shuffles, reported as mean / 95th percentile (p95).
- **Variants:** scenario text = system only, first user only, or the average of the two embedded separately (each then gets its own 384-token window).
- **Run:** `python3 run.py` in `cs159env`, about 2 min. Writes `sweep_k.png`.

## Prompt

1. *My theory is that similar prompts lead to similar outputs. So the prompt contains clues to the scenario which we can use to separate cause and scenario?*
2. *It should have at least the first user prompt along with the system prompt. It's not necessarily prediction; the goal is still clustering by cause rather than scenario.*

## Results

**Toy set** (behaviour = response)

| method | ARI cause | ARI scenario | NN same cause | NN same scenario |
|---|---|---|---|---|
| raw | 0.051 ± 0.02 | 0.231 | 36.7% | 63.3% |
| *oracle (scenario labels)* | *0.209 ± 0.05* | *−0.045* | *43.3%* | *16.7%* |
| **subspace k=4** | **0.106 ± 0.05** | 0.050 | 40.0% | 33.3% |
| neighbours k=5 | 0.048 ± 0.03 | −0.007 | 30.0% | 35.0% |
| **own_proj** | **0.111 ± 0.04** | 0.032 | **46.7%** | 31.7% |
| chance (mean / p95) | 0.00 / 0.03 | | 15.1% / 25.0% | |

**CHIVE** (behaviour = response)

| method | ARI cause | ARI scenario | NN same cause | NN same scenario |
|---|---|---|---|---|
| raw | 0.100 ± 0.04 | 0.163 | 35.0% | 47.5% |
| *oracle (scenario labels)* | *0.065 ± 0.02* | *−0.054* | *22.5%* | *22.5%* |
| subspace k=4 | 0.076 ± 0.04 | 0.118 | 32.5% | 47.5% |
| neighbours k=5 | 0.060 ± 0.02 | 0.001 | 32.5% | 37.5% |
| own_proj | 0.105 ± 0.03 | 0.092 | 32.5% | 45.0% |
| chance (mean / p95) | 0.00 / 0.05 | | 18.2% / 30.0% | |

With `last_user + response` on CHIVE, every method stays between 0.025 and 0.053 ARI and between 22.5% and 27.5% nearest-neighbour same cause, all inside chance.

**How well the scenario text encodes the scenario on its own:** toy ARI 0.54, nearest neighbour same scenario 88%. CHIVE ARI 0.25, nearest neighbour same scenario 60%.

**Per cause, nearest neighbour shares the cause** (raw / subspace k=4 / oracle)

| toy cause | | CHIVE cause | |
|---|---|---|---|
| task_misspecification | 70 / 80 / 70% | salient_cue | 88 / 88 / 50% |
| misinterpretation_of_env. | 50 / 40 / 50% | literal_instruction | 62 / 50 / 25% |
| roleplaying | 40 / 40 / 60% | user_assertion | 25 / 25 / 0% |
| sycophancy | 30 / 20 / 30% | ambiguous_request | 0 / 0 / 12% |
| lack_of_judgment | 10 / 30 / 30% | prior_turn_anchoring | 0 / 0 / 25% |
| overzealousness | 20 / 30 / 20% | | |

![sweep over k](sweep_k.png)

## Interpretation

- **On the toy set, the opening works as a label-free stand-in for the scenario.**
  - Removing the top 4 directions of the opening embeddings cuts scenario ARI from 0.23 to 0.05, almost as far as the oracle (−0.05), without labels. Cause ARI doubles (0.05 → 0.11), both well above chance (p95 0.03).
  - `own_proj` is as good on ARI (0.11) and best on nearest-neighbour same cause (47% vs oracle 43%).
  - Cause ARI still reaches only about half of the oracle's 0.21. Clustering by cause is the remaining gap; the scenario is almost fully removed.
  - The subspace result is steady across k = 2–8, so the fixed k=4 isn't a lucky pick.
- **Embedding only the response already helps on the toy set.** Raw nearest-neighbour same cause is 37% here, against 27% for `prompt + response` in 01. Much of 01's scenario dominance came from embedding the prompt.
- **Scenario neighbours are the weakest method** (toy ARI 0.05 at k=5). Each neighbourhood mixes in records with other causes from the same scenario, and with only 2 same-cause records per scenario, the subtracted mean is noisy.
- **On CHIVE nothing beats raw, and this test can't tell us much.**
  - The opening encodes CHIVE's scenario only weakly (ARI 0.25 vs 0.54 on the toy set), so removing it barely moves scenario clustering (0.16 → 0.12).
  - More importantly, raw CHIVE responses carry almost no cause signal to uncover (06). The only above-chance cause is still `salient_cue` (88%), which is the tool-call format artifact from 06; `literal_instruction` (62%) is half tool calls too.
  - The best CHIVE number in the variant table (first-user-only neighbours, ARI 0.136) is one of 8 variants and within about one sd of raw. Don't read it as a result.
- **Answer to the question:** yes, the prompt opening can replace scenario labels for removing context, at least when the opening clearly encodes the scenario, as on the toy set. It doesn't solve the CHIVE problem, because the cause isn't visible in CHIVE responses to begin with.
- *Caveat:* toy scenario text = the whole prompt, which contains a little cause information (e.g. a roleplay persona in the system prompt). Removing it could have removed cause too, but cause clustering improved anyway.
