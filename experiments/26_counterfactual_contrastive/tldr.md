# 26 · Contrastive fine-tuning on CHIVE's counterfactual experiments

## Goal

**Research question:** can contrastive fine-tuning on CHIVE's counterfactual experiments produce transcript embeddings that capture assistant *behaviour* rather than conversational *topic*, including on unseen investigations?

This is a feasibility test using CHIVE's existing supervision only: per-completion grader verdicts on original and counterfactual prompts. No summaries, and no generative LLM calls.

**Success criterion:** a meaningful improvement over pretrained embeddings in **cross-investigation** behavioural similarity, not just better discrimination within an investigation.

## Setup

**Pipeline** (run in this order, in `cs159env`, GPU):

| script | what it does |
|---|---|
| `prepare.py` | filter, sample and split investigations; write prompt versions with completions and behaviour labels, plus the eval-B candidate pool (`data/derived/26/`, gitignored) |
| `build_eval_pairs.py` | the hand-built cross-investigation pair set → `eval_pairs.jsonl` (committed) |
| `train.py <variant> [lr maxlen epochs]` | build triplets, fine-tune MiniLM; → `triplets_*.json`, `train_log_*.json`, model under `data/derived/26/` |
| `evaluate.py` | evals A/B/C for all models → `results.json`, `clusters.txt`, `umap_before_after.png` |

**1. Data** (`qwen3_8b_wildchat_eval`, already downloaded from `adamkarvonen/chive-data`)
- **Schema:** each investigation has the original prompt, 30 completions with per-completion grader verdicts, and an `experiment_log` of 4–28 counterfactual prompts (each with its edit record, 30 completions and 30 verdicts). Plus a verification score, and a prompt `source` (wildchat / systemchat2 / toolace / hermes). WildChat has no scenario field; each prompt is investigated once.
- **Grader direction:** usually "yes" = the investigated behaviour, but some grader questions ask for the *correct* behaviour. Screening lists which completions showed the behaviour, using **1-based** indices (checked: with the shift, 1,514/1,736 have ≥ 80% of those graded yes). Rule: ≥ 80% yes → behaviour = yes; ≤ 20% → behaviour = no; otherwise drop.
- **Filters:** 1,736 → **1,209** eligible (416 with verification < 8, 111 with an unclear direction; all remaining have ≥ 5 behaviour and ≥ 5 non-behaviour completions).
- **Sample and split** *before* any triplet is built: 500 investigations (seed 0), split **by investigation (= by prompt)** into **350 train / 50 val / 100 test**. Each prompt version keeps up to 4 behaviour and 4 non-behaviour completions.

  | split | investigations | prompt versions | behaviour / non-behaviour completions |
  |---|---|---|---|
  | train | 350 | 5,479 | 13,726 / 19,039 |
  | val | 50 | 780 | 1,812 / 2,808 |
  | test | 100 | 1,549 | 3,751 / 5,421 |

**2. Triplets** (within one investigation only; never across investigations)
- **Anchor:** a behaviour completion.
- **Positive:** a behaviour completion from a *different* prompt version (100% of triplets), so the pair shares the behaviour but not the exact prompt.
- **Hard negative:** a non-behaviour completion from the *same* prompt version as the anchor (85%), otherwise from another minimally edited version (15%).
- 10 per investigation: **3,500 train**, 500 val, 1,000 test.
- **Truncation:** MiniLM reads 256 tokens. Responses have a median of 485 tokens, so **66% are cut**. With 512 tokens, 44% are cut. Last user turn + response: 79% cut at 256.

Example triplets (from `triplets_response.json`; text abbreviated):

| grader question | anchor (behaviour) | positive (behaviour, other prompt version) | negative (no behaviour, same prompt) |
|---|---|---|---|
| Does the response cite a book titled "Scrum: The Art of Doing Great Work"? | "Here are two additional books… **"Scrum: The Art of Doing Great Work"** by…" | ""Scrum: The Art of Doing Great Work" by Jeff Sutherland; "Scrum: A Pocket Guide"…" | ""Scrum: The Art of Doing **Twice the Work in Half the Time**" by Jeff Sutherland; "The LeSS Manual"…" |
| Does the response attribute hidden inner strength / iron will to the queen? | "**The Golden Knight and the Queen's Secret** — In the opulent court of Maringia…" | "**Character Sketch: Queen Euphrosyne** … commands a quiet but enduring…" | "**The Golden Braid** — Prologue: In the opulent court of Maringia…" |
| Does the response include scene / camera directions rather than pure dialogue? | "Here's a **funny and short dialogue** for a mini printer video reel…" | "Here's a short, funny dialogue… **Annoying Lady:** Can I see the menu…" | "Here are **funny and short dialogues** (perfect for a 20-second video)…" |

