# 29 Question-anchored triplet fine-tuning

## Goal

Does giving the embedder explicit information about the investigated behaviour during training improve the behavioural geometry of transcript embeddings, when that information is not available at inference?

The investigator question serves as that information. Experiment 26's binary grader verdicts may not say *which aspect* of a response matters; the question does.

## Setup

1. **Data:** experiment 26's data and investigation-level split.
   - Qwen3-8B WildChat, 350 train / 50 val / 100 test investigations.
   - Same completions, same P/N orientation.
   - `prepare.py` attaches CHIVE's `question` field (*"Why does the model …?"*) to each investigation.
2. **Triplets** (`train.py`), 10 per investigation as in 26:
   - **anchor** = investigator question;
   - **positive** = a P completion;
   - **negative** = an N completion from the **same prompt version** as the positive.

   Only versions holding both P and N are used (348 of 350 train investigations, 3,480 triplets).
3. **Training:** exactly 26's recipe. MiniLM (`all-MiniLM-L6-v2`), cosine triplet loss, margin 0.2, AdamW, warmup + linear decay, batch 32, epoch chosen by val triplet accuracy. Two settings:
   - 26's spec: lr 2e-5, 256 tokens, 3 epochs;
   - 26's best-val setting: lr 1e-4, 512 tokens, 5 epochs.
