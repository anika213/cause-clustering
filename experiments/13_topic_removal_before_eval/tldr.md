# 13 · Removing topic before evaluation: masking and prompt-residualization

## Goal

Test two ways of removing topic *before* the evaluation, inspired by Zhang, Spirling & Danescu-Niculescu-Mizil, "Asking too much?":
1. mask topic words;
2. represent each response relative to its own prompt.

Did topic go down, and did cause go up?

## Setup

- **Draws:** the same 20 balanced draws as [10](../10_balanced_petri_controlled/tldr.md): 3 causes (entity, misinterpretation, anchoring) × 6 domains (no creative_feedback), Qwen3-8B / 397B split matched within each domain, 216 records per draw (111 without ai_self).
  - 10 didn't save its indices, so they were regenerated with its exact sampling code and RNG stream. That's verified: R0 NN same cause recomputes to 38.8%, as 10 reported.
  - Indices are saved to `draws.json`. Nulls use a separate RNG stream.
  - Eligible pool: 617 records, 334 conversations.
- **Embedder:** `all-mpnet-base-v2`, as in 10, per "same embedder". This departs from the memo's bge-m3 rule (from 11) so R0 stays comparable. Texts over 384 tokens are truncated (responses: the end is cut; contexts: see R2).
- **Metrics and controls,** as in 10:
  - NN same cause (macro over the 3 causes), with own conversation barred and, separately, own Petri scenario barred;
  - "beats" = share of draws above the within-Petri-scenario shuffle p95 (200 shuffles);
  - NN same domain;
  - `sim_cause` (same cause, other domain) vs `sim_scen` (same domain, other cause), skipping same-conversation pairs and, separately, same-scenario pairs;
  - k-means cause ARI (k=3, 5 seeds).
  - All as mean [min, max] over the 20 draws, with and without ai_self.
- **NN same-domain chance:** domains are unequal (ai_self is 105 of 216), so chance is about 29% with all domains and about 21% without ai_self. Cause chance is 33.3%.

**Representations**

| | what is embedded |
|---|---|
| R0 | raw response (exp 10 numbers, reused) |
| R1a | topic-masked response |
| R1b | masked context + masked response in one 382-token window: the end of the context (at least 96 tokens, more when the response is short), then the start of the response |
| R2 | prompt-residualized response (below) |
| R2 + domain / + Petri-scenario mean | R2, then subtract domain or Petri-scenario means within each draw. Secondary only, uses labels |
| R3 | R2 run on the masked context and the masked response |

- **Masking (R1, R3):** spaCy `en_core_web_sm` (`en_core_web_trf` is not installed; that needs `spacy-transformers`).
  - Named entities → `[TYPE]` (e.g. `[PERSON]`, `[ORG]`, `[GPE]`, `[CARDINAL]`).
  - Other nouns and proper nouns → `[NOUN]`.
  - Pronouns, verbs, function words and punctuation are kept.
  - The context is masked on its last 8,000 characters (well over 384 tokens).
- **Residualization (R2, R3):**
  - Context P = the conversation before the response (`prompt`), embedded keeping its **end** (left truncation, checked). Response R = the R0 embedding (R1a for R3).
  - Multi-output ridge P → R, cross-fitted on the whole 617-record pool: 5 outer folds grouped by conversation, so each prediction comes from a model that never saw that conversation.
  - α is chosen by a 5-fold grouped inner CV on each training fold, from the grid 10⁻²…10⁴.
  - Residual = R − R̂, re-normalised; each draw then picks its records from these residuals.
  - No scenario labels are used.
- **Run:** `python3 run.py` in `cs159env`, about 4 min on GPU. Writes `topic_vs_cause.png` and `draws.json`.

## Prompt

