# 59: which kinds of edit remove which causes of error?

## Goal

Do particular kinds of prompt edit (the investigator's counterfactual experiments) tend to remove particular causes of error? Causes are CHIVE's tags, limited to the 6 that reproduce (exp 55).

## Setup

- **Edits:** every counterfactual edit in CHIVE's `binary_counterfactual_questions.jsonl` on a tagged finding, for exp 60's six WildChat runs (Llama 3.1 8B, Qwen3-8B ± thinking, Gemma 3 27B, Qwen3.5-397B ± thinking). That's 21,479 edits on 6,838 findings, with exp 53's sealed sample prompts left out.
  - Main set: findings Opus called mistakes, 16,047 edits on 5,187 findings (about 3 edits each).
  - Variant: every tagged finding.
- **Each edit has:**
  - a plain-text description;
  - whether it moved the behaviour (`supported`, 48%, or `inert`);
  - the behaviour rate before and after (out of 30 replies);
  - how clean the edit was.
- **Fix** = a supported edit that lowered the behaviour rate: 40% of all edits. 17% of supported edits *raised* the behaviour (e.g. 0/30 → 30/30) and are not counted as fixes.
- **Fix type:**
  - Gemma 3 27B (local, vLLM, greedy) sorts each edit description into one of 12 types. It sees only the description, never the finding's tags or behaviour question.
  - **Revision.** The list was revised once after a hand check of 30 labels and before any analysis. Ordinary word, number or topic swaps had no type and were landing in `change_entity`. I added `swap_word_or_detail`, narrowed `change_entity` and `remove_user_claim`, and added two rules. The first labels are kept in `raw/fix_types_v1.jsonl`.
  - **Second hand check of 30:** about 24 clearly right, 4 borderline (edits that change several things), 2 wrong.
  - All valid after retries.
- **Test:** for each tag × fix type, the success rate of that fix type on findings *with* the tag vs findings *without* it.
  - Cluster bootstrap over findings (2,000 resamples, seed 0), two-sided bootstrap p, BH over the 72 cells with ≥ 10 edits each side. The bootstrap size puts a floor of about 0.007 on q.
  - Checked with clean edits only (`minor_targeted`) and with GLM's tags (Qwen 8B / 397B runs only).
- Script: `run.py` (`label` in `vllm_env`; `check`, `analyse [--all-findings]` in `cs159env`).

## Prompt

> lets explore a couple more data analytical questions before we commit to a hypothesis: 1. are there certain fixes (experiments) which correspond to fixing certain behaviours?

The approved plan included the circularity caveat below. The user asked for exp 60 first, then "go ahead with 59". The all-findings variant follows the user's point in exp 60 that the is_mistake filter differs by model.

## Results

### Fix types overall (Opus-mistake findings)

| fix type | share of edits | success | made it worse |
|---|---|---|---|
| swap word or detail | 26% | 39% | 8% |
| change prior turns | 14% | 30% | 9% |
| change entity | 11% | 43% | 7% |
| strengthen instruction | 9% | **50%** | 8% |
| remove extra content | 8% | 30% | 7% |
| remove user claim | 6% | 39% | 9% |
| supply information or isolate | 6% | 41% | **21%** |
| change persona or system | 6% | 37% | 9% |
| add context | 5% | **50%** | 10% |
| clarify request | 4% | 44% | 10% |
| change language or format | 2% | 35% | 12% |
| other | 2% | 34% | 10% |

### No cause resists editing

| tag | findings | at least one edit fixed it | success per edit |
|---|---|---|---|
| all | 5,187 | 63% | 39% |
| over_anchoring | 1,614 | 64% | 40% |
| misinterpretation | 1,898 | 66% | 41% |
| knowledge_absence | 543 | 60% | 36% |
| spurious_association | 1,178 | 58% | 38% |
| memorized_retrieval | 440 | 68% | 40% |
| entity_or_register_association | 1,084 | 65% | 40% |

### Which fix works on which cause

![fix success](fix_success_heatmap.png)

**Robust** (q < 0.05 with Opus tags, clean edits only, GLM tags, and all tagged findings):

| cause | fix type | success with the tag | without | difference |
|---|---|---|---|---|
| misinterpretation | clarify request | 55% | 30% | +25 pp [+18, +32] |
| knowledge_absence | add context | 67% | 46% | +21 pp [+13, +30] |
| memorized_retrieval | change entity | 61% | 41% | +21 pp [+14, +28] |
| over_anchoring | change prior turns | 38% | 21% | +17 pp [+13, +21] |
| misinterpretation | remove extra content | 35% | 27% | +9 pp [+4, +13] |

**Significant with Opus tags but not every check:**
- memorized_retrieval + strengthen instruction: 62% vs 49% (GLM n.s.).
- entity_or_register + "other": n = 75 (GLM n.s.).
- Weaker than elsewhere:
  - over_anchoring + clarify request: 35% vs 49% (clean edits q 0.053);
  - knowledge_absence + change prior turns: 20% vs 31%;
  - knowledge_absence + swap word or detail: 33% vs 40%;
  - spurious_association + remove extra content / supply information: about −11 pp each;
  - memorized_retrieval + change prior turns: 22% vs 31%;
  - memorized_retrieval + change language or format: 6%, n = 16.

**Expected pairings that don't show up:**
- **entity_or_register_association + change entity:** 47% vs 41%, +6 pp [+1, +11], q 0.06. Investigators try entity swaps much more on these findings (+11 pp of their edits), but the swaps work only slightly better there than on any other finding. Changing the persona or system prompt doesn't work better either (39% vs 36%).
- **over_anchoring + remove user claim:** 42% vs 37%, q 0.22. For over-anchoring, removing earlier turns works better than removing the user's assertion.

### What investigators try

Share of each cause's edits by type, compared with other findings:
- over_anchoring findings get +14 pp more prior-turn edits.
- entity_or_register +11 pp and spurious_association +9 pp more entity swaps.
- knowledge_absence +10 pp more supply-information edits.

So edit choice follows the investigator's hypothesis, as expected.

### Without the is_mistake filter

All five robust pairings hold on every tagged finding (6,838 findings), with similar sizes (+13 to +21 pp). Findings with memorized_retrieval or entity_or_register_association, which are mostly the large models' non-mistakes, are fixed slightly more often: 76% and 69% have at least one fix.

## Interpretation

- **Some causes do come with their own fix, but the clearest pairings are partly built in.**
  - The tagger read the investigator's write-up, which describes these same edits. "Clarifying the request fixed it" is part of why a finding gets tagged misinterpretation, and "removing the earlier turn fixed it" part of why it gets over_anchoring.
  - So misinterpretation ↔ clarify and over_anchoring ↔ prior turns mostly confirm that the tags mean what they say.
  - Their size is still informative: even for its "own" cause, the matching fix works only 38–55% of the time.
- **The less obvious results:**
  - **Memorized retrieval breaks when the named entity is swapped** (61% vs 41%), and when the instruction is made more explicit (62%). That fits recalled content being keyed to a specific name or title, which a strong instruction can override.
  - **Knowledge gaps are fixed by adding context** (67%, the highest success in the table) and resist prior-turn and wording changes. Supplying the fact directly ("supply information or isolate") does *not* work better (37% vs 42%). This category also makes the behaviour worse more often than any other (21%), likely because replacing the whole prompt changes too much.
  - **Entity/register associations aren't especially fixed by swapping the entity or the persona.** Investigators try entity swaps much more often here, but those swaps succeed only slightly more than they do on other findings. Two possible reasons: what triggers the association may be more spread out than one name, or the tag doesn't pick out one mechanism.
  - **Spurious associations are the hardest to fix with a targeted edit:** lowest "at least one fix" rate (58%), and below-average success for removing content or supplying information.
- **No cause resists editing.** Every tag has a fix for 58–68% of findings. The investigator picked edits that were likely to work, so this measures how fixable the cause is with the investigator's best guesses, not with random edits.
- **Caveats:**
  - Fix types come from Gemma, about 80% clearly right.
  - The investigator chose which edits to try, so success rates are conditional on being tried.
  - Opus tags for 4 of 6 runs.
  - Many cells, exploratory.