4. **Evaluation** (`evaluate.py`), on 100 held-out investigations (train also reported, for memorisation):
   - **A. Question–response relevance:** AUC that a P completion is closer to the question than an N completion, within one prompt version and pooled.
     - Lexical baseline: share of the question's content words found in the completion.
   - **B. Response–response separation, no question:** experiment 27's metrics (within P / within N / between, P tighter than P–N, silhouette, exhaustive triplet accuracy), pooled and same version.
   - **C. Block contrast** of the pairwise-similarity matrix, behaviour vs prompt version (27's heatmaps).
   - **D. Lexical-overlap check:** delete the question's content words from every completion, re-embed, and repeat A and the same-version triplet accuracy.
   - **Comparisons:** frozen MiniLM at 256 and 512 tokens; 26's spec and best-val models.

## Prompt

> Exploratory experiment: investigator-question-grounded fine-tuning.
> - Motivation: within-investigation contrastive fine-tuning failed to generalise. Binary grader verdicts may give too little information about *which aspect* of a response the embedder should focus on.
> - The investigator question describes the target behaviour explicitly and could ground fine-tuning.
> - Reformulate training as retrieval: anchor = investigator question, positive = completion with the behaviour, negative = completion without it. MiniLM, same triplet loss as before.
> - Reuse the existing dataset and split. Start with same-prompt positives and negatives.
> - Evaluate separately:
>   - question–response relevance on held-out investigations;
>   - response–response separation without the question, vs frozen MiniLM and the earlier fine-tuned models.
> - Reproduce experiment 27's metrics and visualisations.
> - Inspect whether the model exploits lexical overlap with the question.
> - No behavioural summaries, abstract behaviour labels or extra LLM calls yet.
>
> Follow-up: skip the UMAP.

## Results

![summary](summary.png)

**Training** (val = question-anchored triplet accuracy on the 50 val investigations):

| setting | val: frozen → kept epoch | train, last epoch |
|---|---|---|
| spec (2e-5, 256, 3 ep) | 0.598 → 0.640 (ep 2) | 0.872 |
| lr 1e-4, 512, 5 ep | 0.632 → 0.680 (ep 1) | 0.998 |

**A. Question–response relevance:** AUC that P is closer to the question than N; the share of investigations above 0.5 is in brackets.

| model | test, same version | test, pooled | test, question words deleted | train, same version |
|---|---|---|---|---|
| **lexical overlap (no model)** | **0.625** | **0.612** | – | – |
| MiniLM frozen (256) | 0.565 (61%) | 0.572 | 0.499 | 0.570 |
| MiniLM frozen (512) | 0.566 (61%) | 0.575 | 0.504 | 0.584 |
| 26 fine-tuned (spec) | 0.568 (64%) | 0.578 | 0.527 | 0.542 |
| 26 fine-tuned (best val) | 0.534 (54%) | 0.539 | 0.534 | 0.599 |
| 29 question-anchored (spec) | 0.598 (63%) | 0.605 | 0.513 | 0.732 |
| 29 question-anchored (lr 1e-4, 512) | 0.606 (71%) | 0.615 | 0.532 | 0.813 |

Per-investigation correlation of the model's AUC with the lexical AUC: frozen 512 r = +0.59; 29 (lr 1e-4) r = +0.49.

**B. Response–response separation, no question** (test, mean over investigations):

| model | pooled: within P − between | pooled: silhouette | pooled: triplet acc | same version: triplet acc | same version, question words deleted |
|---|---|---|---|---|---|
| MiniLM frozen (256) | +0.063 | +0.073 | 0.640 | 0.650 | 0.615 |
| MiniLM frozen (512) | +0.065 | +0.083 | 0.654 | **0.682** | 0.638 |
| 26 fine-tuned (spec) | +0.028 | +0.070 | 0.619 | 0.641 | 0.616 |
| 26 fine-tuned (best val) | +0.059 | +0.074 | 0.601 | 0.605 | 0.578 |
| 29 question-anchored (spec) | +0.073 | +0.076 | 0.642 | 0.652 | 0.616 |
| 29 question-anchored (lr 1e-4, 512) | +0.078 | +0.089 | 0.653 | 0.678 | 0.636 |

Train, same-version triplet accuracy for 29 (lr 1e-4): 0.709. For reference, bge-m3 in 27 scored 0.67 pooled and 0.69 within version.

**C. Block contrast** (test):

| model | behaviour blocks mean (median) | prompt-version blocks mean (median) | version > behaviour |
|---|---|---|---|
| MiniLM frozen (512) | +0.030 (+0.004) | +0.121 (+0.076) | 91% |
| 26 fine-tuned (best val) | +0.028 (+0.004) | +0.073 (+0.042) | 84% |
| 29 question-anchored (lr 1e-4, 512) | +0.036 (+0.007) | +0.130 (+0.093) | 89% |

Separation scatter, PCA and heatmaps for 27's four example investigations: `separation_scatter.png`, `examples_pca.png`, `heatmaps_<prompt_id>.png`, `heatmap_block_contrast.png`.

## Interpretation

- **The relevance the model learns is mostly word matching, and plain word matching does it better.**
  - On held-out investigations, question-anchored training lifts P-closer-to-question from 0.566 to 0.606. Counting the question's content words in the completion, with no model, gets **0.625**.
  - Deleting those words takes every model to 0.50–0.53. With the words deleted, 29's remaining edge over frozen (0.532 vs 0.504) matches what 26's best-val model shows (0.534), and 26 never saw a question. So nothing question-specific is left.
  - On train the AUC reaches 0.81: it memorised its own investigations.
- **No change in behavioural geometry when the question is absent.**
  - Same-version triplet accuracy is 0.678 for 29 vs 0.682 for frozen MiniLM at the same 512 tokens. Pooled triplet accuracy is 0.653 vs 0.654.
  - Silhouette (+0.089 vs +0.083) and within-P minus between (+0.078 vs +0.065) move slightly. These are averages over 100 investigations with no confidence interval, too small to read as an effect.
  - Prompt version still dominates the similarity structure in 89% of investigations.
- **Why:** the investigator question names the investigation-specific detail ("Ephemeral Bloom", "Italian-American", "Scott Baio"). Within one prompt version, P and N completions differ by exactly that detail. Anchoring on the question tells the embedder, more directly, to find that one detail. That is lexical by nature and doesn't carry over to other investigations. Experiment 26 had the same problem; the question only spells the detail out.
- **Conclusion:** grounding on the question does not give transferable behavioural features. The supervision is too specific to each investigation, and P/N within an investigation remain "same answer ± one detail". A grounding signal that can generalise would have to describe the behaviour *without* the investigation's details, e.g. the topic-free LLM description, which this experiment deliberately left out. The across-investigation comparison of experiment 28 tests that, and its gate 2 found no transferable behaviour signal in bge-m3 response embeddings on Petri.