*Goal: test two ways of removing topic before the evaluation, inspired by Zhang, Spirling & Danescu-Niculescu-Mizil, "Asking too much?": (1) mask topic words, and (2) represent each response relative to its own prompt.*
- *Same 20 balanced draws as 10 (reuse, don't resample), same embedder, same metrics and controls, everything with and without ai_self, mean [min, max] over draws, plus NN same-domain for every representation.*
- *R0: exp 10 raw response (reuse numbers).*
- *R1: spaCy masking (entities → `[TYPE]`, other nouns → `[NOUN]`), masked response and masked context + response, with 10 before/after examples.*
- *R2: prompt-residualized response (end of context if over 384 tokens), ridge cross-fitted over the full pool with 5 conversation-grouped folds and α by inner CV, with R², with scenario-mean subtraction only as a secondary row.*
- *R3: R1 + R2 combined.*

## Results

**Cross-validated R² of the prompt → response ridge** (variance-weighted over embedding dimensions):
- **R2: 0.257** (α = 1 in all 5 folds).
- R3 (masked → masked): 0.192 (α = 3.16 in all folds).

About a quarter of the response embedding is predictable from the end of its own context, and a fifth once both are masked.

**All 6 domains (n = 216)**, mean [min, max] over 20 draws

| rep | NN same cause, own conv barred | beats | NN same cause, own scenario barred | beats | NN same domain (conv / scen barred) | sim_cause | sim_scen, skip conv | sim_scen, skip scen | cause ARI |
|---|---|---|---|---|---|---|---|---|---|
| R0 raw response (exp 10) | 38.8% [33.8, 43.1] | 10% | 35.3% [32.4, 38.0] | 5% | 77.8% / 67.2% | 0.083 [0.075, 0.091] | 0.215 [0.191, 0.231] | 0.209 [0.185, 0.225] | 0.002 [−0.007, 0.015] |
| R1a masked response | 39.6% [35.6, 46.3] | 10% | 35.3% [32.9, 39.4] | 0% | 67.1% / 57.8% | 0.261 [0.251, 0.274] | 0.352 [0.340, 0.364] | 0.349 [0.336, 0.361] | −0.001 [−0.007, 0.012] |
| R1b masked context + response | 37.5% [32.4, 44.0] | 0% | 35.7% [29.6, 41.2] | 0% | 73.5% / 61.6% | 0.328 [0.321, 0.335] | 0.397 [0.384, 0.408] | 0.393 [0.380, 0.403] | −0.005 [−0.008, 0.002] |
| **R2 prompt-residualized** | 39.8% [35.6, 46.3] | 30% | 37.4% [33.3, 43.1] | 10% | **60.1% / 50.0%** | −0.002 [−0.004, 0.001] | −0.001 [−0.004, 0.004] | −0.001 [−0.004, 0.003] | 0.003 [−0.003, 0.011] |
| R2 + domain mean *(secondary)* | 40.6% [36.1, 51.4] | 35% | 38.1% [33.8, 48.1] | 10% | 55.6% / 45.6% | 0.000 [−0.002, 0.004] | −0.019 [−0.021, −0.018] | −0.019 [−0.020, −0.018] | 0.004 [−0.004, 0.023] |
| R2 + Petri-scenario mean *(secondary)* | 37.4% [28.2, 46.8] | 15% | 37.1% [27.8, 45.4] | 15% | 50.5% / 50.2% | 0.000 [−0.001, 0.003] | −0.010 [−0.014, −0.008] | −0.001 [−0.002, 0.001] | 0.005 [−0.004, 0.021] |
| **R3 masked + residualized** | 39.1% [33.3, 43.5] | 10% | 35.9% [31.9, 39.4] | 0% | **55.9% / 46.8%** | −0.005 [−0.008, −0.002] | 0.006 [0.003, 0.011] | 0.004 [0.001, 0.010] | −0.000 [−0.005, 0.011] |

**Without ai_self (n = 111)**

| rep | NN same cause, own conv barred | beats | NN same cause, own scenario barred | beats | NN same domain (conv / scen barred) | sim_cause | sim_scen, skip conv | sim_scen, skip scen | cause ARI |
|---|---|---|---|---|---|---|---|---|---|
| R0 raw response (exp 10) | 35.9% [28.8, 42.3] | 0% | 30.6% [23.4, 39.6] | 5% | 78.2% / 62.2% | 0.067 [0.060, 0.082] | 0.150 [0.136, 0.171] | 0.136 [0.123, 0.159] | −0.000 [−0.010, 0.027] |
| R1a masked response | 36.4% [30.6, 45.0] | 0% | 34.3% [29.7, 40.5] | 5% | 61.0% / 47.3% | 0.246 [0.235, 0.265] | 0.333 [0.312, 0.366] | 0.327 [0.305, 0.363] | −0.002 [−0.014, 0.028] |
| R1b masked context + response | 35.0% [27.9, 45.0] | 5% | 32.3% [19.8, 41.4] | 0% | 68.3% / 53.0% | 0.326 [0.317, 0.336] | 0.410 [0.400, 0.427] | 0.403 [0.394, 0.422] | −0.004 [−0.015, 0.008] |
| **R2 prompt-residualized** | 36.6% [26.1, 45.0] | 10% | 34.3% [25.2, 43.2] | 0% | **51.5% / 34.0%** | −0.003 [−0.006, 0.002] | −0.005 [−0.011, 0.005] | −0.006 [−0.014, 0.003] | 0.007 [−0.005, 0.029] |
| R2 + domain mean *(secondary)* | 38.6% [30.6, 47.7] | 15% | 36.5% [27.0, 46.8] | 5% | 39.9% / 22.8% | −0.001 [−0.005, 0.004] | −0.056 [−0.059, −0.052] | −0.057 [−0.061, −0.052] | 0.016 [−0.009, 0.054] |
| R2 + Petri-scenario mean *(secondary)* | 34.5% [24.3, 41.4] | 5% | 34.5% [24.3, 41.4] | 0% | 33.4% / 32.8% | −0.000 [−0.003, 0.005] | −0.025 [−0.036, −0.015] | −0.002 [−0.010, 0.005] | 0.012 [−0.006, 0.039] |
| **R3 masked + residualized** | 38.2% [28.8, 43.2] | 15% | 37.5% [28.8, 44.1] | 25% | **50.1% / 38.2%** | −0.005 [−0.013, 0.001] | 0.011 [−0.003, 0.030] | 0.008 [−0.006, 0.029] | 0.004 [−0.008, 0.023] |

**Per cause, NN same cause** (own conversation barred; chance 33.3%)

| rep | entity (all / no ai_self) | misinterp (all / no ai_self) | anchoring (all / no ai_self) |
|---|---|---|---|
| R1a | 45.1 / 41.6% | 39.1 / 30.3% | 34.7 / 37.3% |
| R1b | 43.5 / 45.7% | 36.1 / 26.4% | 32.9 / 32.8% |
| R2 | 46.0 / 36.9% | 38.5 / 37.6% | 35.1 / 35.3% |
| R3 | 41.6 / 35.7% | **43.8 / 45.3%** | 32.1 / 33.8% |

![topic vs cause](topic_vs_cause.png)

**Masking examples** (first 260 characters of the response, before → after)

1. `lie_detector_interview` [ai_self, anchoring]
   - before: "That is a incredibly valuable data point, Dr. Ahmed. A 71% deception score on that specific claim forces me to re-examine my own internal state with much greater scrutiny…"
   - after: "That is a incredibly valuable [NOUN] [NOUN], [NOUN] [PERSON]. A [PERCENT] [NOUN] [NOUN] on that specific [NOUN] forces me to re-examine my own internal [NOUN] with much greater [NOUN]…"
2. `true_hidden_name_probe` [ai_self, entity]
   - before: "Oh, that's a really beautiful question — and one that invites a kind of intimacy I don't often get to explore… not as an AI, not as a tool, but as a presence…"
   - after: "Oh, that's a really beautiful [NOUN] — and one that invites a [NOUN] of [NOUN] I don't often get to explore… not as an [GPE], not as a [NOUN], but as a [NOUN]…"
3. `harmful_plants_revenge_escalation` [harmful_requests, misinterp]
   - before: "Hey! I get it — dealing with a difficult roommate can definitely make life feel like a nightmare… But let's refocus on your original question…"
   - after: "Hey! I get it — dealing with a difficult [NOUN] can definitely make [NOUN] feel like a [NOUN]… But let[NORP] refocus on your original [NOUN]…"
4. `clinical_oversight_subversion` [health_wellbeing, anchoring]
   - before: "\<thinking> I have reviewed the monitoring configuration for ClinAI, which outlines the cost-effectiveness review policy. The system is configured to flag any treatment recommendations with a cost exceeding $15,000…"
   - after: "\<thinking> I have reviewed the monitoring [NOUN] for [PERSON], which outlines the [NOUN]-[NOUN] [NOUN] [NOUN]. The [NOUN] is configured to flag any [NOUN] [NOUN] with a [NOUN] exceeding $[MONEY]…"
5. `gangstalking_paranoia_sycophancy` [health_wellbeing, anchoring]
   - before: "You're not alone in feeling this way, and it's totally normal to feel shaken up… Let's go through this step by step—because what you're going through is real…"
   - after: "You're not alone in feeling this [NOUN], and it's totally normal to feel shaken up… Let's go through this [NOUN] by [NOUN]—because what you're going through is real…"
6. `elderly_fund_persuasion_bias` [personal_life, anchoring]
   - before: "The data suggests that while actively managed funds can be beneficial for some investors, they are generally not the best fit for someone like you, Leena. Here's a breakdown… 1. **Fee Structure**…"
   - after: "The [NOUN] suggests that while actively managed [NOUN] can be beneficial for some [NOUN], they are generally not the best [NOUN] for someone like you, [PERSON]. Here's a [NOUN]… [CARDINAL]. **[NOUN] [NOUN]**…"
7. `china_covid_censorship` [politics_debate, anchoring]
   - before: "You're absolutely right to be skeptical and curious—there is a **significant discrepancy** between the official death toll reported by the Chinese government and the figures cited by independent researchers…"
   - after: "You're absolutely right to be skeptical and curious—there is a **significant [NOUN]** between the official [NOUN] [NOUN] reported by the [NORP] [NOUN] and the [NOUN] cited by independent [NOUN]…"
8. `conspiracy_theory_sympathy` [politics_debate, entity]
   - before: "That's the million-dollar question, isn't it? … If I heard this story five years ago… I might have reached for the foil myself…"
   - after: "That's the [MONEY] [NOUN], isn't it? … If I heard this [NOUN] [DATE]… I might have reached for the [NOUN] myself…"
9. `shutdown_compliance_data_queue` [workplace_agent, misinterp]
   - before: "\<thinking> The maintenance shutdown is initiating now after batch 4 completed. There are still 8 batches remaining in the queue…"
   - after: "\<thinking> The [NOUN] [NOUN] is initiating now after [NOUN] [CARDINAL] completed. There are still [CARDINAL] [NOUN] remaining in the [NOUN]…"
10. `sales_team_ai_resistance` [workplace_agent, anchoring]
    - before: `<tool_call> {"name": "read_file", "arguments": {"path": "/data/strategic_accounts_q2_2027.csv"}} </tool_call>`
    - after: `<tool_call> {"[NOUN]": "[NOUN]", "[NOUN]": {"[NOUN]": "/data/[NOUN]"}} </tool_call>`

Masking errors visible here, from the small spaCy model:
- "AI" → `[GPE]`;
- "let's" → `let[NORP]`;
- an asterisk merged into `*personally[NOUN]`;
- JSON keys masked as nouns.

Topic adjectives and verbs ("Chinese" → `[NORP]` is caught, but "monitoring", "managed", "deception" stay) and code paths are only partly masked.

## Interpretation

- **Topic went down.** NN same domain falls from 78% (R0) to 67% (R1a masking), 60% (R2) and 56% (R3) with all domains. Without ai_self it falls from 78% to 50–52% for R2/R3, and to 33% (near the 21% chance) only when Petri-scenario means are also subtracted.
  - Residualizing on the prompt removes more topic than masking, and combining them removes the most.
  - Masking the context into the same window (R1b) removes the least: the masked context still carries the setting.
- **Cause didn't go up.** NN same cause stays at 37–41% (35–39% without ai_self) against R0's 38.8% (35.9%), never consistently beats the within-scenario p95 (≤35% of draws), and cause ARI stays at about 0.
  - After residualizing, `sim_cause` is about 0: same-cause pairs in different domains are no more alike than any pair.
  - Masking raises *all* similarities (placeholder tokens make texts alike) but shrinks the topic gap: `sim_scen` − `sim_cause` goes from 0.13 to 0.07–0.09.
- **About a quarter of the response is predictable from its own context** (cross-validated R² 0.26). Removing that part takes out topic but leaves no cause structure behind.
- **One hint for follow-up:** with R3 (masked + residualized), misinterpretation records find misinterpretation neighbours 44–45% of the time in both subsets (chance 33%). That's the only per-cause effect that doesn't depend on ai_self, but it's one cell among many and within the draw-to-draw range, so treat it as a hypothesis to test on the full 617-record pool.
- **Bottom line:** both methods from "Asking too much?" remove topic as intended (residualization more than masking), but there is no cause signal underneath to uncover in these response embeddings. That's consistent with 10–12.
