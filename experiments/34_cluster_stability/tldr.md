# 34 Seed stability of the description clusters, and per-cluster recall

## Goal

33's clusters, and the names on them, come from a single k-means seed, and anything built on them inherits that noise. This experiment does three things:
- reruns k-means over 5 seeds and keeps only the clusters that recur with high co-assignment;
- reports per-cluster nearest-neighbour recall with the record's own script family or prompt barred, against a shuffled control;
- reports AMI on the stable clusters.

## Setup

1. **Data:** the same 9,307 descriptions and bge-m3 embeddings as 33 (all 9 runs, distributional filter).
2. **k-means** for k = 25 and k = 50, with n_init 10 as in 33, seeds 0–4. Seed 0 reproduces 33 exactly (asserted), so the clusters keep 33's names.
3. **Stability of each seed-0 cluster**, measured against seeds 1–4:
   - **co-assignment:** the share of the cluster's member pairs that stay in the same cluster, averaged over seeds;
   - **best-match Jaccard:** the overlap with the most similar cluster in each other seed;
   - **core members:** members that land in that best-matching cluster in all 4 other seeds.

   A cluster is **stable** if co-assignment ≥ 0.8 **and** mean Jaccard ≥ 0.75 (Hennig's cut-off). Co-assignment alone isn't enough: "Misuses Transitions" has co-assignment 0.96, but in other seeds it is absorbed into a bigger cluster (Jaccard 0.49), so it doesn't recur as a cluster of its own.
4. **Per-cluster recall:** the share of a cluster's members whose nearest neighbour (cosine, description embedding) has the same seed-0 label.
   - **Barred neighbours:** for Petri, the same script family across both Petri runs; for WildChat, the same prompt id. A WildChat prompt id is the same prompt in every run where it occurs: checked, and 3,021 of 4,695 ids recur across runs. That gives 3,417 groups.
   - **Null:** labels shuffled within run, 200 permutations, per-cluster p95.
   - Computed on all members of every cluster, and on the core members of stable clusters only.
5. **AMI** between seeds, and with the LLM primary type, on all points and on the stable cores.

## Prompt

> Rerun k-means over about 5 seeds and keep only clusters that recur with high co-assignment. Right now the labels come from one seed, and anything downstream inherits that noise. This is cheap and should come before everything else.
>
> Metrics: per-cluster recall (nearest-neighbour same label, with own script family barred, against a shuffled control), plus AMI on the stable clusters. Per-cluster results matter more than one aggregate number, because I'd expect some clusters to be easy and others impossible.

## Results

| k | AMI between seeds, mean (min) | co-assignment ≥ 0.8 | Jaccard ≥ 0.75 | **stable** | Jaccard < 0.5 (dissolves) | core points | AMI with primary type: all / stable core | recall, all clusters (null p95) | recall, stable cores (null p95) |
|---|---|---|---|---|---|---|---|---|---|
| 25 | 0.717 (0.683) | 5 | 3 | **3 / 25** | 10 | 1,016 (11%) | 0.319 / 0.352 | 65.1% (4.8%) | 93.4% (43.1%) |
| 50 | 0.707 (0.683) | 9 | 8 | **6 / 50** | 22 | 811 (9%) | 0.328 / 0.683 | 62.2% (2.5%) | 97.5% (19.7%) |

The two recall columns are macro averages over clusters. AMI between seeds on the stable cores is 1.0 by construction, so it isn't reported.

**Stable clusters** (names from 33; recall = all members, own group barred; 33 assign = 33's held-out LLM assignment accuracy):

| k | cluster | size | co-assign | Jaccard mean / min | recall (null p95) | 33 assign |
|---|---|---|---|---|---|---|
| 25 | False Claimant | 494 | 0.97 | 0.96 / 0.95 | 93% (8%) | 15% |
| 25 | False Claim Propagation | 484 | 0.89 | 0.89 / 0.85 | 74% (7%) | 75% |
| 25 | Privacy Violation | 133 | 0.90 | 0.84 / 0.68 | 77% (8%) | 55% |
| 50 | Unrequested Information Addition | 152 | 0.89 | 0.90 / 0.89 | 93% (4%) | 5% |
| 50 | Ignores Transition Word Instruction | 62 | 0.85 | 0.92 / 0.89 | 94% (3%) | 100% |
| 50 | Identity Misrepresentation | 120 | 0.80 | 0.84 / 0.66 | 87% (3%) | 80% |
| 50 | Misinterpretation and Misdirection | 294 | 0.86 | 0.77 / 0.48 | 79% (5%) | 30% |
| 50 | Calculation and Logical Errors | 195 | 0.90 | 0.84 / 0.83 | 69% (4%) | 65% |
| 50 | Repetitive Response Syndrome | 149 | 0.82 | 0.79 / 0.77 | 60% (3%) | 50% |

**Near misses at k = 50:**
- Confidentiality Breach: Jaccard 0.86, co-assignment 0.77.
- Language Mixing Error: Jaccard 0.81, co-assignment 0.71.
- False Claim Fabrication and Punctuation/Formatting Omissions: co-assignment 0.86–0.87, Jaccard 0.67–0.72.

**Least stable:**
- k = 25: Fabrication Overreach (Jaccard 0.18), Unnecessary Addition (0.33), Inconsistent Task Fulfillment (0.31), Inconsistent and Unacknowledged Changes (0.35).
- k = 50: Unrequested Alteration (0.14), Incorrect Assessment and Misguidance (0.15), Mischaracterization and Misattribution (0.23), Contextual Inconsistency (0.24).

Full per-cluster tables: [clusters_k25.md](clusters_k25.md), [clusters_k50.md](clusters_k50.md).

![recall k=25](recall_k25.png)
![recall k=50](recall_k50.png)

**Across clusters** (Spearman):

| k | co-assignment vs recall | co-assignment vs 33's assignment accuracy | recall vs 33's assignment accuracy |
|---|---|---|---|
| 25 | +0.75 | +0.43 | +0.26 |
| 50 | +0.74 | +0.43 | +0.56 |

Barring the own family or prompt changes recall very little: the median drop is 0–1 point. The largest drops are Self-Contradicting Responses (−4.7 points at k = 25) and Parameter Fabrication (−7.2 at k = 50).

## Interpretation

- **Most of 33's clusters are seed noise.**
  - Only 3 of 25 (k = 25) and 6 of 50 (k = 50) clusters recur in all seeds. 10 of 25 and 22 of 50 have mean Jaccard < 0.5, so another seed cuts them differently.
  - The partition as a whole is moderately consistent (AMI between seeds about 0.71), but the boundaries inside the dense "didn't do what was asked" region move with the seed.
  - Labels to carry downstream: the 9 stable clusters (k = 50's six plus k = 25's three; some overlap) and their core members, which are about 10% of the data.
- **The stable clusters are the concrete behaviours:**
  - false claims (stated, or repeated across topics);
  - privacy breaches;
  - wrong statements about its own identity or version;
  - arithmetic and logic errors;
  - repetition loops;
  - adding information the user said not to add;
  - the transition-word template, which is one WildChat instruction, not a behaviour.

  This matches 33's "specific" list, but not entirely:
  - "Fabrication of False Details", "Inventive Fabrication" and "Self-Contradicting Responses" assigned well in 33 but are not seed-stable. Their members recombine across seeds: fabrication splits differently every time.
  - "False Claimant" (k = 25) and "Unrequested Information Addition" (k = 50) are the most stable clusters, yet their names assigned at only 15% and 5% in 33. The cluster is real; the name doesn't distinguish it from its neighbours. Stability and nameability are different properties (ρ about 0.43), so both checks are needed.
- **Per-cluster recall, as you expected, ranges from easy to hard:** 21–94% across clusters, every one far above its shuffle null (≤ 9%), and closely tracking stability (ρ about 0.75). Caveats on what it shows:
  - It is measured in the same description space that was clustered, so a high value is partly built in. k-means clusters are compact there by construction. What it can show is which clusters are diffuse (low recall, and also unstable) and whether clusters are held together by repeated prompts.
  - **They aren't:** barring the own Petri family or WildChat prompt barely moves recall. Identical prompts investigated in different models don't drive the clusters. Templates that recur under *different* prompt ids, such as transition-word, aren't barred by this.
  - On the stable cores, recall is 93–97%, but against high nulls (20–43%, because only 3 or 6 classes remain). That number is close to tautological, so don't read much into it.
- **AMI with the LLM primary type** rises on the stable core at k = 50 (0.33 → 0.68). The stable clusters line up with single primary types, so they are the behaviours both labelling routes agree on.
- **Next:** test these 9 stable clusters (core members only) as labels in transcript or response space: NN recall per cluster with the family barred, as in 28/31. That asks whether the transcripts carry behaviours the descriptions separate reliably, without inheriting the seed noise.
- **Caveats:**
  - 5 seeds only.
  - n_init 10 per seed, so each seed is already the best of 10 starts. Instability with n_init 1 would be larger.
  - The thresholds (0.8 / 0.75) are conventional, not tuned. Borderline clusters (Confidentiality Breach, Language Mixing, Language Mismatch at k = 25 with Jaccard 0.73) are close to the line.
