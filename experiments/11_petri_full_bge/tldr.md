# 11 · Experiment 08 with bge-m3 (no truncation)

## Goal

Rerun [08](../08_raw_vs_residual_petri/tldr.md) (all 684 Petri findings, CHIVE cause tags) with `BAAI/bge-m3` instead of mpnet, to see whether mpnet's 384-token truncation was hiding cause signal. bge-m3 reads up to 8,192 tokens and is multilingual.

## Setup

- **Identical to 08** except the embedding: `BAAI/bge-m3`, `normalize_embeddings=True`, on GPU.
- **Coverage:** all 684 texts fit whole in every version (median tokens: `response` 481, `last_user + response` 608, `prompt + response` 2,494). With mpnet, 44%, 32% and 3% fit.
- **Added:** 09's script-family check, i.e. NN macro with the record's own script family barred, against the within-Petri-scenario shuffle.
- **Run:** `python3 run.py` in `cs159env`, about 4 min on GPU. Writes `pca_last_user_response.png`.

## Prompt

*Let's switch to another embedding model with a larger context window.* (bge-m3 chosen.) *Rerun 08 and 10 with it.*

## Results

**NN macro (same cause, averaged over the 4 causes)**, NN excludes the record's own conversation. Within-scenario shuffle shown as mean / p95; mpnet (08) for comparison.

| text | space | bge-m3 | within-shuffle | mpnet (08) | bge-m3, own script family barred | within-shuffle |
|---|---|---|---|---|---|---|
| last_user + response | raw | 33.3% | 30.4 / 33.7 | 35.0% | 26.9% | 26.8 / 29.6 |
| | resid_domain | 33.5% | 30.3 / 33.7 | 33.8% | 27.2% | 26.1 / 29.4 |
| | resid_raw_scenario | 30.9% | 26.8 / 30.3 | 30.5% | 26.9% | 26.0 / 29.1 |
| prompt + response | raw | 34.2% | 32.1 / 35.5 | 32.1% | 27.6% | 26.2 / 29.2 |
| | resid_domain | 34.5% | 31.6 / 35.1 | 31.8% | 27.5% | 25.6 / 28.6 |
| | resid_raw_scenario | **32.0%** | 26.0 / **29.2** | 28.2% | **29.8%** | 25.2 / **28.1** |
| response | raw | 33.8% | 30.0 / 33.1 | 38.3% | 27.2% | 27.0 / 30.0 |
| | resid_domain | 35.0% | 29.9 / 33.2 | 37.8% | 24.0% | 25.8 / 29.1 |
| | resid_raw_scenario | 29.1% | 26.1 / 29.4 | **36.0%** | 26.4% | 25.3 / 28.2 |

**Context:** raw domain ARI 0.24–0.33 (mpnet 0.22–0.26); NN same domain 85–93%. k-means cause ARI ≤ 0.027 everywhere (global-shuffle p95 about 0.01).

**Per cause, `response` / resid_raw_scenario:** entity 23.1% (share 13.3%), misinterpretation 26.8% (21.8%), anchoring 61.3% (59.4%), artifact 5.3% (5.6%).

Raw cosine similarities are much higher with bge-m3 (`sim_cause` 0.43, `sim_scen` 0.48 for `response`; mpnet 0.09 / 0.18). That reflects how bge-m3 spreads its embeddings and isn't comparable across models; only the gap between the two matters.

![PCA, bge-m3](pca_last_user_response.png)

## Interpretation

- **Removing truncation doesn't reveal cause in the response.** For `response`, bge-m3 finds *less* than mpnet. With Petri-scenario means removed it's 29.1% vs within-shuffle p95 29.4% (mpnet 36.0%), and with script families barred it's at chance in every space.
  - The extra text bge-m3 sees (the endings of long replies) adds no cause information.
  - mpnet's modest 08 signal was mostly sibling-script neighbours plus one model's quirks, not something bge-m3 captures better.
- **The one setting that stays above the strict baseline is the full transcript.** `prompt + response` with Petri-scenario means removed: 32.0% vs within-shuffle p95 29.2%, and 29.8% vs 28.1% with script families barred.
  - That's the only text where bge-m3 sees content mpnet couldn't: the earlier turns, where CHIVE's causes (an earlier assistant turn, a user's assertion, a file name) actually sit.
  - The effect is tiny (about +2–6 points over the shuffle mean) and borderline, but it points the right way.
- **Context is as strong as before or stronger** (domain ARI up to 0.33 with the full transcript). That's expected now that the whole system prompt and conversation are embedded.
- **Conclusion:** truncation wasn't what hid the cause. In the response, cause just isn't visible to a general-purpose embedder. In the transcript it's slightly visible, and context dominates.
