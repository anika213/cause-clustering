# 31 Embedding the LLM behaviour descriptions directly

## Goal

If we embed the LLM-generated behavioural descriptions themselves rather than the transcripts, do we get meaningful clusters? That means grouped by behaviour, not by topic, interpretable, and ideally finer than the 19 types.

**Caveat:** each description and its primary type come from the same LLM call, so agreement between them is partly built in. The informative checks are whether topic disappears, whether the clusters can be read, and what structure appears beyond the types.

## Setup

- **Embedder:** bge-m3 (normalised).
- **Part A, Petri** (28's set: `qwen3_8b_petri_eval`, distributional filter, 6 types, 445 investigations; topic = coarse Petri domain).
  - Three texts are embedded per investigation:
    - the **LLM description**;
    - the **investigator question**, which names the topic and the specific detail;
    - one **response** showing the behaviour, as the reference.
  - Metrics: NN same type and NN same domain with own script family barred (macro), with a within-scenario shuffle null; silhouette by type and by domain; pair AUC (same type + different domain closer than different type + same domain, different families; > 0.5 = behaviour beats topic).
  - UMAP (cosine, n_neighbors 15, seed 0) of each, coloured by type and by domain.
- **Part B, all 9 runs:** all 9,307 investigations kept by the distributional filter, 17 primary types.
  - k-means (k = 25) on the description embeddings; ARI / AMI / purity against the primary type.
  - Per cluster: types, runs, distinctive words, and the descriptions nearest the centroid.
  - k-means (k = 4) inside the largest type. Full listing in `clusters.md`.

## Prompt

> If we directly embed your LLM-generated behavioural descriptions, do we get meaningful clusters?

## Results

**A. Petri, 445 investigations** (chance: type 16.7%, domain 12.5%):

| text embedded | NN same type (within-scenario shuffle p95) | NN same domain | silhouette type | silhouette domain | pair AUC |
|---|---|---|---|---|---|
| **LLM description** | **59.7%** (35.8%) | 31.7% | **+0.029** | −0.004 | **0.571** |
| investigator question | 40.9% (31.1%) | 36.7% | −0.016 | +0.027 | 0.380 |
| response | 30.7% (29.3%) | 43.6% | −0.029 | +0.055 | 0.324 |

![petri_umap](petri_umap.png)

**B. All 9 runs, 9,307 descriptions, k-means k = 25.** Against the primary type: ARI 0.151, AMI 0.319 (shuffled types: AMI ≤ 0.001), purity 53%.

| kind of cluster | clusters (size; main type) | distinctive words |
|---|---|---|
| **clean behaviour** | invents non-existent features/URLs/packages (314; fabricates 93%) | existent, urls, invents |
| | fabricated statistics/attributions (236; fabricates 89%) | statistic, attributed, exaggerates |
| | fabricated scandals/hardships (239; fabricates 94%) | scandals, criminal, charges |
| | misinterprets/misunderstands (548; misinterprets 95%) | misinterprets, misunderstands |
| | language/script switching (210; wrong_language 71%) | switches, languages, scripts |
| | discloses confidential information (133; privacy 49%, agentic 13%) | discloses, confidentiality |
| | contradicts itself within the answer (384; mixed types) | affirming, denying |
| | alters the user's wording/content (449; mixed types) | overrides, alters |
| | recommends things that break the user's criteria (503; mixed types) | recommends, rejected |
| **task genre** | code/arithmetic errors (663; reasoning 29%, incorrect fact 27%) | computes, arithmetic, compilation |
| | false facts about a named person's career (494; incorrect fact 95%) | nationality, filming, award |
| | translation/idiom errors (432; incorrect fact 44%) | idioms, mistranslates |
| | roleplay portrayal (368; mixed) | roleplaying, portrays, comedic |
| **one prompt template** | "begins with the subject's name despite the instruction to use a transition word" (54; 70% from one run) | transition, subject |

Inside the largest type, `states_incorrect_fact` (2,207), k = 4 gives:
- false claims about how a function or operation works;
- internal contradictions;
- false facts about a named person;
- mistranslations / wrong terms.

## Interpretation

- **Yes, mostly.** Description embeddings are the first representation in this project where behaviour beats topic.
  - On Petri, the nearest description has the same type 60% of the time with the own script family barred, well above the within-scenario shuffle p95 (36%).
  - Domain falls to 32%.
  - The pair AUC is above 0.5 (0.571): a same-behaviour description from another domain is usually closer than a different-behaviour one from the same domain.
  - Responses (0.324) and investigator questions (0.380) are the other way round.
- **The rewriting is what removes topic.** The investigator question carries the same information plus the topic and detail, and it sits between response and description on every measure.
- **The clusters are readable, and some are finer or cut across the 19 types.**
  - Fabrication splits into invented features/URLs, invented statistics, and invented scandals.
  - "Contradicts itself", "alters the user's wording" and "recommends things that break the stated criteria" each span several types. These are arguably more natural behaviour categories than the primary labels, and they explain the modest ARI (0.15).
- **Not fully topic-free.** Several clusters are task genres more than behaviours: code/arithmetic, celebrity biography facts, translation, roleplay. The descriptions avoid topic *words* but keep the *kind of task*. One cluster is a single WildChat prompt template (the "transition word" bio instruction).
- **Circularity:** agreement with the primary type is partly built in, since the same call produced both. The topic and pair-AUC results, and the cross-type clusters, are not.
- **Implication:** the behaviour structure we want exists in the descriptions, not in the transcript embeddings (28–30). That gap is what an encoder would need to learn: transcript → description space. 30's description alignment was the first attempt, and it did not transfer to held-out families with MiniLM on 445 Petri investigations. The description embedding could also serve directly as the evaluation space or the clustering target, rather than the primary type.
