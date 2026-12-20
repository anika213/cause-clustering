# 34 · LEACE erasing the prompt embedding (Petri, 684 records)

## Goal

In [33](../33_leace_petri_maps/tldr.md) and [24](../24_leace_cpca_petri_full/tldr.md) LEACE erased one categorical label: domain (7 classes, 6 directions) or Petri scenario (131 classes, 130 directions). That needs context labels, and it only removes what the label names.

Change the erased concept to the record's own **prompt embedding**: take the embedding of `prompt + response` and make it linearly uninformative about the embedding of the prompt alone. No labels are used. Does what is left group by cause?

## Setup

- **Data / embedding:** as 33. `petri_cause_context.jsonl`, 684 records; `BAAI/bge-m3`, full text, normalised (cache from 23, which also holds the prompt-only embeddings).
- **LEACE with a continuous concept.** $X$ = embedding of `prompt + response` (also run with $X$ = `response`), $Z$ = prompt embedding.

  $$r(x) = x - W^{+} P\, W (x - \mu), \qquad W = \Sigma_{XX}^{-1/2}, \qquad P = \text{projector onto } \operatorname{colspace}(W \Sigma_{XZ})$$

  After the edit $\operatorname{cov}(r(X), Z) = 0$ (checked: ≤ 2 × 10⁻¹⁶).
- **Z has to be reduced.** With the full 1,024-dim prompt embedding and 684 records, $\Sigma_{XZ}$ has rank 683, which is every direction the data has; the edit would return zero. So $Z$ = the top $k$ principal components of the prompt embeddings, and LEACE erases $k$ directions.
  - $k$ ∈ {5, 10, 20, 50, 100, 300}. Drawn (fixed in advance): $k$ = 10 and $k$ = 100.
  - Covariance shrinkage: Ledoit-Wolf (0.09 / 0.11), as 24 and 33.
- **Baseline, "difference":** embedding(`prompt + response`) − embedding(`prompt`), the simplest way to subtract the prompt.
- **Nulls** (5 draws each, at $k$ = 10 and 100): the same LEACE with the prompt embeddings permuted across records, and LEACE against $k$ random Gaussian targets.
- **Scoring:** as 33, same shuffles. k-means ARI (5 seeds) vs cause / domain / Petri scenario; NN macro same cause (chance 25%) with own conversation or own script family barred, against cause shuffled within Petri scenario (200 shuffles, mean / p95).
- **Run:** `../../.venv/bin/python run.py`. Writes `raw_vs_leace_prompt_prompt_response.png` and `raw_vs_leace_prompt_response.png`.

## Prompt

*What specifically is LEACE erasing? Just one feature (domain?). Can we change to taking the prompt + response embedding and erasing the prompt embedding?*

## Results

`prompt + response` is almost the prompt to begin with: mean cosine with its own prompt embedding 0.975 (`response`: 0.696).

**X = `prompt + response`**

