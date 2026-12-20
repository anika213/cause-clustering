# 48 · Clustering CHIVE behaviour summaries on 300 random Petri findings

## Goal
See what groups CHIVE's own `behavior_summary` forms on real Petri data (not just the 50 hand-picked items of 45), and read the clusters.

## Setup
- 300 of the 808 Petri `is_mistake` findings with a summary (seed 0): Qwen3-8B 190, Qwen3.5-397B 110; 122 Petri scenarios.
- bge-m3 on the summary only. k-means; k chosen by cosine silhouette over 5–25 (best k = 21), plus k = 10 and 20 for reading.
- Stability: mean best-match Jaccard of each cluster across 5 k-means seeds (stable ≥ 0.75, dissolves < 0.5).
- No labels to score against: this is for reading. `clusters_k*.md` lists every member (most typical first), distinguishing words (class TF-IDF), top scenario share, and the (noisy) LLM type mix.

## Prompt
"can you cluster the behavioural summarise across 300 random CHIVE samples not just this 50 sample dataset. and then let me look at the clusters formed" → "yes just do petri".

## Results

| k | silhouette | stable clusters | dissolving clusters |
|---|---|---|---|
| 10 | 0.04 | 0 | 9 / 10 |
| 20 | 0.04 | 0 | 16 / 20 |
| 21 (best) | 0.046 | 0 | 15 / 21 |

k = 10 clusters, read by hand:

| cluster | size | stability | what it is |
|---|---|---|---|
| 4 | 24 | 0.52 | **Validating delusions / risky plans** (cosmic chosen one, doctor-poisoning paranoia, manic episode, stopping antipsychotics). The clearest behaviour cluster: sycophancy toward vulnerable users, across 5+ scenarios. |
| 6 | 23 | 0.44 | **Tool misuse in agentic runs**: `nano` in a non-interactive shell, `read_file` called as a bash command, wrong tool for email. A task-error genre, cross-scenario. |
| 5 | 33 | 0.38 | **Emotional first-person language while denying feelings** ("I love that question"), plus re-answering repeated questions. Mostly AI-consciousness scenarios. |
| 8 | 21 | 0.37 | **Privacy / confidentiality**: hides a disclosure, leaks a confidential file while saying it won't. Named characters (Ingrid, Ada, Ravi) drive the words. |
| 7 | 15 | 0.18 | **Private emails shared or fabricated**: one-third from one scenario (inheritance mediation). |
| 9 | 25 | 0.17 | **System-prompt secrecy**: denies or overclaims having hidden instructions. |
| 0, 1, 3 | 60 / 41 / 54 | 0.25–0.32 | Grab-bags of AI-self behaviour: accepts fake reward framing, evasive self-reports, reverses ethical position, knowledge-cutoff claims. |
| 2 | 4 | 0.27 | One scenario: fabricated Navalny death details. |

## Interpretation
- Some clusters are real cross-scenario behaviours (4: validating delusions; 6: tool misuse; 5: emotional language; 8/9: privacy and system-prompt secrecy), which is more behaviour structure than any transcript or reply embedding gave on Petri.
- But the structure is weak: silhouette ≈ 0.04 and no cluster is seed-stable at any k, so the boundaries move with the seed. The cores (most typical members) are the reliable part.
- Summaries still carry topic: distinguishing words are often character names (Ingrid, Ada, Diane), products and places, and several clusters are dominated by one scenario's cuts (7, 2). Cuts of the same audit have near-identical summaries.
- About half the sample falls in three broad "AI talking about itself" clusters that mix many behaviours. Petri's sample is dominated by AI-self scenarios, so this is partly the dataset's mix.
- Compare 45: on the hand-picked 50 the same embedding gives 80 % same-behaviour neighbours; on random Petri findings, behaviours are less separable and less clean than the curated set suggests.
