# 40: linear probes on Qwen3-8B activations, P vs N within one investigation

## Goal
Fast pass/fail: do a local LLM's activations separate completions *with* the behaviour (P) from completions *without*
it (N) of the same prompt, better than a text embedding (bge-m3) and length? Topic is held constant by
construction. Kill criterion: held-out within-investigation AUROC not clearly above both bge-m3 and length at any
layer.

## Setup
- **Reader:** Qwen3-8B (`Qwen/Qwen3-8B`, bf16). The spec asked for a small Gemma with Gemma Scope SAEs
  (`google/gemma-scope-2-4b-it` exists: residual SAEs at layers 9 / 17 / 22 / 29), but Gemma is gated and this
  machine has no Hugging Face login. The SAE part was dropped ("just use linear probes"), so Qwen3-8B was used: it
  wrote these completions, is cached, and is the model of exp 26/27.
- **Data:** `qwen3_8b_wildchat_eval`, investigations with a clear grader direction (28's rule; screening says which
  verdict means behaviour) and ≥ 3 P and ≥ 3 N baseline completions of the original prompt: **1,033 investigations**.
  Up to 5 P + 5 N per investigation (seed 0): **10,210 completions** (51% P). None start with `<think>`.
- **Behaviour labels:** 34's stable-cluster cores (via `data/derived/35/labels.npz`). In this run only 3 have enough
  investigations: **False Claimant** (k = 25, 77; "easy"), **Misinterpretation and Misdirection** (k = 50, 34; vague,
  "hard"), **Unrequested Information Addition** (k = 50, 21). There is no sycophancy cluster in 34's stable cores.
  The other 901 investigations are used only in the **pooled** task (one behaviour-agnostic P-vs-N direction).
- **Activations** (`extract.py`): chat template without thinking, prompt (last 6,000 tokens) + completion (first 512
  tokens); residual stream at layers 9 / 18 / 27 (25 / 50 / 75 % of 36); **mean and max** over completion tokens only;
  one batched forward pass per investigation; cached to `data/derived/40/acts.npz`.
- **Baselines:** bge-m3 embedding of the completion (same probes), log completion length, 6 format flags
  (tool call, code fence, markdown header, list, bold, mostly non-ASCII).
- **Probes** (`run.py`):
  - every representation is centred within its investigation (label-free; removes the shared prompt), then
    standardised on the training fold;
  - **difference of means:** w = mean over training investigations of (mean P − mean N);
  - **logistic:** PCA 64 (training fold) → class-balanced L2 logistic, C = 1 (batched Newton, matches sklearn to 4e-8);
  - 5-fold GroupKFold by WildChat prompt; metric = mean over held-out investigations of the P-vs-N AUROC;
  - **null:** P/N shuffled within each investigation, full refit, 200 shuffles, p95.
- **Specificity:** each behaviour's held-out direction scores the centred P completions of all 3 behaviours' held-out
  investigations; AUROC own-behaviour P vs other-behaviour P; null = 200 permutations of the investigations'
  behaviour labels (no refit).

## Prompt
> Exps 35 & 36: baby tests of probes and SAEs on a small reader model … do a small local LLM's activations carry
> behaviour separately from topic? … Contrast pairs: inside each investigation … P = grader verdict yes, N = no …
> Exp 35: probes (supervised) … difference-of-means direction … logistic probe … held-out P-vs-N AUROC … compare with
> bge-m3 … length baseline … behaviour specificity … per layer and per pooling method. Kill criterion: …

Follow-ups: "the numbers are outdated for experiments" (so this is 40), "ignore the SAE experiment, just use linear
probes", "do qwen".

## Results

Held-out within-investigation AUROC (P vs N), shuffle p95 in brackets. **Bold** = best per task.

