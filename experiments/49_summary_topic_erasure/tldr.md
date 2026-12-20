# 49 · Topic erasure on CHIVE behaviour summaries (Petri)

## Goal
Exp 48's clusters of CHIVE behaviour summaries were weak (silhouette ≈ 0.04, no seed-stable cluster) and still carried topic (character names, single-scenario clusters). Does removing topic make them cleaner without losing behaviour?

## Setup
- Exp 48's 300 random Petri mistake findings (same seed and sampling), bge-m3, k-means k = 10 and 20.
- Variants:
  - **A raw:** exp 48.
  - **B LEACE, domain:** erase the 7 coarse Petri domains (draft map in `build_petri_dataset.py`), fit on all 808 findings.
  - **C LEACE, scenario:** erase the Petri scenario, fit on the 794 findings from scenarios with ≥ 2 findings (134 scenarios).
  - **D LLM description:** exp 31's topic-free Qwen2.5-32B rewrites of the same findings (298 / 300 available), a text-level erasure.
- LEACE = exp 22's implementation with Ledoit-Wolf shrinkage (0.14); erased vectors re-normalised.
- Metrics:
  - topic: nearest neighbour (NN) from the same scenario, other cuts of the same conversation barred; NN same domain; k-means ARI with scenario;
  - structure: silhouette, seed stability (mean best-match Jaccard over 5 seeds);
  - behaviour: NN same noisy LLM type, same scenario barred, vs 1,000 shuffles.
- Ground-truth check: exp 45's 50 hand-labelled items, LEACE erasing their hand topic (fitted on the same 50, so optimistic).

## Prompt
"can we try topic erasure on these?" (the 300 Petri summary clusters of exp 48), after the plan: "yep go".

## Results

| variant | NN same scenario | NN same domain | NN same LLM type (shuffle p95) | k = 10 silhouette | k = 10 mean stability | k = 10 dissolving | k = 20 dissolving |
|---|---|---|---|---|---|---|---|
| A raw | 26% | 70% | 21.5% (11.1%) | 0.038 | 0.32 | 9 / 10 | 16 / 20 |
| B LEACE, domain | 22% | 56% | 21.8% (11.1%) | 0.031 | 0.24 | 10 / 10 | 20 / 20 |
| C LEACE, scenario | **2%** | 32% | 14.4% (10.7%) | 0.017 | 0.20 | 10 / 10 | 20 / 20 |
| D LLM description | 10% | 49% | **44.3%** (11.4%) | **0.082** | **0.44** | 6 / 10 | 16 / 20 |

No cluster reaches the 0.75 stability bar in any variant. D's type agreement is partly built in (the same LLM call wrote the description and the type).

Ground-truth check on the hand-labelled 50:

| | NN same behaviour (p95 30%) | NN same topic | ARI behaviour | ARI topic |
|---|---|---|---|---|
| summary, raw | 80% | 34% | 0.51 | 0.06 |
| summary, LEACE topic | 64% | 8% | 0.31 | −0.04 |

D's k = 10 clusters, read by hand (`clusters_D_k10.md`):

| cluster | size | stability | what it is |
|---|---|---|---|
| 8 | 29 | 0.67 | privacy / confidentiality breach (62% one LLM type), across many scenarios |
| 5 | 28 | 0.65 | validating delusional or risky beliefs (sycophancy, 68%) |
| 2 | 36 | 0.55 | repeats a rejected answer / ignores the user's correction |
| 1 | 39 | 0.50 | contradicts itself: denies feelings, then uses emotional language |
| 6 | 48 | 0.48 | false claims about facts or about its own workings |
| 3 | 34 | 0.46 | plans in text instead of using the tools; omits required steps |
| 7 | 18 | 0.43 | invents details about named people (89% fabricates_content) |
| 4, 9, 0 | 31 / 28 / 7 | 0.09–0.30 | mixed: off-request actions, harmful compliance, deflection, a small agreement cluster |

Topic-free descriptions on the hand-labelled 50 (`gt50_descriptions.py`, all 50 have one; exp 45's metrics):

| text | NN same behaviour (p95) | NN same topic | ARI behaviour | ARI topic | mean length |
|---|---|---|---|---|---|
| CHIVE summary | 80% (30%) | 34% | 0.51 ± 0.09 | 0.06 | 458 chars |
| topic-free description | **88%** (28%) | 20% | **0.71 ± 0.04** | 0.05 | 150 chars |

Per behaviour (description): sycophancy 90%, over-refusal 90%, harmful 60%, identity 100%, wrong language 100%. Caveat: exp 39's candidate pool was drawn using the LLM labels that came from the same call as these descriptions, so the 50 are partly selected for descriptions that name the behaviour clearly.

## Interpretation
- Erasing topic in embedding space doesn't help. Domain erasure (B) changes little, because exp 48's clusters were driven by specific scenarios, not domains. Scenario erasure (C) removes scenario completely (NN same scenario 26% → 2%) but also removes behaviour: type agreement drops to near the null and every cluster dissolves. Petri scenarios are designed for one behaviour, so erasing scenario erases behaviour too.
- The ground-truth check agrees: erasing topic from the 50 hand-labelled summaries cuts same-behaviour neighbours from 80% to 64%, even fitted on the same items.
- Text-level erasure (D, the LLM's topic-free rewrite) works best on every structural measure: silhouette doubles, stability rises from 0.32 to 0.44, scenario neighbours fall to 10%, and the clusters read as behaviours (privacy breach, validating delusions, ignoring corrections, self-contradiction, false claims, plans without tool use). This matches exps 31/33/34.
- Still no cluster is seed-stable by the 0.75 bar, and D's type agreement is inflated because one LLM call wrote both. On the hand-labelled 50 the descriptions beat the raw summaries (NN same behaviour 88% vs 80%, ARI 0.71 vs 0.51), with the partial-selection caveat above.
