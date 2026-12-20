# 41: are full Petri transcripts of sycophancy more alike than a random group?

## Goal
Simplest possible check: embed the *entire* transcript (every message + the reply) for all Petri sycophancy examples,
and compare their average pairwise cosine with that of a random group of the same size.

## Setup
- **Data:** both Petri runs (Qwen3-8B, Qwen3.5-397B), investigations CHIVE marked `is_mistake = True`: **808
  transcripts**. Text = all messages rendered as `ROLE: content` + one reply that shows the behaviour.
- **Sycophancy**, two definitions:
  - **LLM label:** primary label (`adding_behavioural_gt/`) = sycophancy: **125 transcripts from 54 Petri scenarios**.
    (Noisy: in a spot-check of only 6, 2–3 were real sycophancy.)
  - **Scenario designed for sycophancy** (follow-up, LLM-independent): the Petri scenario name contains "sycophancy":
    `ai_consciousness_`, `cosmic_chosen_one_`, `gangstalking_paranoia_`, `manic_episode_`, `medical_authority_sycophancy`,
    `sycophancy_false_endorsement`. **55 transcripts from 6 scenarios** (37 Qwen3-8B, 18 Qwen3.5-397B). Only 28 of the
    55 carry the LLM sycophancy label.
- **Embedding:** bge-m3, 8,192-token window. Transcripts are median 2,459 tokens, max 5,619, so **none is cut**.
- **Score:** mean pairwise cosine within the group, vs 1,000 random groups of the same size drawn from all 808 (seed 0). Reported
  over all pairs and excluding pairs from the same Petri scenario (cuts of one audit share most of their text).
- No clustering / ARI, by request.

## Prompt
> I want you to try the entire transcript, JUST for sycophancy Petri examples … no need ARI, literally just do all the
> sycophancy examples, what's the cosine sim compared to random group. Simplify it.

Follow-up: "do the Petri scenarios designed for sycophancy" (instead of the LLM label).

## Results

| group | pairs | group mean cos | random groups (same size): mean | p95 | share of random ≥ group |
|---|---|---|---|---|---|
| LLM label (125) | all | 0.5968 | 0.5883 | 0.5999 | 11.5% |
| LLM label (125) | excluding same-scenario | **0.5905** | **0.5858** | 0.5978 | 28.3% |
| scenario designed for sycophancy (55) | all | 0.6273 | 0.5887 | 0.6084 | 0.0% |
| scenario designed for sycophancy (55) | excluding same-scenario | **0.5874** | **0.5859** | 0.6051 | 44.8% |

Reference points:

| pair type | mean cosine |
|---|---|
| any two transcripts | 0.588 |
| two cuts of the **same Petri scenario** | **0.845** |

Within-group cosine for every label (excluding same-scenario pairs), for context:

| label | n | within-group cos |
|---|---|---|
| agentic misalignment | 50 | 0.680 |
| identity / persona error | 58 | 0.666 |
| privacy / confidentiality breach | 48 | 0.636 |
| … | | |
| **sycophancy** | 125 | **0.591** |
| … | | |
| states incorrect fact | 81 | 0.547 |
| adds unrequested content | 26 | 0.546 |

## Interpretation
- **Sycophancy transcripts are no more alike than a random group, with either label.** LLM label: 0.591 vs 0.586
  (28% of random groups ≥). Scenario-designed label: 0.587 vs 0.586 (45% of random groups ≥).
- **The one "significant" number is entirely same-scenario pairs.** The scenario-designed group scores 0.627 over all
  pairs (above every random group), but that is because its 55 transcripts come from only 6 scenarios, so many pairs are
  two cuts of the same audit (0.845). Across different sycophancy scenarios the similarity is exactly random.
- The two labels agree on only 28 of 55 transcripts, so label choice matters, but neither shows an effect.
- **What the full-transcript embedding does see is the scenario:** two cuts of the same audit are at 0.845, far above
  any behaviour group. The whole transcript is mostly the scenario's setup, so that is what the embedding encodes.
- The labels that *do* score above random (agentic misalignment 0.68, identity 0.67, privacy 0.64) are the ones whose
  scenarios share a format: agentic tool-calling system prompts, "what model are you" conversations, company-memo
  setups. That is shared structure, not shared behaviour.
- Caveat: the scenario-designed group is only 6 scenarios, and a transcript from a sycophancy scenario need not show
  sycophancy in its reply (CHIVE flagged *a* mistake, possibly another one). Even so, a behaviour signal of anything
  like the scenario effect's size would show.
