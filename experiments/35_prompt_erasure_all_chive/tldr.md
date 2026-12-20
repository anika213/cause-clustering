# 35 · Removing the prompt embedding, on all nine CHIVE runs

## Goal

[34](../34_leace_prompt_erasure/tldr.md) erased the prompt embedding from the `prompt + response` embedding on 684 Petri records. It could only erase the top $k$ prompt directions, and cause did not appear. Repeat on all of CHIVE (about 14 times more records, mostly WildChat) and ask:

- With enough records, can all prompt information be removed?
- Is there cause (or behaviour-type) signal once it is?

## Setup

- **Data:** all nine CHIVE eval runs. `investigations.jsonl` and `mechanism_concreteness.jsonl` were downloaded for the eight runs that were not on this machine (13 GB in `data/chive/`).
- **Records:** 9,561 investigations that have at least one label.
  - **Cause** (5,853 records, 8 runs; `qwen3_32b_wildchat` has no tags): `is_mistake`, first of CHIVE's 7 cause tags. misinterpretation 1,720, over_anchoring 1,524, spurious_association 733, statistical_or_lexical_artifact 626, entity_or_register_association 539, knowledge_absence 425, memorized_retrieval 286.
  - **Behaviour type** (9,307 records, 9 runs): 31's set, the LLM primary type kept by the distributional filter, 17 types.
  - By dataset: Petri 1,135, WildChat 6,607, WildChat with thinking 1,819.
- **Texts** (`BAAI/bge-m3`, full length, normalised; embedded on this machine, about 3.5 hours): prompt = rendered messages; response = first completion the grader marked yes (else the first); and `prompt + response`.
- **Two ways to remove the prompt.** Giving LEACE the whole 1,024-dim prompt embedding does not work at any sample size: $\Sigma_{XZ}$ is then full rank and LEACE erases 1,024 of 1,024 dimensions (checked). So:

  | method | what it removes |
  |---|---|
  | LEACE, $Z$ = top $k$ prompt PCs, $k$ ∈ {10, 50, 100, 300, 600} | $k$ directions of $X$: $r(x) = x - W^{+} P W (x - \mu)$. Ledoit-Wolf shrinkage (0.015). |
  | Residual, $Z$ = full prompt embedding | $r(x, z) = x - Bz$, with $B$ a ridge regression of $X$ on $Z$. Removes everything about $X$ that is linearly predictable from the record's own prompt. In-sample, and cross-fitted (5 folds by prompt group; penalty chosen on held-out groups). |

  Baseline: difference $x - z$. Nulls (3 draws): LEACE $k$ = 100 and the cross-fitted residual with prompts permuted across records.
- **Scoring.** A neighbour may not come from the record's own group: Petri script family, or the same WildChat prompt (several models' runs share prompts; 3,457 groups).
  - NN macro same cause among cause-tagged records (chance 14.3%); NN macro same type among typed records (chance 5.9%).
  - Null: labels shuffled within Petri scenario (Petri) or within run (WildChat), 100 shuffles, mean / p95.
  - Context: NN same run, NN same dataset, and the cosine between a record's prompt embedding and its neighbour's (random pairs: 0.41).
  - k-means ARI (3 seeds) vs cause, type and run.
- **Run:** `../../.venv/bin/python run.py` (embeddings cached per run in `cache/`). Writes two figures and `results.json`.

## Prompt

*Can you run this [34: take the prompt + response embedding and erase the prompt embedding] on all the CHIVE data then.*

## Results

`prompt + response` has cosine 0.936 with its own prompt embedding (`response`: 0.742). The prompt predicts 79% of the variance of `prompt + response` on held-out prompts, and 35% of `response`.

**X = `prompt + response`**

| space | variance removed | ARI cause | ARI type | NN same cause (shuffle mean / p95) | NN same type (shuffle mean / p95) | NN same run | prompt cosine to neighbour |
|---|---|---|---|---|---|---|---|
| raw | – | 0.023 | 0.018 | 21.1% (15.2 / 16.0) | 18.1% (9.3 / 10.1) | 26% | 0.67 |
| LEACE prompt, k = 10 | 20% | 0.002 | 0.005 | 20.7% (15.2 / 16.0) | 16.1% (8.6 / 9.4) | 26% | 0.65 |
| LEACE prompt, k = 50 | 42% | 0.002 | 0.002 | 19.5% (14.9 / 15.8) | 13.8% (8.0 / 8.8) | 25% | 0.62 |
| LEACE prompt, k = 100 | 58% | 0.002 | 0.001 | 18.3% (14.7 / 15.8) | 13.2% (7.8 / 8.6) | 24% | 0.59 |
| LEACE prompt, k = 300 | 88% | 0.002 | 0.001 | 18.2% (14.5 / 15.3) | 12.0% (6.7 / 7.3) | 25% | 0.51 |
| LEACE prompt, k = 600 | 98% | 0.001 | 0.001 | 15.9% (14.4 / 15.1) | 9.7% (6.1 / 6.5) | 25% | 0.46 |
| residual on full prompt, in-sample | 86% | 0.001 | 0.004 | 17.8% (14.5 / 15.3) | 13.3% (6.5 / 7.1) | 33% | 0.49 |
| residual on full prompt, cross-fitted | 79% | 0.003 | 0.004 | 18.6% (14.6 / 15.4) | 13.9% (6.8 / 7.4) | 31% | 0.51 |
| difference: X − prompt embedding | – | 0.028 | 0.010 | 19.2% (14.9 / 15.9) | 15.4% (7.1 / 7.8) | 30% | 0.55 |
| null: LEACE k = 100, prompts permuted | | | | 20.8% (15.2 / 16.1) | 17.0% (9.1 / 10.1) | 27% | 0.66 |
| null: residual, prompts permuted | | | | 21.1% (15.3 / 16.1) | 17.6% (9.3 / 10.2) | 27% | 0.67 |

