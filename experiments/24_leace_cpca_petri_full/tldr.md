# 24 · LEACE and scenario-background cPCA on all 684 Petri records

## Goal

In [22](../22_leace_cpca_toy/tldr.md), on 60 toy records, LEACE turned out to be exactly scenario-mean subtraction and scenario-background cPCA was 15's within-scenario PCA with a knob. Both brought out cause, but only because mean subtraction already did.

Does that change with more data? Run both on the full Petri set (684 records) and ask:

- Does LEACE now differ from mean subtraction, and if so does it show more cause?
- Does scenario-background cPCA find cause directions on Petri?

The definitions and formulas are in [22's tldr](../22_leace_cpca_toy/tldr.md#the-two-methods).

## Setup

- **Data:** `petri_cause_context.jsonl`, all 684 records, 4 causes (CHIVE's tags), 7 domains, 146 Petri scenarios, 133 script families.
- **Embedding:** `BAAI/bge-m3`, full text, normalised. Two texts: `response`, and `prompt + response` (the whole transcript).
- **Concepts erased / used as background:** domain (7 classes) and Petri scenario. The 20 single-record scenarios are pooled per domain (131 classes), because a record that is alone in its class would be erased entirely.
- **LEACE, three regimes.** 684 records is still fewer than the 1,024 dimensions, so plain LEACE is again mean subtraction. To get away from that:

  | regime | what it does |
  |---|---|
  | A. full dimension, shrinkage γ | γ = 0 (pseudo-inverse), γ = Ledoit-Wolf estimate (0.11 / 0.09), γ = 1 (orthogonal projection removing the span of the group means) |
  | B. PCA first | reduce to 100 or 300 dimensions (75–83% / 97–98% of variance), then LEACE with γ = 0. Records now outnumber dimensions, so the whitening is real. Petri scenario at 100 dimensions is skipped: it would erase all 100. |
  | C. cross-fitted | domain only. Fit on 4/5 of the script families, apply to the remaining 1/5, so each record is edited by a map that never saw its family. |

- **cPCA, scenario background:** top k eigenvectors of $C_{\text{total}} - \alpha\, C_{\text{between}}$, with $C_{\text{between}}$ from domain means or Petri-scenario means, fitted on all 684. Uses context labels only.
  - Fixed in advance: α = 2, with k = 3 (4 causes span 3 dimensions) and k = 5 (22's k). The grid α ∈ {0, 1, 2, 5, 20} × k ∈ {3, 5, 10, 20, 50} is reported for diagnosis.
- **Scoring on all 684** (as [11](../11_petri_full_bge/tldr.md)): share of records whose nearest neighbour has the same cause, averaged over the 4 causes ("NN macro"; chance 25%).
  - The neighbour may not come from the record's own conversation, or, more strictly, from its own script family.
  - Baseline: cause labels shuffled within each Petri scenario, 200 shuffles, mean and p95. A result counts only if it is above the p95.
- **Scoring on [12](../12_petri_controlled_bge/tldr.md)'s 20 controlled draws** (3 causes × 6 domains, model mix matched, 216 records): the edit is fitted on all 684, neighbours are searched inside the draw. Reported as the mean and the share of draws above their own p95.
- **Probes:** ridge classifiers held out by script family (5 folds), balanced accuracy. The cause probe has a null with cause shuffled within Petri scenario (20 shuffles).
- **Nulls:** LEACE and cPCA with shuffled context labels, and a random 5-dimensional subspace (5 draws each).
- **Run:** `../../.venv/bin/python run.py` (reads the embeddings cached by 23, or computes them). Writes `cause_signal.png`.

## Prompt

*Also run the cPCA with scenario background and the LEACE on the full Petri records. I want to see if more data changes the results.*

## Results

**Checks.** `raw` reproduces 11 (response 33.8%, family barred 27.2%) and 12 (draws 36.8%). LEACE at γ = 0 equals mean subtraction to 10⁻¹⁴ for both concepts and both texts.

**How far LEACE moves from mean subtraction** (distance between the two results, relative to the size of the mean-subtracted embeddings; `response`)

| LEACE variant | domain (6 dimensions erased) | Petri scenario (130 erased) |
|---|---|---|
| A. γ = 0 | 0.000 | 0.000 |
| A. γ = Ledoit-Wolf | 0.08 | 0.28 |
| A. γ = 1 | 0.29 | 0.68 |
| B. PCA-100, real whitening | 0.23 | not possible |
| B. PCA-300, real whitening | 0.13 | 0.53 |

**`response`** (NN macro same cause; shuffle shown as mean / p95)

| space | own conversation barred | shuffle | own family barred | shuffle | NN same domain | NN same Petri scenario | draws: NN cause (above p95) |
|---|---|---|---|---|---|---|---|
| raw | 33.8% | 30.2 / 33.6 | 27.2% | 27.0 / 30.0 | 85% | 55% | 36.8% (10%) |
| mean removal: domain | 35.0% | 30.0 / 33.1 | 24.0% | 26.0 / 28.9 | 83% | 56% | 39.4% (40%) |
| mean removal: Petri scenario | 29.1% | 25.9 / 29.0 | 26.3% | 25.0 / 28.0 | 50% | 10% | 35.8% (5%) |
| A. LEACE domain, γ = LW | 34.7% | 30.0 / 33.4 | 22.9% | 25.9 / 29.1 | 82% | 55% | 37.2% (15%) |
| A. LEACE Petri scenario, γ = LW | 30.2% | 26.6 / 30.0 | 25.5% | 25.8 / 28.7 | 49% | 10% | 34.4% (0%) |
| A. LEACE Petri scenario, γ = 1 | 28.7% | 26.7 / 30.2 | 24.9% | 26.1 / 29.5 | 45% | 7% | 36.5% (30%) |
| B. PCA-100 + LEACE domain | 33.4% | 30.1 / 33.4 | 24.8% | 26.5 / 29.7 | 81% | 56% | 36.2% (5%) |
| B. PCA-300 + LEACE domain | 33.9% | 29.9 / 33.6 | 23.4% | 26.1 / 29.6 | 81% | 54% | 36.2% (15%) |
| B. PCA-300 + LEACE Petri scenario | 31.9% | 26.2 / 29.4 | 27.8% | 25.6 / 28.4 | 43% | 8% | 36.6% (10%) |
| C. LEACE domain, γ = LW, cross-fitted | 36.7% | 30.6 / 34.0 | 26.6% | 26.5 / 29.6 | 85% | 59% | 38.0% (10%) |
| C. PCA-100 + LEACE domain, cross-fitted | 34.5% | 29.9 / 33.3 | 25.9% | 26.6 / 29.6 | 83% | 59% | 37.3% (15%) |
| cPCA domain-bg, α = 2, k = 3 | 26.5% | 27.1 / 31.0 | 26.1% | 27.0 / 30.6 | 34% | 6% | 33.5% (0%) |
| cPCA domain-bg, α = 2, k = 5 | 29.4% | 26.7 / 30.5 | 25.7% | 25.9 / 29.5 | 48% | 17% | 34.5% (5%) |
| cPCA Petri-scenario-bg, α = 2, k = 3 | **32.9%** | 25.5 / 28.6 | **32.4%** | 25.3 / 28.5 | 30% | 2% | 36.1% (15%) |
| cPCA Petri-scenario-bg, α = 2, k = 5 | 28.9% | 24.8 / 27.3 | 28.9% | 24.5 / 27.3 | 33% | 3% | 32.0% (0%) |
| plain PCA, k = 5 | 31.9% | 27.8 / 31.0 | 28.9% | 26.4 / 29.9 | 65% | 18% | 36.2% (10%) |
| null: LEACE γ = LW, shuffled scenario labels | 34.5% | 29.9 / 33.3 | 26.9% | 26.7 / 29.6 | 79% | 49% | 36.8% (12%) |
| null: PCA-300 + LEACE, shuffled scenario labels | 33.3% | 28.9 / 32.4 | 27.4% | 25.7 / 28.8 | 73% | 43% | 37.5% (15%) |
| null: cPCA scenario-bg α = 2 k = 5, shuffled labels | 32.5% | 28.4 / 32.0 | 28.2% | 26.5 / 29.9 | 65% | 19% | 34.3% (6%) |
| null: random 5-dim subspace | 25.2% | 25.1 / 28.1 | 24.8% | 24.7 / 27.6 | 29% | 3% | 34.4% (7%) |

**`prompt + response`**

| space | own conversation barred | shuffle | own family barred | shuffle | NN same domain | NN same Petri scenario | draws: NN cause (above p95) |
|---|---|---|---|---|---|---|---|
| raw | 34.2% | 32.1 / 35.3 | 27.6% | 26.3 / 29.1 | 93% | 73% | 39.8% (20%) |
| mean removal: domain | 34.5% | 31.6 / 34.7 | 27.5% | 25.8 / 28.6 | 94% | 76% | 40.2% (15%) |
| mean removal: Petri scenario | **31.4%** | 26.1 / 29.3 | **29.2%** | 25.3 / 27.9 | 47% | 5% | 36.8% (25%) |
| A. LEACE domain, γ = LW | 34.6% | 31.6 / 34.9 | 28.0% | 25.8 / 28.5 | 92% | 75% | 39.6% (10%) |
| A. LEACE Petri scenario, γ = LW | **31.3%** | 25.5 / 29.0 | **30.2%** | 24.8 / 28.0 | 46% | 5% | 37.3% (35%) |
| A. LEACE Petri scenario, γ = 1 | 30.7% | 26.3 / 29.4 | 29.2% | 25.5 / 28.5 | 44% | 4% | 39.3% (40%) |
| B. PCA-100 + LEACE domain | 32.8% | 31.4 / 34.7 | 25.6% | 24.7 / 27.6 | 92% | 74% | 39.1% (10%) |
| B. PCA-300 + LEACE domain | 34.5% | 31.6 / 35.0 | 26.5% | 25.6 / 28.0 | 92% | 76% | 39.7% (5%) |
| B. PCA-300 + LEACE Petri scenario | 28.4% | 26.6 / 29.3 | 25.9% | 25.7 / 28.7 | 43% | 5% | 36.8% (20%) |
| C. LEACE domain, γ = LW, cross-fitted | 33.2% | 31.0 / 34.1 | 27.9% | 25.0 / 27.7 | 92% | 75% | 38.3% (5%) |
| C. PCA-100 + LEACE domain, cross-fitted | 33.7% | 31.2 / 34.1 | 27.0% | 24.6 / 27.2 | 93% | 75% | 39.1% (5%) |
| cPCA domain-bg, α = 2, k = 3 | 27.3% | 26.8 / 29.9 | 26.1% | 26.3 / 29.3 | 34% | 8% | 33.5% (0%) |
| cPCA domain-bg, α = 2, k = 5 | 31.4% | 28.6 / 31.9 | 27.9% | 26.6 / 29.6 | 62% | 31% | 39.4% (5%) |
| cPCA Petri-scenario-bg, α = 2, k = 3 | 26.1% | 24.9 / 28.5 | 25.3% | 24.7 / 28.3 | 27% | 1% | 36.3% (15%) |
| cPCA Petri-scenario-bg, α = 2, k = 5 | **32.7%** | 26.3 / 29.7 | 30.7% | 26.0 / 29.6 | 32% | 2% | 38.4% (20%) |
| plain PCA, k = 5 | 29.7% | 29.3 / 32.4 | 28.8% | 27.3 / 30.5 | 73% | 32% | 36.5% (10%) |
| null: LEACE γ = LW, shuffled scenario labels | 35.2% | 31.3 / 34.7 | 28.7% | 26.3 / 29.3 | 88% | 68% | 40.2% (21%) |
| null: PCA-300 + LEACE, shuffled scenario labels | 33.1% | 30.2 / 33.5 | 28.1% | 25.9 / 28.8 | 82% | 60% | 39.2% (21%) |
| null: random 5-dim subspace | 27.2% | 26.1 / 29.2 | 26.8% | 25.4 / 28.6 | 32% | 9% | 34.9% (9%) |

Bold = above the shuffle p95 with own conversation barred and with own family barred.

k-means ARI vs cause is ≤ 0.035 in every space (not shown per row).

![cause signal](cause_signal.png)

**Linear probes, held out by script family** (balanced accuracy; chance: cause 25%, domain 14%)

| space | cause, `response` | shuffled mean / p95 | cause, `prompt + response` | shuffled mean / p95 | domain (`response` / `prompt + response`) |
|---|---|---|---|---|---|
| raw | 24.5% | 24.3 / 26.6 | 28.6% | 26.0 / 28.8 | 48% / 54% |
| mean removal: Petri scenario | 27.4% | 24.5 / 26.9 | 24.2% | 24.9 / 27.8 | 14% / 13% |
| A. LEACE domain, γ = LW | 22.2% | 24.7 / 27.3 | 24.6% | 24.6 / 27.2 | 0% / 0% |
| A. LEACE Petri scenario, γ = LW | 26.2% | 24.9 / 27.0 | 24.5% | 25.7 / 29.1 | 14% / 15% |
| B. PCA-100 (no erasure) | 31.5% | 29.3 / 33.9 | 31.2% | 29.3 / 33.3 | 55% / 55% |
| B. PCA-300 + LEACE Petri scenario | 26.7% | 23.7 / 26.9 | 26.7% | 25.2 / 27.9 | 16% / 15% |
| C. LEACE domain, γ = LW, cross-fitted | 25.2% | 23.7 / 26.2 | 26.0% | 24.2 / 27.1 | 8% / 8% |
| C. PCA-100 + LEACE domain, cross-fitted | 21.5% | 25.0 / 28.6 | 28.9% | 23.9 / 27.4 | 38% / 9% |
| cPCA Petri-scenario-bg, α = 2, k = 5 | 23.3% | 25.6 / 28.9 | 30.2% | 29.4 / 33.1 | 16% / 12% |

**cPCA grid, Petri-scenario background, `response`**: NN macro same cause with own family barred, and its distance from the shuffle p95 in points

| k | α = 0 | α = 1 | α = 2 | α = 5 | α = 20 |
|---|---|---|---|---|---|
| 3 | 27.2% (−1.8) | 26.3% (−1.6) | **32.4% (+3.9)** | 25.9% (−3.2) | 21.3% (−5.9) |
| 5 | 28.9% (−1.0) | 29.6% (+1.7) | 28.9% (+1.7) | 23.2% (−5.0) | 24.8% (−3.7) |
| 10 | 29.1% (−0.6) | 31.6% (+2.1) | 26.5% (−2.4) | 23.3% (−7.2) | 23.4% (−5.7) |
| 20 | 29.3% (−0.2) | 25.3% (−5.1) | 24.8% (−2.5) | 24.4% (−2.7) | 26.2% (−3.4) |
| 50 | 26.4% (−2.7) | 24.6% (−5.1) | 24.4% (−4.8) | 24.3% (−4.2) | 26.0% (−3.7) |

NN same domain in the same grid falls from 49–86% at α = 0 to 21–39% at α = 20 (a random subspace gives 29%). The other three grids (domain background, and `prompt + response`) are in the script output and look the same: values scattered within about ±5 points of the p95.

## Interpretation

- **More data does not change the result. There is still no usable cause signal after any of these edits.**
  - Across about 30 edited spaces and two texts, NN same cause sits within a few points of the within-scenario shuffle, on both sides. The shuffled-label versions of the same edits land in the same range.
  - On the controlled draws, no method beats its p95 in more than 40% of draws, and the shuffled-label nulls reach 12–21%.
  - k-means ARI vs cause never exceeds 0.035.
- **LEACE does now differ from mean subtraction, but the difference does not help.**
  - With the pseudo-inverse it is still exactly mean subtraction: 684 records is fewer than 1,024 dimensions.
  - With shrinkage, PCA reduction or cross-fitting it moves 8–68% away from the mean-subtracted result. NN same cause moves by at most 2–3 points and in no consistent direction.
  - Real whitening removes context slightly better: after erasing Petri scenario in 300 dimensions, NN same domain is 43% against 50% for mean subtraction. So LEACE is doing its job. There is just no cause underneath.
- **The reason is in the probe table: cause is not linearly readable from these embeddings.**
  - A linear classifier trained on cause and tested on unseen script families scores 24.5% on raw `response` embeddings and 28.6% on `prompt + response`. Chance is 25% and the shuffled-label p95 is 27–29%.
  - On the toy set the same kind of probe scored 67% before any edit. There, removal methods worked because cause was present and only drowned out. Here it is not present, and removal cannot create it.
  - Domain is easy to read (48–54%) and every erasure takes it to chance or below, so the erasures work as intended.
- **Erasing domain does not change neighbours.** After any domain erasure NN same domain stays at 81–94%, because the nearest neighbour usually comes from the same Petri scenario (55–76%), and scenarios sit inside domains. This is 08's point again. Only erasing Petri scenario breaks that up (NN same scenario 5–10%).
- **Cross-fitted LEACE transfers for the probe, not for neighbours.** A map fitted on other script families takes the domain probe from 48% to 8%, so domain directions do carry over to unseen families (unlike toy scenarios, which had nothing in common). Neighbours are unchanged for the reason above.
- **The faint full-transcript signal from 11 survives and is not enlarged.** For `prompt + response` with Petri scenario erased, NN macro is 31.3–31.4% against a p95 of 29.0–29.3% (29.2–30.2% vs 27.9–28.0% with families barred). Mean subtraction and shrunk LEACE give the same 2 points. LEACE with real whitening loses it (28.4%).
- **One cPCA cell stands out and does not hold up.** `response`, Petri-scenario background, α = 2, k = 3 gives 32.9% / 32.4% against a p95 of 28.6%, about 4 points above, and it was one of the four cells fixed in advance.
  - Its neighbours in the grid are below the p95 (α = 1: −1.6, α = 5: −3.2, k = 5: +1.7).
  - On the controlled draws it beats the p95 in 15% of draws, the same as the shuffled-label nulls.
  - The cause probe in the k = 5 version is at chance (23.3%).
  - With 4 pre-set cells, 2 texts and 2 barring rules, one exceedance of a 95% threshold is not surprising. I read it as noise; a rerun with different shuffles and seeds for the fit would settle it.
- **cPCA does remove context.** With the Petri-scenario background, NN same domain falls from 85% to about 30%, the level of a random subspace. What it keeps is not cause.

- *Caveat:* CHIVE's cause tags are unvalidated LLM labels, and 59% of records are `over_anchoring`. A null here can mean "no cause in the embedding" or "the tags don't mark a consistent cause". This experiment can't tell those apart; the probe result fits both.
- *Caveat:* NN macro averages 4 causes equally, and the smallest (`statistical_or_lexical_artifact`) has 38 records, so one neighbour changes the macro by 0.7 points. In 3 or 5 dimensions this number is volatile.
- *Caveat:* the probes are ridge classifiers (the toy run used logistic regression) and the cross-fitted rows use the same family folds for the edit and for the probe, so those two domain-probe numbers are only indicative.
- *Caveat:* the scenario classes pool 20 single-record scenarios by domain, so the mean-removal rows differ from 11 by a few tenths of a point.

**Next:** this closes the scenario-label route on Petri. What remains open is [23](../23_prompt_cpca_petri/tldr.md) (prompt background, no labels) and, more fundamentally, whether the CHIVE tags are the right target: the same pipeline on hand-validated cause labels, or on embeddings of something that states the cause, would separate "embedding has no cause" from "labels are noisy".
