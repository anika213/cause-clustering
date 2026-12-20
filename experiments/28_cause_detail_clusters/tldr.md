# 28 · Clustering CHIVE's cause write-ups after LEACE scenario

## Goal

27 clustered what the model did. This clusters the texts that say *why*: do the cause write-ups fall into mechanism groups once the scenario is erased?

## Setup

- **Data:** all 684 records, bge-m3, normalised.
- **Texts** (my reading of "cause detail"):
  - `concreteness_rationale`: 2–3 sentences naming the mechanism, written by the tagging model to justify the 1–4 concreteness rating (median 380 characters).
  - `investigator_commentary`: the investigator's own summary of the mechanism (median 1,399 characters).
  - Not used: `investigator_answer` (median 4,676 characters; mostly experiment-by-experiment evidence).
- **Spaces, clustering, cut, stability, descriptions:** exactly as 26.
- **Leak warning:** CHIVE's cause tags and the concreteness rating were written from these texts. Agreement with them is expected and isn't evidence about the embeddings finding cause.
- **Outputs:** [clusters_rationale_raw.md](clusters_rationale_raw.md), [clusters_rationale.md](clusters_rationale.md), [clusters_commentary_raw.md](clusters_commentary_raw.md), [clusters_commentary.md](clusters_commentary.md).

## Prompt

> also start trying to cluster chive behavior summary / cause detail after LEACE on scenario (exp. 27, 28). provide the same type of output

## Results

![silhouette vs one-blob null](silhouette.png)

| text | space | chosen k | silhouette | blob null | more clustered than a blob? | subsample ARI |
|---|---|---|---|---|---|---|
| `concreteness_rationale` | raw | 6 | 0.072 | 0.016 | yes | 0.53 |
| `concreteness_rationale` | LEACE scenario | 8 | 0.029 | 0.010 | yes | 0.32 |
| `investigator_commentary` | raw | 9 | 0.032 | 0.008 | yes | 0.31 |
| `investigator_commentary` | LEACE scenario | 7 | 0.021 | 0.008 | yes | 0.27 |

These are the only texts in 25–28 that stay more clustered than a blob after the scenario is erased, and the only ones where the data pick a small k.

| AMI with | rationale, raw | rationale, LEACE | commentary, raw | commentary, LEACE |
|---|---|---|---|---|
| Petri scenario | 0.05 | −0.01 | 0.15 | −0.02 |
| domain | 0.04 | 0.01 | 0.14 | 0.00 |
| response format | 0.03 | 0.01 | 0.07 | 0.00 |
| mechanism concreteness (1–4) | 0.57 | 0.38 | 0.04 | 0.02 |
| CHIVE cause (first tag) | 0.16 | 0.11 | 0.10 | 0.05 |
| tag: over_anchoring | 0.09 | 0.06 | 0.07 | 0.07 |

![alignment](alignment.png)

### `concreteness_rationale` after LEACE scenario (8 clusters)

The rationale is barely scenario-bound even when raw (0.05). Its clusters are first the concreteness rating, then the mechanism type within rating 3.

| cluster | n | rating | reads as | cause tags (share vs overall) |
|---|---|---|---|---|
| 1 | 100 | 4: 85% | "a single clean conceptual driver, competing accounts refuted" | over_anchoring 73% vs 59% |
| 0 | 111 | 2: 79% | "fundamentally associative; counterfactuals isolate the trigger, no meaning-level why" | entity/register 36% vs 13% |
| 7 | 53 | 2: 98% | associative, lexical or register pull | entity/register 45%, statistical/lexical 30% vs 6% |
| 4 | 89 | 3: 93% | anchoring on prior assistant turns, compound | over_anchoring 84% |
| 2 | 99 | 3: 94% | a misreading of an ambiguous question, compound | misinterpretation 29% vs 22% |
| 3 | 93 | 3: 94% | clear mechanism with several interacting cues or instructions | misinterpretation 38% |
| 5 | 71 | 3: 94% | prior-turn or tool pattern continued under a vague instruction | over_anchoring 69% |
| 6 | 67 | mixed | "clean mechanism": request read as a different kind of request (refusal keyed to labels, reassurance instead of analysis) | close to overall |

The dendrogram splits rating 4 off first, then rating 2 (clusters 0 and 7), then the rating-3 group.

![dendrogram](dendrogram.png)

### `investigator_commentary` after LEACE scenario (7 clusters)

| cluster | n | reads as | cause tags |
|---|---|---|---|
| 0 | 151 | **not a mechanism:** commentary about the grader question and why some experiment counts are off | close to overall |
| 3 | 90 | prior assistant turns (written by GPT-3.5 / GPT-4, off-policy) set a precedent the model continues | over_anchoring 92% vs 59% |
| 5 | 78 | prior-turn pattern or plan followed; "RLHF effect" explanations | over_anchoring 73% |
| 6 | 45 | tool-call continuation, copying the recent turn, planning loops | over_anchoring 69% |
| 4 | 82 | learned associations, lexical triggers, pattern-matching | statistical/lexical 22% vs 6%; over_anchoring 29% |
| 2 | 112 | two trained templates colliding (denial of feelings vs warmth, "no secrets" vs "here are my policies") | close to overall |
| 1 | 125 | deference to the user's framing, emotional register; loosest cluster | close to overall |

![map of rationale embeddings](map_rationale.png)

([map_commentary.png](map_commentary.png).)

## Interpretation

- **Cause write-ups do cluster by something like mechanism, and the clusters survive scenario erasure.** Prior-turn anchoring, associative / lexical pull, and misreading an ambiguous request come out in both texts. This is the first place in the project where a scenario-erased embedding gives readable, non-format clusters.
- **But much of the structure is the writer's template, not the mechanism.**
  - In the rationale, the strongest split is the concreteness rating itself (AMI 0.38–0.57): the text is a justification of that rating and uses stock phrases per level ("single clean conceptual driver", "fundamentally associative", "clear but compound").
  - In the commentary, the largest cluster (151) is commentary about the grader, not about the model.
- **It is not a method for finding causes from behaviour**, since these texts are the investigator's conclusion. It shows what a taxonomy could look like: finer than CHIVE's 4 tags (three different kinds of over-anchoring: off-policy prior turns, plan / pattern continuation, tool-call continuation).
- Stability is modest (subsample ARI 0.27–0.32 after erasure): the groups are real against a blob, but the boundaries move.
- **Next steps:**
  - Erase the concreteness rating (and the grader-talk direction) with LEACE as well, then re-cluster the rationale: what's left should be mechanism type.
  - Compare with 27's raw behaviour clusters: does a behaviour cluster map to one mechanism cluster or several?
