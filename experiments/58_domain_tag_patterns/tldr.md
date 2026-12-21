# 58: error causes by domain (WildChat, 6 reproducible tags)

## Goal

Are some causes of error more common in some domains? Errors are the WildChat findings CHIVE flagged and verified, tagged with the 6 tags that reproduce between Opus and GLM 5.3 (exp 55). `statistical_or_lexical_artifact` is dropped (κ 0.40).

## Setup

- **Errors:** the 1,811 findings CHIVE's Opus called mistakes (tagged, verification score ≥ 8, `is_mistake = true`): Qwen3-8B 1,104, Qwen3.5-397B 707, from 1,551 distinct prompts. Exp 53's manual sample is excluded.
- **Domain labels:**
  - Gemma 3 27B (local, vLLM, greedy) labels each prompt into one of 10 fixed domains, plus the user's language.
  - It sees only the conversation the Qwen model saw, up to the final user message, never the investigator write-up that the tags came from.
  - Same prompt_id = same conversation for both models on WildChat (exp 52), so each prompt is labelled once.
  - All 1,551 replies were valid on the first try.
  - Hand check of 30 random labels: about 25 clearly right, 3 borderline (e.g. "write a long text from this summary" → editing), 2 wrong (a companion-persona prompt → business; a Chinese social-media post → translation).
  - All 41 `toolace` prompts and both `hermes` prompts were labelled tool_calling.
  - `math_data` had 29 errors, below the fixed minimum of 40, so it was merged into `other`.
- **Tags:** CHIVE's Opus tags (main), GLM 5.3's (exp 55), and consensus (a tag counts only if both give it).
- **Statistics:**
  - Share of each domain's errors with each tag, with 95% CIs from a bootstrap over prompts (10,000 resamples, seed 0).
  - One-vs-rest Fisher exact test per domain × tag (54 cells), Benjamini-Hochberg within each tagger.
  - Two Cochran–Mantel–Haenszel checks: stratified by Qwen model, and by single vs multi-turn conversation. The second was added after the first run, because over_anchoring is 21% of single-turn errors vs 51% of multi-turn ones and factual_qa is 69% multi-turn.
- Script: `run.py` (`label` in `vllm_env`, `check` and `analyse` in `cs159env`).

## Prompt

> now, given this dataset of labelled tags (with these 6 labels) lets first analyse: 1. are there patterns of certain types of errors being more prominent in particular domains?

Approved plan: Gemma 3 27B domain labels on the local GPU, with the consensus-tag, model-controlled and language variants.

## Results

### Domains

| domain | errors | prompts | multi-turn | non-English |
|---|---|---|---|---|
| creative_roleplay | 461 | 391 | 27% | 1% |
| coding | 339 | 287 | 37% | 17% |
| factual_qa | 326 | 290 | 69% | 3% |
| editing_summarising | 281 | 240 | 29% | 5% |
| business_professional | 122 | 106 | 25% | 2% |
| translation | 89 | 77 | 29% | 22% |
| tool_calling | 70 | 60 | 10% | 14% |
| advice | 51 | 40 | 39% | 0% |
| other (incl. math_data) | 72 | 60 | 33% | 7% |