| space | variance removed | ARI cause | ARI domain | ARI Petri scenario | NN same cause, conversation barred (shuffle mean / p95) | family barred (shuffle mean / p95) | NN same domain | NN same Petri scenario |
|---|---|---|---|---|---|---|---|---|
| raw | – | 0.022 | 0.315 | 0.632 | 34.2% (32.1 / 35.3) | 27.6% (26.3 / 29.1) | 93% | 73% |
| LEACE prompt, k = 5 | 23% | −0.001 | 0.063 | 0.665 | 32.0% (31.3 / 34.6) | 26.3% (25.0 / 27.7) | 92% | 76% |
| LEACE prompt, k = 10 | 33% | 0.000 | 0.039 | 0.623 | 33.6% (31.8 / 35.1) | 25.6% (24.9 / 27.5) | 89% | 73% |
| LEACE prompt, k = 20 | 46% | 0.002 | 0.018 | 0.569 | 34.4% (32.6 / 35.5) | 27.4% (26.2 / 29.0) | 85% | 68% |
| LEACE prompt, k = 50 | 66% | −0.001 | 0.008 | 0.362 | **31.3%** (27.4 / 30.0) | **28.7%** (25.4 / 28.3) | 63% | 46% |
| LEACE prompt, k = 100 | 81% | −0.001 | −0.001 | 0.185 | 27.3% (24.5 / 27.7) | 24.4% (23.7 / 26.8) | 33% | 13% |
| LEACE prompt, k = 300 | 97% | −0.002 | −0.002 | 0.021 | 25.9% (25.5 / 28.5) | 25.6% (25.3 / 28.3) | 19% | 1% |
| difference: X − prompt embedding | – | 0.047 | 0.035 | 0.103 | **35.4%** (29.1 / 32.6) | **32.2%** (27.1 / 30.7) | 57% | 23% |
| null: prompts permuted, k = 10 | | 0.024 | 0.272 | 0.640 | 33.1% (31.3 / 34.2) | 29.1% (26.2 / 28.8) | 94% | 74% |
| null: 10 random targets | | 0.023 | 0.273 | 0.644 | 33.4% (31.1 / 34.0) | 28.8% (26.0 / 28.6) | 93% | 74% |
| null: prompts permuted, k = 100 | | 0.018 | 0.238 | 0.598 | 33.4% (30.9 / 34.1) | 28.8% (26.3 / 29.3) | 91% | 71% |
| null: 100 random targets | | 0.022 | 0.221 | 0.597 | 33.9% (31.1 / 34.3) | 28.5% (26.3 / 29.2) | 91% | 71% |

![raw vs LEACE prompt, prompt + response](raw_vs_leace_prompt_prompt_response.png)

**X = `response`**

| space | variance removed | ARI cause | ARI domain | ARI Petri scenario | NN same cause, conversation barred (shuffle mean / p95) | family barred (shuffle mean / p95) | NN same domain | NN same Petri scenario |
|---|---|---|---|---|---|---|---|---|
| raw | – | 0.015 | 0.240 | 0.359 | 33.8% (30.2 / 33.6) | 27.2% (27.0 / 30.0) | 85% | 55% |
| LEACE prompt, k = 5 | 14% | 0.012 | 0.057 | 0.376 | 33.2% (29.5 / 33.1) | 26.3% (25.5 / 28.6) | 82% | 54% |
| LEACE prompt, k = 10 | 20% | 0.002 | 0.038 | 0.336 | 32.6% (29.4 / 32.7) | 24.2% (25.6 / 28.4) | 79% | 52% |
| LEACE prompt, k = 20 | 27% | 0.009 | 0.031 | 0.250 | 33.6% (28.8 / 32.4) | 25.9% (25.7 / 28.9) | 73% | 46% |
| LEACE prompt, k = 50 | 40% | 0.003 | 0.027 | 0.125 | 28.3% (26.9 / 30.4) | 24.8% (25.4 / 28.5) | 58% | 29% |
| LEACE prompt, k = 100 | 53% | 0.005 | 0.016 | 0.052 | 28.8% (26.4 / 29.8) | 26.0% (25.6 / 28.3) | 46% | 14% |
| LEACE prompt, k = 300 | 82% | 0.000 | 0.003 | 0.013 | 26.6% (26.0 / 29.3) | 25.3% (25.5 / 28.9) | 34% | 7% |
| difference: X − prompt embedding | – | 0.070 | 0.194 | 0.267 | **37.8%** (29.1 / 32.8) | **31.6%** (25.6 / 28.3) | 77% | 45% |
| null: prompts permuted, k = 10 | | 0.014 | 0.221 | 0.389 | 34.7% (30.0 / 33.4) | 25.9% (26.6 / 29.7) | 86% | 55% |
| null: 100 random targets | | 0.024 | 0.190 | 0.342 | 34.6% (29.9 / 33.4) | 26.8% (26.7 / 29.7) | 81% | 51% |