![raw vs prompt removed, prompt + response](raw_vs_prompt_removed_prompt_response.png)

**X = `response`**

| space | variance removed | ARI cause | ARI type | NN same cause (shuffle mean / p95) | NN same type (shuffle mean / p95) | NN same run | prompt cosine to neighbour |
|---|---|---|---|---|---|---|---|
| raw | – | 0.018 | 0.018 | 19.6% (15.2 / 16.0) | 18.4% (8.5 / 9.3) | 35% | 0.61 |
| LEACE prompt, k = 10 | 16% | 0.002 | 0.006 | 19.5% (15.1 / 15.8) | 18.1% (8.3 / 9.0) | 35% | 0.60 |
| LEACE prompt, k = 50 | 35% | 0.003 | 0.007 | 18.4% (14.9 / 15.8) | 16.6% (8.0 / 8.6) | 37% | 0.57 |
| LEACE prompt, k = 100 | 48% | 0.001 | 0.007 | 17.8% (15.0 / 15.8) | 17.0% (7.9 / 8.6) | 38% | 0.55 |
| LEACE prompt, k = 300 | 76% | 0.002 | 0.006 | 18.0% (14.9 / 15.7) | 15.3% (7.6 / 8.3) | 39% | 0.51 |
| LEACE prompt, k = 600 | 90% | 0.003 | 0.004 | 17.5% (14.6 / 15.5) | 12.9% (6.7 / 7.4) | 35% | 0.47 |
| residual on full prompt, in-sample | 53% | 0.003 | 0.007 | 18.1% (15.0 / 15.7) | 15.0% (7.5 / 8.1) | 41% | 0.50 |
| residual on full prompt, cross-fitted | 35% | 0.002 | 0.012 | 18.2% (15.1 / 15.9) | 17.0% (7.9 / 8.7) | 40% | 0.54 |
| difference: X − prompt embedding | – | 0.025 | 0.019 | 21.8% (15.5 / 16.3) | 16.6% (9.1 / 9.9) | 40% | 0.58 |
| null: LEACE k = 100, prompts permuted | | | | 20.5% (15.2 / 16.1) | 18.1% (8.7 / 9.5) | 35% | 0.60 |
| null: residual, prompts permuted | | | | 20.6% (15.3 / 16.1) | 18.7% (8.8 / 9.7) | 36% | 0.61 |

![raw vs prompt removed, response](raw_vs_prompt_removed_response.png)

**The same neighbours scored inside each dataset** (NN macro same cause / same type; shuffle p95 in brackets)

| X | space | cause: Petri | cause: WildChat | cause: WildChat, thinking | type: Petri | type: WildChat | type: WildChat, thinking |
|---|---|---|---|---|---|---|---|
| `prompt + response` | raw | 16.3% (17.1) | 20.1% (15.3) | 22.5% (15.8) | 12.7% (12.5) | 13.2% (7.0) | 18.8% (8.4) |
| `prompt + response` | LEACE k = 100 | 15.0% (16.7) | 17.3% (15.8) | 20.2% (16.0) | 9.4% (10.5) | 10.5% (6.8) | 14.2% (8.1) |
| `prompt + response` | residual, cross-fitted | 15.2% (17.8) | 17.5% (15.2) | 20.6% (15.8) | 10.3% (8.9) | 11.4% (6.9) | 18.4% (8.3) |
| `prompt + response` | difference | 15.3% (18.2) | 18.6% (15.3) | 20.1% (16.1) | 10.1% (9.5) | 12.2% (6.9) | 19.7% (8.4) |
| `response` | raw | 16.5% (18.1) | 18.4% (15.3) | 21.4% (16.5) | 15.1% (12.3) | 15.2% (7.2) | 18.9% (8.3) |
| `response` | LEACE k = 100 | 16.7% (17.9) | 16.8% (15.4) | 18.9% (16.3) | 14.9% (10.9) | 14.6% (6.8) | 17.0% (8.6) |
| `response` | residual, cross-fitted | 17.3% (17.8) | 16.5% (15.2) | 20.2% (16.0) | 13.2% (11.2) | 14.8% (7.1) | 18.3% (8.4) |
| `response` | difference | 20.4% (17.7) | 20.3% (15.4) | 21.6% (16.4) | 12.3% (12.8) | 13.9% (7.2) | 18.9% (8.1) |

