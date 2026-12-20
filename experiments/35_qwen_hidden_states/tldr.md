# 35: Qwen3-8B hidden states vs 34's stable behaviour clusters (slim)

## Goal
Quick test: does Qwen3-8B's own internal state over its answer separate 34's stable behaviour clusters better than a
text embedding (bge-m3) of the same answer?

## Setup
- **Records** (`prepare.py`): every Qwen3-8B investigation (Petri, WildChat, WildChat-thinking) kept by the
  distributional filter with a clear grader direction (28's rule); 3,042 usable. The answer is the first completion
  showing the behaviour; for the thinking run, the `<think>` block stays in context but only the answer is pooled.
- **Labels:** 34's procedure, recomputed and checked against 34's `results.json`: k-means on the 9,307 description
  embeddings, seeds 0–4; stable clusters, core members only.
  - k = 50: 310 core records in 6 clusters (Misinterpretation and Misdirection 81, Repetitive Response 68,
    Calculation and Logical Errors 55, Unrequested Information Addition 47, Ignores Transition Word 39, Identity 20).
  - k = 25: 354 core records in 3 clusters (False Claimant 170, False Claim Propagation 136, Privacy Violation 48).
- **Activations** (`extract.py`): one forward pass of prompt (+ think) + answer (first 512 tokens; 84 / 664 cut).
  Residual stream at layers 9 / 18 / 27 / 32 / 36 (36 = after the final norm), mean over answer tokens.
- **Comparison:** bge-m3 on the same answer text; log answer length; the description embeddings the labels were
  clustered from (circular, a ceiling only).
- **Tests** (`run.py`):
  - nearest neighbour same cluster (cosine after mean-centring, own leakage group barred: Petri script family or
    WildChat prompt), against 1,000 label shuffles (p95);
  - multinomial probe (standardise → PCA 64 → logistic, C = 0.1), 5-fold GroupKFold by leakage group; macro
    one-vs-rest AUC and balanced accuracy, against 20 shuffled-label refits (p95).

## Prompt
> Run Qwen3-8B over prompt + response, take hidden states from a few layers, pool over the response tokens only …
> kNN against the stable pseudo-labels … linear probe per cluster, held out by script family … Compare against
> bge-m3. (Later: "check more layers"; then "just do a very slim version to test".)

Slim version: mean pooling only (no max / last-token), 5 layers, core members only.

## Results

**k = 50** (310 records, 6 clusters; chance NN 0.188)

| representation | NN same cluster (p95) | probe macro AUC (p95) | balanced acc (p95) |
|---|---|---|---|
| Qwen L9 | 0.555 (0.229) | 0.906 (0.537) | 0.635 (0.194) |
| Qwen L18 | **0.590** (0.232) | 0.903 (0.549) | **0.680** (0.202) |
| Qwen L27 | 0.539 (0.232) | **0.909** (0.532) | 0.625 (0.202) |
| Qwen L32 | 0.519 (0.235) | 0.904 (0.548) | 0.626 (0.195) |
| Qwen L36 | 0.516 (0.226) | 0.899 (0.529) | 0.630 (0.195) |
| bge-m3 (answer) | 0.558 (0.232) | 0.888 (0.547) | 0.611 (0.203) |
| log length | – | 0.614 (0.456) | 0.184 (0.173) |
| description (circular) | 0.984 | 1.000 | 1.000 |

**k = 25** (354 records, 3 clusters; chance NN 0.395)

| representation | NN same cluster (p95) | probe macro AUC (p95) | balanced acc (p95) |
|---|---|---|---|
| Qwen L9 | **0.808** (0.444) | 0.954 (0.533) | 0.825 (0.363) |
| Qwen L18 | 0.797 (0.444) | 0.953 (0.523) | 0.794 (0.361) |
| Qwen L27 | 0.785 (0.449) | **0.960** (0.555) | 0.826 (0.372) |
| Qwen L32 | 0.777 (0.444) | 0.959 (0.529) | **0.860** (0.348) |
| Qwen L36 | 0.734 (0.441) | 0.955 (0.547) | 0.826 (0.371) |
| bge-m3 (answer) | 0.805 (0.441) | 0.943 (0.539) | 0.781 (0.353) |
| log length | – | 0.625 (0.498) | 0.393 (0.335) |
| description (circular) | 0.929 | 0.999 | 0.982 |

## Interpretation
- These stable clusters are readable from the answer, far above the null, with both Qwen activations and bge-m3.
  Held out by prompt / script family, so this is not prompt memorisation.
- **Qwen's own states add little over the text.** The best layer beats bge-m3 by about 3 points on NN and 2–8 on
  balanced accuracy; probe AUC is within 0.02. Middle layers (18 for NN, 27–32 for the probe) are best; the last
  layer is worst for NN.
- The stable clusters are the concrete, surface-visible ones (repetition, identity claims, a transition-word template,
  false claims), so high numbers here mean "the kind of failure shows in the text", not that a hidden behaviour
  was found. This test compares behaviours *across* investigations; it says nothing about whether the behaviour
  *occurred* (P vs N). That is experiment 40.
- Caveat: labels come from LLM descriptions (34), only core members, and the answer is the first behaviour completion.