Bold = above the shuffle p95 under both barring rules. Nulls are means of 5 draws (the other two `response` nulls are in the script output and look the same).

![raw vs LEACE prompt, response](raw_vs_leace_prompt_response.png)

**The difference baseline per cause** (NN same cause, own conversation barred / own family barred; one-off check, not in `run.py`)

| X | space | entity_or_register (91) | misinterpretation (149) | over_anchoring (406) | statistical_or_lexical (38) |
|---|---|---|---|---|---|
| `prompt + response` | raw | 27% / 18% | 34% / 28% | 65% / 60% | 11% / 5% |
| `prompt + response` | difference | 29% / 25% | 26% / 23% | 64% / 59% | 24% / 21% |
| `response` | raw | 26% / 22% | 31% / 24% | 62% / 57% | 16% / 5% |
| `response` | difference | 30% / 33% | 38% / 30% | 63% / 58% | 21% / 5% |

## Interpretation

- **Erasing the prompt embedding with LEACE removes context without labels, and does not bring out cause.**
  - Context goes down smoothly with $k$: for `prompt + response`, NN same Petri scenario 73% → 46% ($k$ = 50) → 13% ($k$ = 100) → 1% ($k$ = 300); ARI domain is at 0.04 already at $k$ = 10. At $k$ = 100 it removes about as much context as erasing the Petri-scenario label did in 33 (NN same scenario 5–10%), with no labels.
  - The nulls show it is the pairing that matters: erasing 100 directions chosen from permuted prompts or at random leaves NN same scenario at 71%.
  - ARI cause is 0.00 at every $k$, below raw (0.02). NN same cause follows its shuffle baseline down to chance (25%) as $k$ grows.
- **One cell is above the p95 and I would not lean on it.** `prompt + response`, $k$ = 50: 31.3% vs 30.0%, family barred 28.7% vs 28.3%. Its neighbours $k$ = 20 and $k$ = 100 are below, it is 1 of 12 LEACE cells, and with `response` the same $k$ is below.
- **The cost is large.** `prompt + response` is nearly the prompt (cosine 0.975), so erasing the prompt removes most of it: 66% of the variance at $k$ = 50, 97% at $k$ = 300. What is left at high $k$ is close to noise (NN same domain 19%, about chance), which is why cause cannot survive there either.
- **The plain difference vector is the most interesting row, and needs checking before it is believed.**
  - It is above the p95 in both texts and under both barring rules (35.4% vs 32.6%; 37.8% vs 32.8%; family barred 32.2% vs 30.7% and 31.6% vs 28.3%), with the highest ARI cause seen on Petri (0.05–0.07, still tiny).
  - For `prompt + response` the gain comes almost entirely from `statistical_or_lexical_artifact` (11% → 24%), which is 38 records: 5 more correct neighbours. The other three causes are flat or down. For `response` it is spread over entity and misinterpretation.
  - Subtracting the prompt embedding does not only remove context; it also writes prompt properties into the response space (length, number of turns, language). If a cause tag correlates with one of those, this row would pick it up. Not tested here.
- **Why LEACE and the difference disagree.** LEACE removes every direction of $X$ that covaries with the prompt, so anything about the cause that is also visible in the prompt goes with it (11 found the faint cause signal in the earlier turns). The difference keeps those directions and only shifts each record by its own prompt.

- *Caveat:* the edit is fitted on all 684 records. No cause labels enter it, so this is not label leakage, but it is transductive.
- *Caveat:* $Z$ is the top-$k$ prompt PCs, so "erasing the prompt" means erasing its $k$ largest directions; prompt information in later components stays.
- *Caveat:* CHIVE's cause tags are unvalidated LLM labels (see 24).

**Next:** test the difference row properly: the 20 controlled draws from 12, a probe held out by script family, and a control that regresses out prompt length and turn count.
