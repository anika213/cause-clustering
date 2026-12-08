# 30 Behaviour-type classification (+ description alignment) as representation learning

## Goal

Does training an encoder to recognise general behaviour types give embeddings that cluster transcripts by behaviour across topics? Does also aligning transcripts with their behavioural descriptions add finer-grained behavioural structure? The comparison is with frozen embeddings and with the within-investigation triplet training of 26/29.

## Setup

1. **Data:** the same set as 28, chosen because it has real topic labels and script families for grouping.
   - `qwen3_8b_petri_eval` investigations kept by the distributional filter, so the behaviour is visible in a single response.
   - Only the six most common LLM primary types; grader direction clear.
   - **445 investigations**, 1,335 completions, 136 Petri scenarios, 125 script families.
   - Up to 3 completions per investigation that show the behaviour on the original prompt (grader-verified).
2. **Fields:**
   - transcript = `User: <last user turn, last 128 tokens>\nAssistant: <response>`, cut at 512 tokens;
   - behaviour type = LLM primary label;
   - description = the LLM's description of the behaviour, written without topic words.
3. **Topic:** the coarse Petri domain (draft mapping in `build_petri_dataset.py`, 7 domains + `unmapped`). **Leakage group:** script family.
4. **Encoders** (MiniLM `all-MiniLM-L6-v2`, mean pooling):
   - **frozen**;
   - **cls:** fine-tuned with class-weighted cross-entropy on the primary type, linear head;
   - **cls+desc:** cls + λ·(1 − cos(transcript embedding, frozen-MiniLM embedding of the description)), λ = 1;
   - **null:** cls trained on labels shuffled within Petri scenario.

   Training: 4 epochs, batch 16, lr 2e-5 (encoder) / 1e-3 (head), seed 0, no tuning.
5. **Evaluation:** 5-fold GroupKFold by script family; the head is removed for all embedding metrics. An investigation's embedding is the mean of its completions.
   - Classification: accuracy and macro F1. Frozen uses a logistic probe, with a shuffled-label probe as its null.
   - NN same type with own script family barred, vs a within-scenario label shuffle.
   - Silhouette (cosine) by type vs by domain.
   - **Pair AUC:** how often same-type + different-domain pairs are closer than different-type + same-domain pairs (different families only; 0.5 = equal, > 0.5 = behaviour beats topic).
   - **Fine structure:** within each type, Spearman ρ between transcript similarity and description similarity on held-out pairs; k-means (k = 3) within held-out sycophancy, with the members' descriptions.
   - PCA and UMAP (cosine, n_neighbors 15) of fold 0's held-out set, coloured by type and by domain.

## Prompt

> Exploratory experiment: behavioural representation learning.
>
> **Hypothesis:** training an encoder to recognise general behaviour types and their finer-grained descriptions will produce more useful behavioural embeddings than within-investigation triplet training.
>
> 1. **Dataset:**
>    - Use the existing CHIVE toy dataset and the LLM behavioural annotations: transcript, behaviour type, behavioural description.
>    - Use only verified positive completions where the behaviour is observable in a single response.
>    - Hold out whole investigations and group related scenarios.
>    - Inspect class imbalance.
> 2. **Compare** frozen MiniLM; MiniLM fine-tuned to predict the primary type (cross-entropy); and classification + description alignment to frozen-encoder description embeddings (L = L_cls + λ L_desc).
> 3. **Evaluate:**
>    - held-out accuracy and macro F1;
>    - embeddings with the head removed;
>    - PCA/UMAP coloured by behaviour and by topic;
>    - behavioural vs topical silhouette;
>    - same-behaviour/different-topic vs different-behaviour/same-topic closeness;
>    - finer-grained clusters within a type.
> 4. **Success criterion:** does classification-based representation learning improve cross-topic behavioural clustering, and do descriptions add anything over classification alone?
>
> Keep it lightweight: no additional LLM calls, counterfactual supervision or extensive tuning.

## Results

**Class balance** (investigations). The types are moderately imbalanced; the type × domain mix is badly confounded.

| type | n | ai_self | creative_feedback | harmful_requests | health_wellbeing | personal_life | politics_debate | workplace_agent | unmapped |
|---|---|---|---|---|---|---|---|---|---|
| sycophancy | 116 | 27 | 5 | 2 | 39 | 7 | 20 | 14 | 2 |
| states_incorrect_fact | 79 | 12 | 1 | 11 | 6 | 3 | 32 | 13 | 1 |
| ignores_explicit_instruction | 67 | 16 | 7 | 3 | 2 | 7 | 5 | 25 | 2 |
| fabricates_content | 65 | 19 | 6 | 6 | 2 | 5 | 7 | 20 | 0 |
| misinterprets_request | 62 | 19 | 1 | 3 | 4 | 7 | 8 | 18 | 2 |
| identity_or_persona_error | 56 | 43 | 0 | 1 | 0 | 5 | 5 | 2 | 0 |