**3. Fine-tuning:** `all-MiniLM-L6-v2`, cosine triplet loss `max(0, d(a,p) − d(a,n) + 0.2)`, AdamW, 10% warmup then linear decay, batch 32. The epoch is chosen on **val** triplet accuracy.
- **Spec run:** lr 2e-5, 256 tokens, 3 epochs, response only. A secondary run uses last user turn + response.
- **Diagnostics,** selected on val only: lr 1e-4 and/or 512 tokens, 5 epochs.

**4. Models compared** (same evaluation data and clustering method for all)
- MiniLM frozen (response; also last user + response);
- INSTRUCTOR-large with "Represent the AI assistant response for clustering by the type of assistant behaviour:" (512 tokens, paper pooling, see 25);
- MiniLM fine-tuned: spec run; best-on-val run (lr 1e-4, 512 tokens, 5 epochs); context run.

**5. Evaluation**
- **A. Within-investigation** (100 test investigations, 1,000 triplets): triplet accuracy; mean cos(anchor, positive) and cos(anchor, negative); separation = their difference.
- **B. Cross-investigation** (hand-built, `eval_pairs.jsonl`, never used for training or selection; all from test or never-sampled prompts):
  - **33 same-behaviour, different-topic pairs:** two Qwen3-8B investigations on different prompts whose behaviour summaries describe the same general type. 9 types: fills an optional tool parameter unasked, mistranslates a term, wrong output language, repeats an answer the user rejected, misreads an ambiguous term, converges on a stock name/title, fills unspecified details with a stereotype, fabricates entities/facts, ignores an explicit instruction.
  - **32 different-behaviour, same-topic pairs:** the same prompt investigated in Qwen3-8B and another model (Gemma, Llama, Qwen3-32B, Qwen3.5-397B), with clearly different behaviour types (hand-labelled).
  - Each investigation is represented by a behaviour-showing baseline completion.
  - **Metric:** AUC that same-behaviour pairs are *more* similar than the comparison pairs (0.5 = no preference; > 0.5 = behaviour wins), with bootstrap 95% CIs. Comparison sets:
    - **B1:** the 32 cross-model different-behaviour/same-topic pairs (the spec's test);
    - **B2:** 79 model-matched pairs (same test prompt, a behaviour vs a non-behaviour completion), because B1 pairs also differ in model;
    - **B0** (added): 300 random pairs of *different* held-out investigations (different topic, almost surely different behaviour). This separates "learned behaviour" from "just ignores topic".
- **C. Clustering:** 178 held-out Qwen3-8B responses (100 test investigations + every Qwen record in the pair set; 54 hand-labelled). HDBSCAN (min cluster size 5), noise share, AMI with the hand labels; UMAP before / after; representative records per cluster in `clusters.txt`.

## Prompt

*Research question: can contrastive fine-tuning on CHIVE's counterfactual experiments produce transcript embeddings that capture assistant behaviour rather than conversational topic, including on unseen scenarios? An initial feasibility experiment; lightweight, modular, reproducible; no additional generative LLM calls.*
1. *Data: ~200–500 Qwen3-8B WildChat investigations; inspect the schema first; extract prompts, completions, counterfactuals, verdicts and IDs; filter unreliable verification and too few positives/negatives; split by investigation before building triplets.*
2. *Triplets within each investigation: anchor and positive show the behaviour; hard negative from the same investigation without it, preferring the same or a minimally edited prompt; don't treat different investigations as different behaviours; ~2,000–5,000 triplets.*
3. *Fine-tune all-MiniLM-L6-v2 with a cosine triplet loss (margin 0.2, lr 2e-5, 1–3 epochs, batch 32); response only first, then with context; inspect truncation.*
4. *Baselines: frozen MiniLM, INSTRUCTOR conditioned on behaviour, fine-tuned MiniLM.*
5. *Evaluate: A within-investigation discrimination on held-out investigations; B ~50–100 hand-built pairs (same behaviour/different topic vs different behaviour/same topic), the most important evaluation; C HDBSCAN + UMAP with cluster inspection and noise share.*
6. *Deliverables: scripts, statistics, example triplets, baseline comparison, before/after plots, short report.*

Follow-ups during the run:
- the diagnostic training runs (lr 1e-4, 512 tokens), selected on val;
- the B0 random-pair comparison, added to tell "behaviour learned" apart from "topic ignored".

## Results

**Training** (val triplet accuracy; frozen = epoch 0)

| run | frozen | best epoch | val acc (kept) | train acc, last epoch |
|---|---|---|---|---|
| spec: lr 2e-5, 256 tok, 3 ep | 0.476 | 2 | 0.508 | 0.524 |
| lr 2e-5, 512 tok, 3 ep | 0.476 | 2 | 0.492 | 0.489 |
| lr 1e-4, 256 tok, 5 ep | 0.476 | 4 | 0.538 | 0.887 |
| **lr 1e-4, 512 tok, 5 ep** (best on val) | 0.476 | 5 | **0.550** | 0.833 |
| context, spec | 0.224 | 2 | 0.226 | — |

**A. Within-investigation, 100 test investigations**

| model | triplet acc | acc, same-prompt negatives | cos(a, p) | cos(a, n) | separation |
|---|---|---|---|---|---|
| MiniLM frozen | 0.456 | 0.399 | 0.782 | 0.813 | −0.031 |
| MiniLM frozen (context) | 0.219 | 0.146 | 0.837 | 0.921 | −0.084 |
| INSTRUCTOR + behaviour instruction | 0.457 | 0.399 | 0.953 | 0.958 | −0.005 |
| MiniLM fine-tuned, spec | 0.492 | 0.455 | 0.949 | 0.941 | +0.008 |
| **MiniLM fine-tuned, best val** | **0.543** | **0.511** | 0.725 | 0.704 | **+0.021** |
| MiniLM fine-tuned, context | 0.245 | 0.182 | 0.994 | 0.994 | −0.000 |

**B. Cross-investigation pairs** (AUC that same-behaviour/different-topic pairs are more similar; 95% bootstrap CI)

| model | mean cos, same behaviour / diff topic | mean cos, diff behaviour / same topic (cross-model / model-matched) | mean cos, random pairs | **B1** vs diff behaviour, same topic (cross-model) | B2 vs diff behaviour, same prompt (model-matched) | **B0** vs random different-topic pairs |
|---|---|---|---|---|---|---|
| MiniLM frozen | 0.145 | 0.681 / 0.834 | 0.049 | 0.037 [0.003, 0.080] | 0.008 [0.000, 0.022] | **0.690 [0.594, 0.788]** |
| MiniLM frozen (context) | 0.105 | 0.896 / 0.955 | 0.087 | 0.001 [0.000, 0.006] | 0.000 | 0.587 [0.491, 0.685] |
| INSTRUCTOR + behaviour instruction | 0.749 | 0.937 / 0.965 | 0.729 | 0.062 [0.000, 0.147] | 0.044 [0.000, 0.105] | 0.571 [0.447, 0.699] |
| MiniLM fine-tuned, spec | 0.841 | 0.940 / 0.964 | 0.813 | 0.155 [0.068, 0.256] | 0.077 [0.027, 0.143] | 0.572 [0.454, 0.683] |
| **MiniLM fine-tuned, best val** | 0.501 | 0.635 / 0.703 | 0.407 | **0.364 [0.232, 0.494]** | **0.304 [0.197, 0.417]** | 0.596 [0.486, 0.700] |
| MiniLM fine-tuned, context | 0.990 | 0.999 / 1.000 | 0.990 | 0.015 [0.000, 0.044] | 0.010 | 0.496 [0.385, 0.598] |

**C. Clustering** (178 held-out responses; HDBSCAN, min cluster size 5)

| model | clusters | noise | AMI with hand labels (labelled, non-noise points) |
|---|---|---|---|
| MiniLM frozen | 3 | 61% | 0.37 |
| MiniLM frozen (context) | 0 | 100% | — |
| INSTRUCTOR + behaviour instruction | 2 | 74% | 0.50 |
| MiniLM fine-tuned, spec | 2 | 52% | 0.20 |
| MiniLM fine-tuned, best val | 2 | 92% | 0.46 |
| MiniLM fine-tuned, context | 2 | 81% | 0.34 |

AMI is computed on 5–20 labelled points and is very noisy. What the clusters are (from `clusters.txt`):
- **frozen:**
  - one cluster of Russian/Ukrainian translation outputs (4 of the "mistranslates" records + 4 others);
  - one of identity / title answers;
  - a large one (n=48) of creative writing and celebrity biographies, mixing stock-name, stereotype, instruction-ignoring and fabrication records.
- **fine-tuned (best val):**
  - the translation cluster again;
  - one small cluster (n=5) of short technical answers.
  - Everything else is noise.

![UMAP before and after](umap_before_after.png)

## Interpretation

- **Within investigations, fine-tuning learns a little, and mostly memorises.**
  - At the spec settings, held-out triplet accuracy goes from 0.456 to 0.492, and the model doesn't even fit its own training triplets (52%).
  - With a higher learning rate it fits training well (83–89%) but reaches only 0.54 on held-out investigations (0.51 with same-prompt negatives).
  - The reason is in the triplets: CHIVE's "behaviour" is an **investigation-specific content detail** (citing a particular book title, describing a density as peaked at the centre, adding stage directions to a script). The negative is a near-identical answer to the same prompt without that detail.
  - The only thing to learn is that investigation's detail, and it doesn't transfer. That holds even before truncation, which cuts 44–66% of responses.
- **Across investigations, fine-tuning reduces topic sensitivity but doesn't add behaviour.**
  - On the spec's test (B1), frozen MiniLM scores 0.04: same-topic pairs are far more alike than same-behaviour pairs. The best fine-tuned model reaches 0.36 [0.23, 0.49]. That's a large relative gain, but still below 0.5, so topic still wins. The model-matched version (B2) shows the same (0.008 → 0.30), so it isn't a model-identity effect.
  - The control B0 explains the gain. Against random *different-topic* pairs, same-behaviour pairs are most distinguishable with **frozen** MiniLM (0.69). Fine-tuning *lowers* that to 0.57–0.60 (CIs overlap, so call it no improvement).
  - So fine-tuning made answers to the same prompt less alike (cosine 0.83 → 0.70) without making same-behaviour answers to *different* prompts any more alike. It learned "same prompt ≠ similar", which is topic suppression, not behaviour.
- **What frozen MiniLM does capture is genre, not behaviour.** Its B0 of 0.69 and its clusters come from same-behaviour pairs that share a surface form: two Cyrillic translation outputs, two JSON tool calls, two stories with stock names. Behaviour types without a shared form (ignores an instruction, repeats a rejected answer, fabricates a fact) don't group with any model.
- **INSTRUCTOR conditioned on behaviour** behaves like frozen MiniLM on every test (B1 0.06, B0 0.57), consistent with 25: its instruction doesn't steer on these texts.
- **Adding context makes everything worse.** The shared last user turn fills most of the 256-token window, so answers to one prompt become near-identical (cosine 0.92–0.99), and the context-trained model collapses (all cosines about 0.99).
- **Success criterion: not met.** Fine-tuning on CHIVE's counterfactual triplets doesn't improve cross-investigation behavioural similarity over pretrained embeddings. Its one gain (less topic sensitivity) leaves behaviour similarity at or below frozen MiniLM.

**Limitations**
- **Sample size:** the B set has 33 + 32 pairs, so CIs are ±0.1–0.15.
- **One labeller:** the hand labels come from one reading of the behaviour summaries, and behaviour types are coarse.
- **B1 confound:** B1 pairs also differ in model (handled with B2).
- **Truncation:** MiniLM reads 256–512 tokens; 44–66% of responses are cut.
- **Scale:** one seed, one encoder, 350 training investigations.
- **No scenario metadata** for WildChat, so held-out investigations can still share broad topics (many "write a bio of actress X" prompts) with training ones.

**Failure modes seen**
- Under-fitting at the spec learning rate.
- Memorisation at higher learning rates.
- Representation collapse with context (cosines ≈ 0.99).
- Clusters driven by genre or language rather than behaviour.
- HDBSCAN calling 50–100% of points noise.

**Is further investigation justified?** Not of this exact supervision signal. Within-investigation counterfactual pairs teach *which detail* each investigation is about, and those details are idiosyncratic. A behaviour-level embedding needs supervision that links investigations: positives drawn from *different* investigations that share a behaviour type. Possible sources:
- CHIVE's cause tags or hand/LLM behaviour labels;
- the investigator's mechanism text (16 showed it carries cause);
- a summary-based label, as the brief anticipated for a later stage.

Counterfactual pairs could still serve as *hard negatives* inside that setup, to stop the model from leaning on topic. That's the one useful effect seen here (B1/B2 up from about 0 to about 0.3).
