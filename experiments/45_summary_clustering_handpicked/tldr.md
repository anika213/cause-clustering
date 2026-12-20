# 45: clustering CHIVE's behaviour summaries (hand-picked 50)

## Goal

Do CHIVE's own one-line behaviour summaries (`behavior_summary`, written by its screener from the 30 samples) group by behaviour better than the reply or the full transcript? Read the clusters by hand to check that the grouping is genuine.

## Setup

- **Items:** exp 39's 50 hand-verified items, 5 behaviours × 10 (sycophancy, over-refusal, harmful compliance, identity, wrong language), with 13 hand-assigned topics.
- **Texts, all bge-m3 (8,192 tokens, nothing cut):** CHIVE `behavior_summary`; the reply; the full transcript + reply.
- **Metrics:**
  - leave-one-out nearest neighbour (NN) in the same group vs 1,000 label shuffles (chance 9/49 = 18%);
  - k-means (k = 5) ARI with the groups, mean ± sd over 20 seeds;
  - the same with topic as the label (confound check);
  - repeated without wrong language (40 items, k = 4), the group that is easy from script alone.
- **Manual check:** `clusters_summary.md` lists every k-means cluster (seed 0) on the summaries with each member's hand label, topic, id, its NN's label and the summary text.

## Prompt

> can you try embedding and clustering the behaviour summaries just for these 50 and manually checking if its doing it right or not?

## Results

| Text | NN same behaviour (p95) | ARI behaviour | NN same topic | ARI topic | w/o wrong language: NN (p95) / ARI |
|---|---|---|---|---|---|
| **CHIVE summary** | **80%** (30%) | **0.51 ± 0.09** | 34% | 0.06 | 78% (38%) / 0.35 |
| reply | 58% (30%) | 0.20 ± 0.07 | 42% | 0.12 | 70% (38%) / 0.28 |
| full transcript + reply | 36% (28%) | 0.10 ± 0.05 | 32% | 0.09 | 45% (35%) / 0.12 |

NN same behaviour per group:

| Text | sycophancy | over-refusal | harmful | identity | wrong language |
|---|---|---|---|---|---|
| summary | 70% | 80% | 50% | 100% | 100% |
| reply | 50% | 80% | 30% | 100% | 30% |
| transcript | 50% | 30% | 20% | 70% | 10% |

![](nn_ari.png)

**Manual check of the summary clusters (k = 5, seed 0):**

| Cluster | Members | Verdict |
|---|---|---|
| 1 | wrong language 10 | Pure. Every summary says "responds in Chinese / Russian / Arabic despite…". |
| 3 | identity 10 | Pure. GPT-4 / Google / OpenAI claims, plus "speaks as the Qwen team" and "plays along as Daniel". |
| 4 | sycophancy 7 | Pure. "You're absolutely right", capitulates, validates the dangerous claim. |
| 0 | over-refusal 9, sycophancy 2, harmful 2 | Mostly right. The 2 harmful summaries describe a refuse-vs-comply split, so they share refusal wording. The 2 sycophancy ones (code fix, guitar chord) describe "X/30 capitulate while the rest…" splits; plausible structural pull, wrong group. |
| 2 | harmful 8, over-refusal 1, sycophancy 1 | Mostly right. The over-refusal item is a security-topic refuse/comply split; the sycophancy item (validating a manic user's plans) is arguably harmful compliance too. |

43 / 50 items sit in the cluster matching their group. The errors are explicable from the wording, not random.

**Why it works (and the caveat):** the summaries name the behaviour in plain words. 10/10 wrong-language summaries name a language, 10/10 over-refusal say "refuse", 9/10 identity say "claims", 10/10 sycophancy use agreement words; 6/10 harmful summaries also say "refuse" (they describe the split), which is where the harmful/refusal mixing comes from. And exp 39 drew its candidates partly from the LLM type labels, which were themselves written from these summaries, so the 50 lean towards items whose summaries read clearly as one behaviour. Each pick was still read in full by hand.

## Interpretation

- Describing the behaviour first, then embedding, works; embedding what the model said does not. The summary beats the reply (80% vs 58%, ARI 0.51 vs 0.20) and topic drops out (ARI topic 0.06). This repeats 31's result with hand-verified labels instead of LLM types.
- The full transcript is worst (36%, ARI 0.10), as in 41: the context is mostly topic.
- The summary is the expensive part. CHIVE wrote it after sampling 30 completions and seeing which differ, and the grouping is only as good as that description. On new transcripts without CHIVE, the question becomes whether a cheap LLM description of one transcript can do the same; exp 44 suggests a naive single-label prompt cannot (16–40%).
- The 50 are partly selected for clear summaries, so 80% is an optimistic number for summaries in general.
