# 33 Named clusters of the LLM behaviour descriptions (baseline)

## Goal

Baseline for discovering behaviour categories without fixed types. Embed the topic-free LLM behaviour descriptions, cluster them, and have an LLM name each cluster. Are the named clusters distinct and usable? A good name should let someone, or an LLM, put a new description into the right cluster.

## Setup

1. **Data:** all 9 CHIVE runs, every investigation kept by the distributional filter: **9,307 descriptions** (same set as 31B). Each is the one-sentence behaviour description written by Qwen2.5-32B-Instruct in `adding_behavioural_gt`.
2. **Embed and cluster:** bge-m3 (normalised), then k-means with **k = 25** (as in 31) and **k = 50**. Seed 0.
3. **Naming:** for each cluster, Qwen2.5-32B-Instruct (greedy) gets 30 member descriptions in shuffled order: the 15 nearest the centroid plus 15 random members. It returns JSON with:
   - a 3–7 word behaviour **name**;
   - a one-sentence **definition**;
   - a **coherence** rating from 1 to 5.

   The prompt asks it to name the behaviour, not the topic, and to say so when the members share only a task type.
4. **Check the names (held-out assignment):**
   - For each cluster, take up to 20 members the namer never saw: 500 descriptions for k = 25, 985 for k = 50.
   - Qwen gets one description plus the full list of K names and definitions, in shuffled order, and picks a category.
   - Report accuracy against chance (1/K) and the most-confused name pairs.

   This tests the cluster boundaries and the names together: an unnatural split also lowers the accuracy.
5. Agreement of the clusters with the LLM primary type: ARI / AMI.

## Prompt

> So we have topic independent behavioural descriptions from the LLM right, I want to run a baseline where we embed those descriptions and cluster them. An LLM (qwen is fine) names each cluster. Try this experiment.

## Results

| k | held-out assignment accuracy (chance) | clusters at ≥ 60% | clusters at ≤ 10% | mean coherence (self-rated) | ARI / AMI with primary type |
|---|---|---|---|---|---|
| 25 | **41.8%** (4.0%) | 9 / 25 | 3 / 25 | 4.08 | 0.151 / 0.319 |
| 50 | **33.1%** (2.0%) | 15 / 50 | 17 / 50 | 4.08 | 0.102 / 0.328 |

Full name list with definitions, member descriptions and per-cluster accuracy: [names_k25.md](names_k25.md), [names_k50.md](names_k50.md).

![k=25 confusion](assign_confusion_k25.png)

**k = 25, the named clusters** (size, held-out assignment):

| clear and distinct (≥ 55%) | overlapping or generic (≤ 30%) |
|---|---|
| Misuses Transitions (54, 100%): the single WildChat prompt template | Misinterprets Instructions (413, **0%**) |
| False Claim Propagation (484, 75%) | Misinterpretation and Deflection (548, 10%) |
| Fabrication of False Details (239, 75%): false scandals and biographies | False Claimant (494, 15%): goes to the two neighbours below |
| Misdiagnosis and Misapplication (663, 70%): code and logic fixes | Fabrication Overreach (236, 15%) |
| Inventive Fabrication (314, 70%): non-existent features and URLs | Unrequested Information Addition (374, 15%) |
| Self-Contradicting Responses (384, 60%) | Inconsistent Task Fulfillment (329, 20%; the namer rated it 3) |
| Unnecessary Detail Addition (441, 60%) | Omission and Misdirection (328, 20%) |
| Language Mismatch Response (210, 60%) | Inconsistent and Unacknowledged Changes (290, 20%) |
| Privacy Violation (133, 55%) | Unnecessary Addition (375, 25%) |
| | Unethical Compliance (367, 30%): sycophancy and going along with harmful requests |

Most-confused pairs (k = 25):
- Fabrication Overreach ↔ Inventive Fabrication (10)
- Fabrication Overreach ↔ Fabrication of False Details (8)
- False Claimant ↔ False Claim Propagation (8)

At **k = 50**, specific categories that were hidden at k = 25 appear and are easy to assign:

| category | held-out assignment |
|---|---|
| Identity Misrepresentation (states the wrong origin, version or persona) | 80% |
| Misclassification and False Justification | 80% |
| Confidentiality Breach | 75% |
| Calculation and Logical Errors | 65% |
| Temporal Misalignment (dates, timelines) | 60% |
| Parameter Fabrication (invents tool-call arguments) | 55% |
| Overly Compliant Validation (sycophancy) | 50% |
| Repetitive Response Syndrome | 50% |
| Self-Contradictory Denials (denies having emotions while using emotional language) | 25% |

But the generic buckets also multiply:
- three "misinterprets instructions" clusters at 0–5%;
- two "unsolicited expansion" clusters at 0–20%;
- "Contextual Inconsistency" at 0%;
- three language clusters that swap with each other.

## Interpretation

- **Naming works for a minority of clusters.**
  - Roughly 10 clusters at k = 25, and 15 at k = 50, get names a reader can apply to new descriptions: held-out assignment of 55–100% against 2–4% chance.
  - These are the concrete behaviours, such as fabrication of specific things, self-contradiction, language switching, privacy breaches, identity and version claims, arithmetic and dates, invented tool parameters, and sycophantic validation.
  - Their names agree with 31's reading of the same clusters.
- **The rest is a broad "didn't do what was asked" region split arbitrarily.**
  - The misinterpret / ignore instruction / add unrequested content / alter content / omit clusters get near-synonymous names, and held-out members go to the wrong sibling. One k = 25 cluster ("Misinterprets Instructions", 413 members) gets 0%.
  - k-means cuts this region where the embedding density says, not where a behaviour boundary is. The LLM can't recover the cut from the names because there isn't a nameable one.
  - Going from k = 25 to k = 50 sharpens the specific categories but also doubles the number of interchangeable generic ones, so overall accuracy falls (42% → 33%).
- **The namer's own coherence rating is useless:** 4 or 5 for almost every cluster, at both k. Held-out assignment is the check to trust.
- **Some names are task genres, not behaviours:** "Translation and Interpretation Errors", "Inconsistent Character Portrayal" (roleplay), and the transition-word template, as in 31.
- **Caveats:**
  - One namer and one assigner, both the same model that wrote the descriptions.
  - The assignment test is an LLM, not a human.
  - One k-means seed.
  - Held-out members come from the same cluster run, so the test checks whether the names describe the clusters, not whether the clusters are stable.
- **Next, if we build on this:**
  - Merge the generic instruction-following clusters, for example with agglomerative merging until the assignment accuracy of each merged cluster passes a threshold, and keep k = 50's specific clusters.
  - Or name hierarchically: coarse family, then specific behaviour.
  - Check the stability of the specific clusters across seeds.
