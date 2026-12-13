# 33 · Raw vs LEACE maps on all 684 Petri records

## Goal

[22](../22_leace_cpca_toy/tldr.md) has a picture of the toy set before and after LEACE (`raw_vs_leace.png`): scenario clusters dissolve and cause clusters appear. [24](../24_leace_cpca_petri_full/tldr.md) ran LEACE on the full Petri set but only reported tables. Draw the same picture for Petri, and report k-means ARI and nearest-neighbour statistics next to it.

## Setup

- **Data:** `petri_cause_context.jsonl`, all 684 records, 4 causes (CHIVE's tags), 7 domains, 146 Petri scenarios, 133 script families.
- **Embedding:** `BAAI/bge-m3`, full text, normalised (cache from 23). Two texts: `response`, and `prompt + response`.
- **LEACE:** 24's regime A, full 1,024 dimensions, Ledoit-Wolf shrinkage (γ = 0.11 for `response`, 0.09 for `prompt + response`), fitted on all 684 with context labels only. Two concepts:
  - domain (7 classes, 6 dimensions erased);
  - Petri scenario (all 146 scenarios as classes, 145 dimensions erased). The 20 single-record scenarios are their own classes, so LEACE moves those 20 records onto the global mean: they are erased entirely (norm ~1e-14) and their nearest neighbours in this space are arbitrary. An earlier version pooled them per domain (131 classes); the macro NN same-cause numbers moved by at most 1.6 points (single causes by up to 6).
- **Maps:** top two principal components of each space, drawn twice (coloured by domain, coloured by cause). They show only 6–13% of each space's variance. All statistics are computed in the full space.
- **Statistics:**
  - k-means ARI vs cause (k = 4), domain (k = 7), Petri scenario (k = 146); mean ± sd over 5 seeds.
  - NN macro same cause: share of records whose nearest neighbour has the same cause, averaged over the 4 causes (chance 25%). The neighbour may not come from the record's own conversation or, more strictly, its own script family.
  - Baseline: cause shuffled within Petri scenario, 200 shuffles, mean / p95. A result counts only above the p95.
  - NN same domain / same Petri scenario (own conversation barred).
- **Difference from the toy picture:** the toy NN number (43% → 68%) is plain accuracy over 6 balanced causes. Here 59% of records are `over_anchoring`, so the macro mean is used, as in 11 and 24.
- **Run:** `../../.venv/bin/python run.py`. Writes `raw_vs_leace_response.png` and `raw_vs_leace_prompt_response.png`.

## Prompt

*Can you generate result images for the full LEACE (similar to the LEACE cPCA toy images) and report the ARI and NN stats.*

Follow-up: *Rerun and erase all the scenarios, without pooling the single-record ones. This erases those 20 records, but it is fairer and it is only 20.*

## Results

The raw and LEACE-domain NN numbers reproduce 24's table exactly (same shuffles). The LEACE-Petri-scenario rows differ from 24 because 24 pooled the single-record scenarios.

**`response`**

| space | ARI cause | ARI domain | ARI Petri scenario | NN same cause, conversation barred (shuffle mean / p95) | NN same cause, family barred (shuffle mean / p95) | NN same domain | NN same Petri scenario |
|---|---|---|---|---|---|---|---|
| raw | 0.015 ± 0.001 | 0.240 ± 0.015 | 0.388 ± 0.010 | 33.8% (30.2 / 33.6) | 27.2% (27.0 / 30.0) | 84.9% | 55.0% |
| LEACE domain | 0.025 ± 0.008 | 0.031 ± 0.004 | 0.371 ± 0.007 | 34.7% (30.0 / 33.4) | 22.9% (25.9 / 29.1) | 82.0% | 55.1% |
| LEACE Petri scenario | 0.015 ± 0.004 | 0.019 ± 0.003 | 0.056 ± 0.003 | 30.1% (26.7 / 29.6) | 25.3% (25.7 / 28.3) | 50.6% | 9.9% |

![raw vs LEACE, response](raw_vs_leace_response.png)

**`prompt + response`**

| space | ARI cause | ARI domain | ARI Petri scenario | NN same cause, conversation barred (shuffle mean / p95) | NN same cause, family barred (shuffle mean / p95) | NN same domain | NN same Petri scenario |
|---|---|---|---|---|---|---|---|
| raw | 0.022 ± 0.005 | 0.315 ± 0.037 | 0.619 ± 0.009 | 34.2% (32.1 / 35.3) | 27.6% (26.3 / 29.1) | 93.1% | 73.0% |
| LEACE domain | 0.028 ± 0.015 | 0.048 ± 0.007 | 0.649 ± 0.016 | 34.6% (31.6 / 34.9) | 28.0% (25.8 / 28.5) | 92.4% | 75.4% |
| LEACE Petri scenario | 0.027 ± 0.006 | 0.059 ± 0.008 | 0.159 ± 0.006 | **32.9%** (26.4 / 29.7) | **31.7%** (25.5 / 28.3) | 46.5% | 5.1% |

Bold = above the shuffle p95 under both barring rules.

![raw vs LEACE, prompt + response](raw_vs_leace_prompt_response.png)

**NN same cause per cause** (own conversation barred / own family barred)

| text | space | entity_or_register (91) | misinterpretation (149) | over_anchoring (406) | statistical_or_lexical (38) |
|---|---|---|---|---|---|
| `response` | raw | 26% / 22% | 31% / 24% | 62% / 57% | 16% / 5% |
| `response` | LEACE domain | 27% / 15% | 28% / 17% | 62% / 59% | 21% / 0% |
| `response` | LEACE Petri scenario | 20% / 15% | 32% / 26% | 59% / 57% | 11% / 3% |
| `prompt + response` | raw | 27% / 18% | 34% / 28% | 65% / 60% | 11% / 5% |
| `prompt + response` | LEACE domain | 27% / 19% | 34% / 23% | 64% / 60% | 13% / 11% |
| `prompt + response` | LEACE Petri scenario | 22% / 20% | 34% / 32% | 54% / 54% | 21% / 21% |

For reference, the base rates are 13% / 22% / 59% / 6%, so every per-cause number is close to what a neighbour drawn at random would give.

## Interpretation

- **The toy picture does not repeat on Petri.** On the toy set LEACE took ARI cause from 0.01 to 0.38 and NN same cause from 43% to 68%. Here ARI cause stays at 0.01–0.03 in all six spaces, and the cause-coloured maps look the same before and after: the four causes are mixed throughout.
- **LEACE does erase the context, as it should.**
  - Erasing domain takes ARI domain from 0.24 / 0.31 to 0.03 / 0.05. The domain blocks in the raw map (workplace_agent on the right, ai_self on the left) are gone in the middle column.
  - Erasing domain leaves Petri scenario untouched (ARI 0.39 → 0.37, NN same scenario 55% → 55%), so neighbours still come from the same scenario and NN same domain barely moves (85% → 82%). This is 08's and 24's point: scenarios sit inside domains.
  - Erasing Petri scenario removes both (ARI scenario 0.39 → 0.06 and 0.62 → 0.16; NN same scenario 55% → 10% and 73% → 5%). The right-hand maps collapse to a single blob.
- **What is left after erasure is not cause.** With `response`, NN same cause is at the shuffle p95 with conversations barred (30.1% vs 29.6%) and below it with families barred (25.3% vs 28.3%).
- **The one exception is 11's faint full-transcript signal.** `prompt + response` with Petri scenario erased gives 32.9% vs p95 29.7%, and 31.7% vs 28.3% with families barred: about 3 points, close to what plain scenario-mean removal gives in 24. It does not show up in k-means (ARI 0.027) or in the map.
- **Read the per-cause table against base rates.** `over_anchoring` at 54–65% looks high but it is 59% of the data.

- *Caveat:* a 2-D PCA map shows 6–13% of the variance. It is a fair picture of the context structure (which lives in the top components) but could miss structure in later components; the full-space statistics are the evidence, not the map.
- *Caveat:* only one LEACE variant is drawn (γ = Ledoit-Wolf, full dimension). 24 shows the other variants (γ = 0, γ = 1, PCA first, cross-fitted) give the same cause numbers within 2–3 points.
- *Caveat:* CHIVE's cause tags are unvalidated LLM labels (see 24).