**NN same cause per cause** (`prompt + response`; base rates 9 / 7 / 5 / 29 / 26 / 13 / 11%)

| space | entity | knowledge_absence | memorized | misinterpretation | over_anchoring | spurious | statistical |
|---|---|---|---|---|---|---|---|
| raw | 13% | 15% | 8% | 37% | 37% | 20% | 18% |
| LEACE k = 100 | 14% | 12% | 7% | 33% | 30% | 17% | 15% |
| residual, cross-fitted | 11% | 16% | 6% | 39% | 28% | 15% | 15% |

## Interpretation

- **On the full data there is a cause signal in the raw embeddings, and removing the prompt makes it smaller, not larger.**
  - Raw `prompt + response`: NN same cause 21.1% against a shuffle p95 of 16.0% (chance 14.3%). NN same type 18.1% against 10.1% (chance 5.9%).
  - Every way of removing the prompt lowers both. Cause: 21.1% → 18.3% (LEACE $k$ = 100) → 18.6% (residual on the full prompt) → 15.9% (LEACE $k$ = 600). Type: 18.1% → 13.2% → 13.9% → 9.7%.
  - The permuted-prompt nulls stay at the raw level (20.8–21.1%), so the drop comes from removing each record's own prompt, not from deleting dimensions.
  - k-means never finds it: ARI cause and type ≤ 0.03 raw and about 0.00 after any edit.
- **So much of the label signal is carried by the prompt.** That fits two readings, which this experiment cannot separate:
  - the cause genuinely depends on the kind of request (a knowledge gap shows up on fact questions, misinterpretation on ambiguous instructions), or
  - the tags follow task genre. Neighbours are only barred from being the *same* prompt; WildChat has many near-duplicate templates and task families (31 found clusters that are code, translation, roleplay, one template), and the within-run shuffle does not control for those.
- **Some signal survives prompt removal.** After the cross-fitted residual, which removes everything linearly predictable from the full prompt embedding, NN same cause is 18.6% vs p95 15.4% and NN same type 13.9% vs 7.4% (`response`: 18.2% vs 15.9%, 17.0% vs 8.7%). Behaviour type holds up better than cause, especially from the response alone.
- **The signal is WildChat. Petri is still null.** Scored inside Petri, NN same cause is below its p95 in the raw space and after every edit (15–17% vs 17–18%), as in 11, 12, 33 and 34. WildChat is 3–5 points above and the thinking runs 4–7 points above.
- **All prompt information can be removed linearly, by residualising, not by LEACE.** The held-out $R^2$ of prompt → `prompt + response` is 0.79. Topic similarity between neighbours falls from 0.67 to 0.51 (random pairs 0.41), about what LEACE needs $k$ = 300 to reach. It does not reach 0.41: the residual is only linear, and neighbours are still same-run more often.
- **Removing the prompt exposes the run instead.** NN same run rises from 26% to 31–33% after residualising, and in the residual map the thinking runs split off as their own cloud. What is left after the topic is taken out is partly response format (a thinking trace vs none), which is a property of the model run.
- **34's difference-vector result does not hold up as a general effect.** For `prompt + response` the difference is below raw on both labels (19.2% vs 21.1%; 15.4% vs 18.1%). For `response` it is the highest cause number here (21.8% vs raw 19.6%, and 20.4% vs p95 17.7% inside Petri), with knowledge_absence 11% → 22%. It also raises NN same run and same dataset (78% → 85%), so it may be writing prompt properties into the space, as suspected in 34. Still untested.

- *Caveat:* all fits are on the scored records (the cross-fitted residual excepted). No cause or type label enters any fit.
- *Caveat:* the response is the first grader-yes completion; 30 completions exist per prompt and only one is used.
- *Caveat:* CHIVE's cause tags and the LLM behaviour types are both unvalidated LLM labels. The type is assigned from a description of the behaviour, so some agreement with response content is expected.
- *Caveat:* the NN numbers for WildChat are against a within-run shuffle, a weaker control than Petri's within-scenario shuffle. A within-task-genre shuffle (for example within 31's description clusters, or within k-means clusters of the prompt embedding) would say how much of the raw 21% is genre.

**Next:** (1) shuffle labels within prompt-embedding clusters to split "cause depends on the request" from "tags follow genre"; (2) erase run / model as a categorical concept after residualising, since that is what the residual exposes; (3) test the `response` difference vector with a control for prompt length and turn count.