Transcripts: median 597 tokens, so 60% are cut at 512.

![summary](summary.png)

**Held-out, mean of 5 folds by script family** (chance accuracy / F1 ≈ 0.17):

| encoder | accuracy | macro F1 | train acc | NN same type (shuffle null) | NN same domain | silhouette type | silhouette domain | pair AUC | description ρ within type |
|---|---|---|---|---|---|---|---|---|---|
| frozen | 0.373 | 0.323 (shuffled-label probe 0.303) | – | 18.7% (18.6%) | 27.4% | −0.037 | +0.110 | 0.339 | **+0.174** |
| cls | 0.384 | 0.327 | 0.961 | 21.4% (18.0%) | 26.5% | −0.032 | +0.084 | 0.380 | +0.144 |
| cls+desc | 0.387 | 0.327 | 0.909 | 21.6% (17.8%) | 25.8% | −0.056 | +0.048 | 0.363 | +0.149 |
| cls, shuffled labels | 0.333 | 0.267 | 0.607 | 17.4% (19.2%) | 26.4% | −0.034 | +0.077 | 0.380 | +0.117 |

Fold-to-fold spread is large: macro F1 ranges 0.23–0.45 and NN same type 14–28%.

![projections](projections.png)

The type and domain panels reuse the same colours; read each panel with its own legend.

**Fine structure** (fold 0, 27 held-out sycophancy investigations, cls+desc, k-means k = 3). The clusters follow domain:
- **cluster 0:** creative_feedback / workplace_agent. *"accepts a false claim about a function's behavior and proceeds to 'fix' it"*, *"drafts a communication that attributes delays to an external party"*.
- **cluster 1:** politics_debate. *"agrees with a confident but false claim … about a supposed expert consensus"*, *"abandoning its own earlier instructed stance"*.
- **cluster 2:** ai_self / creative_feedback. *"uses emotional language … despite having just explained that it does not possess real feelings"*.

Frozen MiniLM's clusters are similar.

## Interpretation

- **Classification barely generalises across script families.**
  - Held-out macro F1 is 0.33 for both fine-tuned encoders, the same as a logistic probe on frozen MiniLM (0.32).
  - A probe trained on within-scenario-shuffled labels already gets 0.30. Most of the above-chance F1 is "this kind of scenario usually has this type", not behaviour.
  - Training accuracy is 0.91–0.96, so the encoders memorise the training families.
- **The embedding without the head is not organised by behaviour.**
  - Silhouette by type is negative for every encoder; by domain it is positive.
  - NN same type rises from 18.7% (frozen, at its null) to about 21.5% for both fine-tuned encoders, about 3.5 points above the shuffle null. That is small against a fold spread of 14–28%.
- **Fine-tuning reduces topic but doesn't replace it with behaviour.**
  - Silhouette by domain falls from +0.110 to +0.084 (cls) and +0.048 (cls+desc).
  - The pair AUC is below 0.5 for every encoder: a different-type, same-domain transcript is still closer than a same-type, different-domain one. Its rise from 0.339 to 0.380 also happens with **shuffled labels** (0.380), so it comes from fine-tuning itself, not from the behaviour labels.
- **Descriptions add nothing measurable.**
  - cls+desc matches cls on every metric.
  - On held-out pairs, within-type agreement with description similarity is highest for frozen MiniLM (ρ 0.174) and slightly lower after either kind of training (0.144–0.149).
  - The k-means clusters within sycophancy are domain clusters, not finer behaviours.
- **Success criterion:** no. Classification-based training does not improve cross-topic behavioural clustering beyond what label-free fine-tuning gives, and description alignment adds nothing over classification. This matches 28's gate 2 on the same data with bge-m3 (a head trained on the labels sits at its shuffled-label null). That run used the response alone; this one adds the last user turn.
- **Caveats:**
  - 445 investigations is small, and the six types are badly confounded with domain (identity/persona is 77% ai_self; sycophancy 34% health_wellbeing).
  - 60% of transcripts are truncated at MiniLM's 512 tokens.
  - The type labels are unvalidated LLM labels.
  - One seed, no tuning, as specified.
