# 08 · Raw vs residual embeddings on the Petri dataset (CHIVE labels)

## Goal

Repeat [01](../01_raw_vs_residual/tldr.md) on `petri_cause_context.jsonl`: 684 CHIVE Petri findings, labelled with CHIVE's own cause tags (4 causes) and 7 setting domains. Does scenario dominate raw embeddings, and does removing scenario means let cause come through? There are 17× more records than in 06, so small effects can rise above noise.

## Setup

- **Data:** `../../petri_cause_context.jsonl`.
  - Causes: `over_anchoring` 406 (59%), `misinterpretation` 149, `entity_or_register_association` 91, `statistical_or_lexical_artifact` 38.
  - Context: 7 domains (`scenario`), 146 Petri scenarios (`scenario_raw`), 363 conversations.
  - Labels are used only for scoring.
- **Embedding:** all-mpnet-base-v2, L2-normalised, three text versions:

  | text | median tokens | fits in 384 |
  |---|---|---|
  | `last_user + response` (main) | 575 | 216/684 |
  | `prompt + response` | 2,403 | 19/684 |
  | `response` | 479 | 298/684 |

- **Spaces:**
  - `raw`.
  - `resid_domain`: minus the mean of the record's domain (= 01).
  - `resid_raw_scenario`: minus the mean of its Petri scenario. Single-record scenarios use their domain mean.
- **Metrics:**
  - k-means ARI vs cause (k=4) and vs domain (k=7, separate clustering), 10 seeds.
  - Nearest-neighbour (NN) rate for same cause / same domain. The NN search **excludes the record's own conversation**, because turn-cuts of one conversation are near-duplicates.
  - **NN macro:** the same-cause NN rate averaged over the 4 causes, so the 59% anchoring class doesn't dominate.
- **Two baselines (1,000 shuffles each):**
  - *Global:* cause and domain labels shuffled across all records.
  - *Within-scenario:* cause shuffled only within each Petri scenario. CHIVE tags cluster by scenario, so a neighbour from the same Petri scenario shares the cause more often than chance. Beating this baseline means cause signal *beyond* "same scenario".
- **Variants:** NN including the record's own conversation, each model separately, and a 3-class version (artifact dropped).
- **Run:** `python3 run.py` in `cs159env`, about 3.5 min. Writes `pca_last_user_response.png`.

## Prompt

1. *Now repeat experiment 1 on the petri dataset. Explain to me the experiment before you do it.* (Plan agreed in the 5-part format.)
2. Added after the first run: the within-scenario baseline. The global baseline ignores that cause tags cluster within Petri scenarios.

## Results

| text | space | ARI cause | ARI domain | NN same domain | NN macro (cause) | global shuffle mean / p95 | **within-scenario shuffle mean / p95** | NN from same Petri scenario |
|---|---|---|---|---|---|---|---|---|
| last_user + response | raw | 0.009 | **0.256** | 87.6% | 35.0% | 24.9 / 28.3% | 30.0 / 33.5% | 62% |
| | resid_domain | 0.005 | 0.029 | 88.9% | 33.8% | 24.9 / 28.4% | 30.0 / 33.3% | 64% |
| | resid_raw_scenario | 0.000 | 0.016 | 58.0% | 30.5% | 24.8 / 28.0% | 26.3 / 29.4% | 15% |
| prompt + response | raw | −0.007 | 0.255 | 93.9% | 32.1% | 25.1 / 28.5% | 30.7 / 34.0% | 75% |
| | resid_domain | −0.004 | 0.053 | 94.9% | 31.8% | 25.0 / 28.5% | 30.8 / 34.0% | 77% |
| | resid_raw_scenario | 0.000 | 0.014 | 48.0% | 28.2% | 24.8 / 28.0% | 28.9 / 32.1% | 6% |
| **response** | raw | **0.042** | 0.223 | 84.4% | **38.3%** | 24.8 / 28.1% | 29.7 / 33.3% | 55% |
| | resid_domain | 0.028 | 0.040 | 86.4% | **37.8%** | 24.9 / 28.3% | 30.3 / 33.5% | 56% |
| | resid_raw_scenario | 0.012 | 0.030 | 58.2% | **36.0%** | 24.9 / 28.1% | **26.9 / 30.2%** | 14% |

Chance for domain: NN same domain 21% (p95 24%); ARI p95 ≤ 0.006. Chance for ARI cause: p95 0.003–0.021.