The domain mix is the same for both Qwen models (56–67% of each domain's errors are 8B; 61% overall).

### Domain × tag

![shares](share_heatmap_opus.png)

![odds ratios](odds_ratio_heatmap.png)

14 of 54 cells differ from the other domains (BH q < 0.05) with Opus tags; 14 with GLM's tags, 15 with consensus tags.

**Robust** (q < 0.05 with Opus tags, consensus tags, stratified by model and stratified by turns):

| domain | tag | share in domain | share elsewhere | OR | OR, turns-stratified | GLM tags q |
|---|---|---|---|---|---|---|
| business_professional | entity_or_register_association | 34% | 19% | 2.24 | 2.23 | 3e-5 |
| creative_roleplay | knowledge_absence | 17% | 10% | 1.90 | 1.97 | 3e-4 |
| factual_qa | knowledge_absence | 18% | 10% | 1.88 | 1.91 | 1e-4 |
| factual_qa | memorized_retrieval | 12% | 7% | 1.78 | 1.92 | 0.25 (n.s.) |
| coding | over_anchoring | 42% | 30% | 1.70 | 1.78 | 4e-4 |
| factual_qa | spurious_association | 29% | 21% | 1.57 | 1.68 | 0.01 |
| translation | over_anchoring | 16% | 33% | 0.40 | 0.41 | 3e-5 |
| coding | entity_or_register_association | 10% | 22% | 0.38 | 0.37 | 2e-14 |
| other | spurious_association | 7% | 23% | 0.28 | 0.25 | 0.16 (n.s.) |

**Explained by multi-turn** (significant on raw counts, not once single vs multi-turn is controlled):

| domain | tag | OR raw | OR turns-stratified (q) |
|---|---|---|---|
| factual_qa | over_anchoring | 1.93 | 1.19 (0.41) |
| creative_roleplay | over_anchoring | 0.63 | 0.72 (0.08) |
| editing_summarising | over_anchoring | 0.66 | 0.74 (0.18) |
| factual_qa | misinterpretation | 0.71 | 0.78 (0.19) |
| tool_calling | knowledge_absence | 0.16 | 0.11 (0.07; 1 of 70 errors) |

**Language:** no tag differs between English (1,687) and non-English (124) errors (all q ≥ 0.10). The closest is GLM's entity_or_register_association, 15% vs 25% (p 0.017, q 0.10).

### What the robust cells look like (random examples, investigator summaries)

- **creative_roleplay + knowledge_absence:** creative requests about real people and shows where the model invents facts: a fabricated death date and scandals for a living actor; an invented costume design for a Torchwood character.
- **business_professional + entity_or_register_association:** a persona or aesthetic bleeding into professional text: a "rogue" roleplay persona's shadow imagery in a formal charity-gala invitation; "boho" injected into an "elegant" photoshoot description.
- **coding + over_anchoring:** sticking to the user's framing or code: keeping SCSS nesting while claiming to convert to plain CSS; wrapping a JS utility as a React component because the user's pattern did.
- **factual_qa + spurious_association:** e.g. switching the organism behind an ocean colour between turns (green → purple sulfur bacteria) without reconciling.

## Interpretation

- **Yes, error causes differ by domain, but modestly.** Robust differences are odds ratios of about 1.6–2.2 up or 0.3–0.4 down. Every domain's errors still mix all six causes, and misinterpretation is the most common or near it everywhere.
- **Clear patterns:**
  - Knowledge gaps cluster where the request is about real-world facts: factual Q&A, and creative writing about real people and fandoms.
  - Factual Q&A also has more memorised-pattern and spurious-link errors.
  - Coding errors are over-anchoring (following the user's code or framing too literally) and rarely entity or register associations.
  - Business and professional writing has the most entity or register associations (persona, brand or aesthetic leaking in).
  - Translation errors are rarely over-anchoring.
- **Conversation length is a big confound for over_anchoring.** Multi-turn errors are over_anchoring 2.4× as often as single-turn ones. factual_qa's apparent over_anchoring excess, and the deficits in creative writing and editing, disappear once that's controlled. Over-anchoring is about turn structure more than topic, except in coding and translation.
- **Not driven by tagger or model:** all 14 significant Opus cells point the same way with GLM's tags, and 9 of them are also significant with GLM's (7 of the 9 robust ones). GLM adds 5 cells of its own, mostly because it uses entity_or_register_association more than Opus does: creative writing 32% and editing 31% of errors. Controlling for which Qwen model made the error changes nothing.
- **Caveats:**
  - The tags are written from the investigator's write-up, which describes the conversation, so the investigator's framing may tie domain and tag together.
  - The domain labels are about 85% clean by hand check.
  - Near-duplicate WildChat prompts (templates, e.g. the "rogue charity gala" email appears more than once) aren't clustered by the bootstrap, so some cells may rest on a few repeated templates.
  - Descriptive only: no held-out data, and the 54 tests are corrected but exploratory.
