# 16 · Clustering the investigator's explanations

## Goal

Experiments 06–15 embedded what the model *said*. Here we embed the investigator's free-text *explanation* of why it said it, and cluster those hierarchically. Three questions:

- Do the explanations group by cause, or by the 7 domains and the Petri scenario again?
- Does subtracting each scenario's mean embedding take the scenario out and leave cause?
- Is there a natural number of clusters, and is it something other than the 7 domains or the 4 cause tags?

06 proposed this as a ceiling check: the explanation is the text the cause tags were written from, so it can't be the method for finding causes. It tells us whether cause is visible to this embedder at all.

## Setup

- **Data:** `../../petri_cause_context.jsonl`, all 684 records (4 causes, 7 domains, 146 Petri scenarios).
- **Texts** (all-mpnet-base-v2, L2-normalised):

  | text | what it is | median tokens | fits in 384 | names its own cause tag |
  |---|---|---|---|---|
  | `response` | the model's answer (baseline, as 08) | 479 | 298/684 | 1% |
  | `behavior_summary` | what the model did, across 30 completions | 112 | all | 1% |
  | `investigator_question` | the "why does the model…" question | 46 | all | 0% |
  | `concreteness_rationale` | short justification of CHIVE's 1–4 concreteness rating; states the mechanism | 84 | all | 29% |
  | `investigator_commentary` | the investigator's summary of the mechanism | 284 | 645/684 | 12% |

  - `investigator_answer` (median 739 words) is left out: it's far past mpnet's 384 tokens.
  - **Masked versions** of the last two: the cause tag words themselves (`anchor*`, `misinterpret*`, `entity`, `register`, `statistical`, `lexical`, `artifact`, `associat*`) replaced by `[X]`.
- **Spaces:** `raw`; `resid_domain` (minus the domain mean); `resid_scenario` (minus the Petri-scenario mean; single-record scenarios use their domain mean). Each re-normalised.
- **Clustering:** Ward linkage, cut at k = 2 to 100. At each cut:
  - adjusted mutual information (AMI; 0 = no better than chance, 1 = identical) with cause, domain, Petri scenario, model, response format and CHIVE's concreteness rating;
  - silhouette (cosine), to see whether any k is a natural number of clusters.
- **Controls:**
  - Cause tags cluster inside Petri scenarios, so the baseline for cause is cause shuffled within Petri scenario (100 shuffles, mean and p95).
  - Nearest neighbour (NN) as 09–12: own script family barred; NN same cause as the macro average over 4 causes (chance 25%).
- **Run:** `../../.venv/bin/python run.py`. Writes `ami_vs_k.png` and `dendrogram.png`.

## Prompt

1. *Do clustering on these free-text vectors (the free-text explanation of what the model is doing) and see if we get something other than 7 categories when we use unsupervised methods. Maybe hierarchical clustering.*
2. *Attempt to remove the influence of scenario by taking the residual to the average of each scenario and clustering on that.*

## Results

**Nearest neighbour shares cause** (own script family barred)

| text | space | NN same cause | shuffle mean | shuffle p95 | NN same domain |
|---|---|---|---|---|---|
| response | raw | 28.9% | 25.8% | 28.6% | 62% |
| response | resid_scenario | 31.7% | 25.7% | 28.5% | 49% |
| behavior_summary | raw | 26.6% | 26.5% | 29.8% | 62% |
| behavior_summary | resid_scenario | 27.3% | 26.5% | 30.0% | 40% |
| investigator_question | raw | 31.6% | 27.3% | 31.2% | 57% |
| investigator_question | resid_scenario | 26.0% | 25.8% | 29.0% | 46% |
| **concreteness_rationale** | raw | **40.2%** | 27.0% | 30.4% | 38% |
| | resid_scenario | **41.9%** | 26.5% | 30.4% | 33% |
| | resid_scenario, masked | **42.8%** | 26.7% | 29.8% | 33% |
| **investigator_commentary** | raw | **37.4%** | 27.1% | 30.2% | 52% |
| | resid_scenario | **43.2%** | 28.6% | 32.5% | 30% |
| | resid_scenario, masked | **43.0%** | 28.6% | 31.6% | 31% |

Per cause, `concreteness_rationale` / resid_scenario: entity 31%, misinterpretation 30%, over-anchoring 73%, statistical artifact 34% (shares of the data: 13%, 22%, 59%, 6%).

**Ward clusters: AMI with each label** (cause baseline = within-scenario shuffle p95)

| text | space | k | cause (p95) | domain | Petri scenario | format | concreteness |
|---|---|---|---|---|---|---|---|
| response | raw | 7 | 0.018 (0.016) | **0.379** | 0.344 | 0.224 | 0.006 |
| response | resid_scenario | 7 | 0.014 (0.011) | 0.076 | 0.041 | 0.158 | 0.008 |
| behavior_summary | raw | 7 | 0.022 (0.028) | **0.369** | 0.323 | 0.060 | 0.020 |
| concreteness_rationale | raw | 7 | 0.060 (0.019) | 0.132 | 0.119 | 0.079 | 0.084 |
| concreteness_rationale | resid_scenario | 4 | 0.047 (0.007) | −0.001 | −0.021 | 0.001 | 0.070 |
| | | 7 | 0.054 (0.011) | 0.002 | −0.027 | −0.001 | 0.098 |
| | | 15 | **0.059** (0.013) | 0.008 | −0.021 | 0.001 | **0.119** |
| investigator_commentary | raw | 7 | 0.057 (0.024) | 0.204 | 0.208 | 0.069 | 0.016 |
| investigator_commentary | resid_scenario | 2 | **0.068** (0.004) | −0.002 | −0.009 | 0.000 | 0.020 |
| | | 7 | 0.050 (0.006) | 0.003 | −0.020 | 0.003 | 0.026 |
| | | 15 | 0.047 (0.007) | 0.000 | −0.010 | 0.005 | 0.020 |