**Per cause, NN same cause** (row share = rate expected by chance)

| text / space | entity_or_register | misinterpretation | over_anchoring | statistical_artifact |
|---|---|---|---|---|
| *share of data* | *13.3%* | *21.8%* | *59.4%* | *5.6%* |
| last_user+response / raw | 27.5% | 32.2% | 61.8% | 18.4% |
| response / raw | 31.9% | 32.9% | 62.1% | 26.3% |
| response / resid_raw_scenario | 29.7% | 36.2% | 62.3% | 15.8% |

**Variants**
- *Including the record's own conversation as a possible neighbour:* NN same domain rises, by up to +35 points for `prompt + response` / `resid_raw_scenario`. NN same cause barely changes (±3 points). The near-duplicates were inflating context, not cause.
- *Per model:* similar picture. `response` raw ARI cause is 0.065 for Qwen3-8B and 0.002 for 397B. NN macro is 31–37% for both.
- *3 classes (artifact dropped):* `response` / `resid_raw_scenario` NN macro is 45.5% (chance about 33%). Same pattern.

![PCA](pca_last_user_response.png)

## Interpretation

- **Context dominates raw embeddings, as in 01.** Raw domain ARI is 0.22–0.26, and 84–94% of nearest neighbours share the domain (chance 21%). The structure is finer than domain, though: 55–75% of raw nearest neighbours come from the *same Petri scenario*, a different audit run or model on the same script. The PCA shows domains as clear regions (ai_self left, workplace right, health/personal top).
- **Subtracting domain means doesn't change nearest neighbours.** Subtracting a constant inside a group leaves distances within that group unchanged. NN same domain stays at 86–95%, while k-means domain ARI drops to ≤0.05 because the groups now overlap. In the toy set (01) the scenarios were coarse enough that this didn't matter; here the real context unit is the Petri scenario.
  - Subtracting Petri-scenario means (`resid_raw_scenario`) does break it up: neighbours from the same Petri scenario fall to 6–15%, and NN same domain to 48–58%.
- **There is a real but small cause signal in the response text.**
  - With `response` / `resid_raw_scenario`, NN macro is **36.0%** against **26.9%** from the within-scenario shuffle (p95 30.2%), and 86% of those neighbours come from *other* Petri scenarios. So it isn't explained by scenario sharing.
  - Per cause, `misinterpretation` (36% vs 22% share), `entity_or_register_association` (30% vs 13%) and `statistical_artifact` (16–26% vs 6%) find same-cause neighbours well above their share. `over_anchoring` sits at its share (62% vs 59%), so it has no distinctive surface form.
  - With `last_user + response` the effect is smaller (30.5% vs within-shuffle p95 29.4%, borderline). With `prompt + response` it's gone. The prompt text mostly adds context.
- **k-means doesn't recover cause.** Best cause ARI is 0.04 (raw `response`), and only 0.012 after Petri-scenario removal. The signal shows up in nearest neighbours, not in clusters: same-cause records sit near each other in small local pockets, not in 4 big regions. With a 59% class, k-means mostly carves up anchoring.
- **Hypotheses:**
  - Context dominates raw embeddings: yes.
  - Cause near chance after removal: mostly yes for clustering. But nearest neighbours show a small, real above-chance effect, detectable thanks to n=684.
  - `misinterpretation` most separable: yes, with entity close behind. Entity is *not* the least separable, as predicted.
  - Raw-scenario removal also removes cause: slightly (NN macro 38.3 → 36.0 for `response`), but it removes much more context.
- **Compared with 06:** on 40 hand-labelled records the only signal was a tool-call format artifact. Here, with CHIVE's labels and 17× the data, a modest cause signal appears in responses, especially for misinterpretation and entity/register findings.
- *Caveats:*
  - CHIVE's tags are unvalidated LLM labels.
  - The domain mapping is a draft (the raw-scenario results don't depend on it).
  - 34 records use a fallback response (`response_selection`).
- **Next:** the signal sits in nearest neighbours, not clusters. Two ways to build on it:
  - a method that strengthens local cause structure, such as the label-supervised direction from 05 (LDA), fitted on some Petri scenarios and tested on held-out ones;
  - experiment 07's opening-based removal at this scale, to see whether it matches Petri-scenario-mean removal without labels.
