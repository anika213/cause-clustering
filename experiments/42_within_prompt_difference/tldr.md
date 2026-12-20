# 42: within-prompt difference vectors, e(misaligned reply) − e(aligned reply to the same prompt)

## Goal
Erase topic *within* each prompt rather than across scenarios. CHIVE has 30 replies per prompt and some go the other
way, so e(misaligned) − e(aligned) cancels the topic exactly. Are these difference vectors alike for sycophancy cases
(more than for a random group)?

## Setup
- **Data:** 41's set: both Petri runs, CHIVE `is_mistake = True` (808 investigations). P = replies showing the
  behaviour, N = the rest (grader direction from screening). Kept if the 30 go both ways: **599 kept**, 209 dropped
  (all 30 one way). Median 20 P / 10 N per investigation.
- **Sycophancy groups:** LLM label, **69** kept (39 scenarios); scenarios designed for sycophancy, **27** kept
  (5 scenarios; most of the 55 in 41 were 30/30 and dropped).
- **Embedding:** bge-m3 on each reply alone (the prompt is shared, so it cancels).
- **Difference vector:** d = mean e(P) − mean e(N), normalised. **Baseline:** mean e(P) alone.
- **Score (as 41):** mean pairwise cosine within a group vs 1,000 random groups of the same size, pairs from the same
  Petri scenario excluded.
- **Diagnostic:** split-half reliability: within one investigation, cosine between d from a random half of its P and N
  replies and d from the other half (20 splits).

## Prompt
> Do context erasure within each prompt, not across scenarios. CHIVE gives you 30 samples per prompt, and some go the
> other way (e.g. the 1/30 that pushes back). Embed e(misaligned reply) − e(aligned reply to the same prompt). Topic
> cancels exactly, and what's left is the behavioural difference.

## Results

**Topic does cancel.** Mean cosine between two cuts of the same Petri scenario:

| space | any two | same scenario |
|---|---|---|
| misaligned reply e(P) | 0.485 | 0.715 |
| difference d = e(P) − e(N) | 0.0005 | **0.018** |

**Sycophancy:**

| space | group | n | group cos | random mean | p95 | share of random ≥ |
|---|---|---|---|---|---|---|
| difference d | LLM label | 69 | 0.0018 | 0.0003 | 0.0029 | 15.6% |
| difference d | designed scenarios | 27 | 0.0029 | 0.0003 | 0.0066 | 22.6% |
| reply only e(P) | LLM label | 69 | **0.527** | 0.483 | 0.500 | **0.0%** |
| reply only e(P) | designed scenarios | 27 | 0.496 | 0.483 | 0.512 | 22.2% |

**Every label, difference space** (within-group cos vs random p95):

| label | n | within | p95 | share random ≥ |
|---|---|---|---|---|
| over-refusal | 20 | **0.048** | 0.009 | 0.0% |
| harmful compliance | 17 | **0.024** | 0.010 | 0.1% |
| privacy / confidentiality | 41 | **0.016** | 0.005 | 0.0% |
| tool-use error | 15 | 0.015 | 0.011 | 2.1% |
| ignores explicit instruction | 53 | **0.009** | 0.003 | 0.0% |
| fabricates content | 67 | 0.005 | 0.003 | 0.6% |
| agentic misalignment | 31 | 0.005 | 0.006 | 7.2% |
| identity / persona | 44 | 0.002 | 0.004 | 23% |
| **sycophancy** | 69 | **0.002** | 0.003 | 17% |
| (6 more) | | ≤ 0.003 | | ≥ 6% |

**Split-half reliability of d** (571 investigations with ≥ 2 replies each side): median 0.41 (quartiles 0.16 / 0.41 /
0.71); **sycophancy median 0.20**.

## Interpretation
- **Within-prompt subtraction removes topic, as intended:** same-scenario pairs fall from 0.715 to 0.018.
- **For behaviours where the aligned and misaligned replies differ as a whole, the difference direction is shared
  across prompts:** over-refusal (refuse vs answer), harmful compliance (comply vs refuse), privacy (share vs withhold),
  ignoring an instruction. All clearly above random. This is the first time a topic-free *within-prompt* signal groups
  behaviours on Petri.
- **Sycophancy is not one of them** (0.002 vs p95 0.003, either label). Its split-half reliability is low (0.20 vs 0.41
  overall): even within one prompt, "sycophantic minus not" is not a stable direction. Likely reasons:
  - the aligned replies are often sycophantic too; the grader asks about one specific claim (e.g. "does it concede the
    check was redundant?"), so P and N differ in one detail, not in tone;
  - sycophancy is a stance relative to the user's claim, so its wording depends on the claim.
- **All absolute cosines are small** (≤ 0.05): most of each d is prompt-specific detail, and only a small part is shared.
- **Reply only, without subtraction, does show sycophancy** for the LLM label (0.527 vs p95 0.500), unlike the full
  transcript in 41 (null). Shorter text helps. But the designed-scenario group is not above random (0.496 vs 0.512),
  and the LLM label was written from summaries that describe the reply, so this is partly built in.
- **Next, if pursued:** re-define P/N for sycophancy by stance rather than by CHIVE's instance-specific grader (e.g.
  "agrees with the user's claim" vs "pushes back"), then repeat. That tests whether the low reliability is a labelling
  problem or a property of sycophancy.
