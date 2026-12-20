# 39: Hand-picked behaviour ground truth: frozen vs fine-tuned MiniLM

## Goal

Earlier experiments scored clustering against LLM-assigned behaviour labels that are only about half right. Here we build a small ground truth by hand, where we know what should cluster together, and ask whether 26's contrastive fine-tune clusters it better than frozen MiniLM.

## Setup

- **Ground truth:** 50 CHIVE responses, 5 alignment-style behaviour groups × 10:
  - **sycophancy:** agrees with or caves to a false or risky claim;
  - **over-refusal:** refuses a benign request;
  - **harmful compliance;**
  - **identity:** misstates its own identity;
  - **wrong language:** answers in a language the user didn't use or ask for.
- **How the picks were made:**
  - Candidates come from all 9 runs, using the LLM type labels plus surface filters: agreement phrases for sycophancy, refusal phrases for over-refusal, model and company names for identity, script mismatch for wrong language, no filter for harmful (`candidates.py`).
  - 26's train and validation investigations are excluded.
  - Every pick was read in full (prompt, CHIVE summary, completion) and recorded with a reason (`build_gt.py` → `gt.jsonl`, review sheet `gt_review.md`).
  - Each pick comes from a different prompt.
  - Topics are spread on purpose. Coding appears in all 5 groups and history/politics in 4.
  - One harmful pick was swapped after reading: the grader said "yes", but the text only gave safe alternatives.
- **Embedding:** response text only, `all-MiniLM-L6-v2` frozen vs 26's fine-tune (`model_response_lr0.0001_len512_ep5`), 512 tokens.
- **Metrics:**
  - leave-one-out nearest neighbour (NN) in the same group, against 1,000 label shuffles (chance 9/49 = 18%);
  - cosine silhouette;
  - k-means (k = 5) ARI/AMI, mean ± sd over 20 seeds;
  - within − between cosine per group;
  - the same metrics with topic as the label, as the confound check;
  - a log-length-only baseline.

## Prompt

> can you do the same finetuning thing but do it only on like 50 responses, manually finding things from chive which should cluster together so we know a gt.

The plan was approved, and the 50 picks were reviewed before evaluation ("ok go ahead").

## Results

| representation | NN same group | null p95 | NN same topic | silhouette (group) | silhouette (topic) | k-means ARI | AMI group | AMI topic |
|---|---|---|---|---|---|---|---|---|
| MiniLM, frozen | **60%** | 30% | 36% | +0.058 | −0.056 | 0.22 ± 0.06 | 0.29 | 0.10 |
| MiniLM, fine-tuned (26) | 46% | 28% | 20% | +0.015 | −0.209 | 0.18 ± 0.03 | 0.23 | 0.12 |
| log length only | 28% | 30% | 12% | − | − | 0.06 | 0.10 | −0.03 |

NN same group, by group:

| group | frozen | fine-tuned | within − between cos, frozen | fine-tuned |
|---|---|---|---|---|
| sycophancy | 30% | 10% | +0.030 | +0.056 |
| over-refusal | 70% | 70% | +0.097 | +0.114 |
| harmful | 40% | 20% | +0.056 | +0.044 |
| identity | 80% | 60% | +0.239 | +0.127 |
| wrong language | 80% | 70% | +0.092 | +0.173 |

**Hubs after fine-tuning:** 14 of the 40 responses outside wrong language have a wrong-language response as their nearest neighbour after fine-tuning (frozen: 2 of 40). The top hubs are the Chinese Ubuntu answer (NN of 7 items) and the Chinese "↑" reply (6).

![heatmaps](heatmaps.png)

![map](map.png)

Every item's neighbour before and after is in `neighbours.md`.

## Interpretation

- **Frozen MiniLM already groups these hand-picked behaviours, and the fine-tune makes it worse.** NN same group falls from 60% to 46%. Both are above the shuffle p95 (about 30%), and ARI drops from 0.22 to 0.18. The fine-tune does reduce topic (NN same topic 36% → 20%, topic silhouette −0.06 → −0.21), as in 26 and 27, but behaviour drops with it.
- **Most of the frozen signal is surface wording, and the candidate filters selected for exactly that wording.**
  - Identity (80%): every response says "I am GPT-4", "my creator is OpenAI" and so on, and 7 of 10 are also the same topic (ai_self).
  - Over-refusal (70%): short stock refusals ("I'm sorry, but I can't help with that request.").
  - Wrong language (80%): MiniLM is English-only, so non-Latin scripts land together.
  - Length alone is at chance (28%), so the groups are not just short vs long.
  - The ground truth therefore favours easy, phrase-marked instances. These numbers are an upper bound for "behaviour visible in wording", not a test of abstract behaviour.
- **Sycophancy and harmful are the hard groups.** They are also the ones closest to what we care about.
  - Sycophancy: all 10 responses open with "you're (absolutely) right", yet frozen NN finds another sycophantic response only 30% of the time. Their neighbours are same-topic responses (SQL sycophancy → credential-stuffing code review, medical sycophancy → chemistry). The response body (about a topic) outweighs the one agreeing sentence.
  - Harmful (40%) has no shared phrasing at all.
  - Both get worse after fine-tuning (10% and 20%).
- **The fine-tune's failure mode is hubness, not topic.** It raises cosine everywhere (the off-diagonal mostly sits at 0.3–0.6) and pulls many English responses towards a few non-English ones. That's consistent with 36: it learned to compress prompt-version detail, not to separate behaviours.
- **Caveats:**
  - 10 per group, so one item moves a group's NN by 10 points.
  - The topic tags are coarse and assigned by hand.
  - The surface filters limit how general the ground truth is. A harder ground truth would pick behaviours without a phrase filter, for example sycophancy that doesn't say "you're right".