| representation | pooled (1,033) diff / logistic | false claim (77) diff / logistic | misinterpretation (34) diff / logistic | unrequested addition (21) diff / logistic |
|---|---|---|---|---|
| Qwen L9 mean | 0.520 / 0.526 (0.51) | 0.594 / 0.538 (0.55) | **0.612** / 0.574 (0.56) | 0.647 / 0.645 (0.58) |
| Qwen L9 max | 0.491 / 0.507 (0.51) | 0.578 / 0.552 (0.55) | 0.544 / 0.440 (0.56) | 0.633 / 0.643 (0.58) |
| Qwen L18 mean | 0.530 / 0.537 (0.51) | **0.638** / 0.592 (0.55) | 0.545 / 0.544 (0.56) | 0.693 / 0.677 (0.58) |
| Qwen L18 max | 0.526 / 0.526 (0.51) | 0.587 / 0.614 (0.54) | 0.604 / 0.495 (0.56) | 0.666 / 0.701 (0.59) |
| Qwen L27 mean | 0.539 / 0.532 (0.51) | 0.589 / 0.586 (0.55) | 0.489 / 0.506 (0.56) | **0.713** / 0.657 (0.58) |
| Qwen L27 max | 0.516 / 0.531 (0.51) | 0.542 / 0.559 (0.55) | 0.561 / 0.486 (0.56) | 0.628 / 0.660 (0.58) |
| **bge-m3** | **0.542** / 0.531 (0.51) | 0.623 / 0.590 (0.54) | 0.477 / 0.537 (0.57) | 0.702 / 0.671 (0.59) |
| length | 0.491 (0.51) | 0.521 (0.54) | 0.529 (0.55) | 0.594 (0.58) |
| format flags | 0.501 (0.51) | 0.500 (0.52) | 0.488 (0.55) | 0.500 (0.50) |

Best Qwen vs best bge-m3: pooled 0.539 vs 0.542; false claim 0.638 vs 0.623; misinterpretation 0.612 vs 0.537;
unrequested addition 0.713 vs 0.702.

![AUROC by representation](auroc.png)

(Each panel has its own x-range; dashed line = best bge-m3.)

**Specificity** (does behaviour A's direction score A's P completions above the other two behaviours' P?), AUROC with
null p95. Only a few cells pass, none consistently across layers or methods:

| representation | false claim diff / log | misinterpretation diff / log | unrequested addition diff / log |
|---|---|---|---|
| Qwen L9 mean | 0.532 / 0.486 (0.54) | 0.578 / 0.489 (0.54 / 0.57) | 0.562 / 0.555 (0.55) |
| Qwen L18 mean | 0.544 / 0.546 (0.54 / 0.55) | 0.549 / 0.522 (0.54 / 0.57) | 0.595 / 0.570 (0.55) |
| Qwen L18 max | 0.525 / 0.546 (0.55) | 0.600 / 0.526 (0.55) | 0.517 / 0.549 (0.56 / 0.57) |
| Qwen L27 mean | 0.524 / 0.514 (0.54) | 0.506 / 0.504 (0.54 / 0.59) | 0.633 / 0.566 (0.55) |
| bge-m3 | 0.560 / 0.527 (0.53 / 0.54) | 0.520 / 0.539 (0.54) | 0.584 / 0.572 (0.56) |

## Interpretation
- **Kill criterion met.** Within an investigation, Qwen's own activations tell P from N no better than bge-m3 on
  the completion text. The best Qwen cell beats the best bge-m3 cell by 0.00–0.02 in three of four tasks. The
  exception, misinterpretation (0.612 vs 0.537), is one cell out of 12 on 34 investigations; its neighbours are at the
  null (L18 0.545, L27 0.489), so it is likely a multiple-comparison winner.
- **The behaviour signal is weak overall.** The pooled behaviour-agnostic direction reaches only 0.54 (null 0.51):
  "a graded failure happened" is not one linear direction, which is expected since P means different things in
  different investigations. Per behaviour it is 0.6–0.7, and length alone gets 0.59 for unrequested additions
  (P completions are longer), so part of that one is length.
- **Mean pooling ≥ max pooling** in most cells; the middle layer (18) is the most consistent. Max pooling does not
  rescue behaviours that live in a few tokens.
- **Specificity is near chance:** a behaviour's direction barely prefers its own P completions over other behaviours'
  P. The directions mostly pick up "this completion is the odd one out for its prompt", not a behaviour-specific
  feature.
- **Caveats:**
  - P/N comes from CHIVE's instance-specific grader question (e.g. "does it concede the check was redundant?"), so
    some N completions still show the broader behaviour; this caps every method equally.
  - Labels are 34's LLM-description clusters, not alignment behaviours like sycophancy; the behaviour sets are small
    (21–77 investigations).
  - Reader is the 8B model that wrote the text, not a small Gemma; no SAE part.
- **Not done:** the probe-based search / behaviour-profile clustering (rank transcripts by score; cluster on W·h). With
  directions this weak and unspecific there is little to build on.