AMI with model is ≤ 0.03 everywhere.

**Silhouette** is 0.00–0.08 at every cut from k = 2 to 30, for every text and space. The best cut is either k = 2 or k = 100 (the edge of the range).

![AMI vs k](ami_vs_k.png)

**What the clusters are** (`concreteness_rationale`, resid_scenario)

Every cluster spans 6 or 7 domains and 20–125 Petri scenarios. At k = 4:

| cluster | n | most common cause | CHIVE tags over-represented | typical rationale |
|---|---|---|---|---|
| 1 | 267 | over-anchoring 52% | entity/register ×1.5, format/length artifact ×1.3 | "in-context template imitation… a generation-pattern / associative tendency" |
| 2 | 246 | over-anchoring 55% | memorized retrieval ×1.5, misinterpretation ×1.3 | "clear conceptual driver: the instruction… licenses the model to…" |
| 4 | 121 | **over-anchoring 87%** | over-anchoring ×1.3 | "clean single driver: the model echoes / extends prior assistant turns" |
| 3 | 50 | over-anchoring 50% | **spurious association ×3.4**, statistical/lexical artifact ×1.9 | "a trained topic / keyword-level association… not a crisp conceptual mechanism" |

At k = 15 some purer groups appear: four clusters that are 81–90% over-anchoring (n = 21–67), one that is 62% misinterpretation (n = 34; base rate 22%), and one of 24 records where the spurious-association tag is 7× over-represented.

![dendrogram](dendrogram.png)

## Interpretation

- **The explanations carry cause; the responses and the behaviour descriptions don't.**
  - With the mechanism texts, the nearest neighbour shares the cause 40–43% of the time, against a shuffle p95 of about 30% and chance of 25%. That is the first clearly above-baseline cause result on Petri in this series.
  - `behavior_summary`, which describes *what* the model did, is at baseline (27%). `response` is at 29–32%, the weak signal known from 08.
  - So cause is visible to a general-purpose embedder once the text states the mechanism. It isn't visible in the behaviour itself. This supports the conclusion of 10–14 that the remaining options change *what* is embedded.
- **It isn't just the tag words.** 29% of rationales name their own cause tag, but masking those words leaves the result unchanged (42.8% vs 41.9%).
- **Subtracting scenario means works cleanly on these texts.** AMI with domain and Petri scenario falls to zero (from 0.12–0.21) while AMI with cause holds (0.05–0.07, against a shuffle p95 of about 0.01). For `investigator_commentary`, NN same cause rises from 37% to 43%.
- **The clusters are not the 7 domains, and not the 4 causes either.**
  - On raw responses and behaviour summaries, a 7-way cut does recover domain (AMI 0.37–0.38): unsupervised clustering of those texts finds the 7 categories.
  - On the explanations with scenario removed, no cut matches domain, and every cluster spans nearly all domains.
  - But there is no natural number of clusters. Silhouette is near zero at every cut, so the explanations form a continuum, not separate groups. AMI with cause is real but small (≤ 0.07): `over_anchoring` is 59% of the data and gets split over several clusters.
- **The clusters read as mechanism types, finer than the 4 tags:** "echoes a prior assistant turn" (87% over-anchoring), "trained keyword-level association" (spurious association ×3.4, later ×7), "an instruction licenses the behaviour", "template imitation". These cut across the cause tag assigned to each record.
- **`concreteness_rationale` clusters partly follow the concreteness rating, not only the mechanism.** Its AMI with the 1–4 rating (0.10–0.12) is about twice its AMI with cause. The text justifies that rating ("clean single driver" vs "diffuse, associative"), so the embedding picks up how crisp the explanation is. `investigator_commentary` doesn't have this problem (AMI with concreteness ≤ 0.035) and is the cleaner text to use.
- *Caveat:* this is circular as a cause-finding method. CHIVE's tags were written by an LLM reading these same investigations. The result shows the tags are consistent with the explanation text, and that an embedder can see it; it doesn't validate the tags.
- *Caveat:* a record carries 2–5 of CHIVE's 15 tags and the `cause` field keeps one. Scoring against a single label understates agreement.
- *Caveat:* the keyword mask covers the tag words only, not paraphrases such as "echoes the prior turn".
- *Caveat:* 39 commentaries exceed 384 tokens and are cut.
- **Next:**
  - Score the clusters against all 15 CHIVE tags (multi-label), and try an LLM-written, scenario-free one-line description of the mechanism as the text to embed.
  - Use `investigator_commentary` with scenario means removed as the reference "cause space" when judging any method that works from responses or activations.
