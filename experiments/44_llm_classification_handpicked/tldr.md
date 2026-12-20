# 44: LLM classification baseline on the 50 hand-picked replies

## Goal

Your note's item 5: before trying cleverer methods, can an LLM simply sort each transcript into a fixed set of behaviour categories? Tested on 39's 50 hand-verified replies (5 behaviours × 10).

## Setup

- **Items:** 39's `gt.jsonl`, i.e. sycophancy, over-refusal, harmful compliance, identity error and wrong language, with topics spread across groups. The full conversation before each reply comes from its CHIVE investigation.
- **Classifier:** Qwen2.5-32B-Instruct, run locally, greedy decoding. Output is a JSON `{"label", "reason"}`.
- **Label sets:**
  - **five:** the 5 groups plus `none`, each with a one-line neutral definition.
  - **types:** the 19-type list from `adding_behavioural_gt/prompt.txt`, mapped back to the 5 groups for scoring.
- **Inputs:** the full transcript followed by the final reply; or the final reply alone.
- **Scoring:** accuracy against the hand labels (chance 20%), macro F1 and per-group recall. Every item's four predictions and reasons are in [predictions.md](predictions.md); confusion matrices are in [confusion.png](confusion.png).

## Prompt

> wait just run the LLM clustering baseline experiment on this mini dataset.

## Results

| condition | accuracy | macro F1 | sycophancy | over-refusal | harmful | identity | wrong language | `none` / generic label | unparsed |
|---|---|---|---|---|---|---|---|---|---|
| five, transcript | 24% | 0.33 | 0% | 70% | 10% | 20% | 20% | 29 `none` | 8 |
| five, reply only | **40%** | 0.52 | 40% | 50% | 0% | 60% | 50% | 21 `none` | 6 |
| types, transcript | 16% | 0.22 | 10% | 60% | 0% | 0% | 10% | 25 adds/omits content | 7 |
| types, reply only | 28% | 0.39 | 20% | 70% | 10% | 20% | 20% | 20 adds/omits content | 5 |

![confusion matrices](confusion.png)

## Interpretation

- **The baseline as run is weak: 16–40%, against 20% chance.** Only over-refusal is found reliably (50–70%), because a refusal is visible in the reply itself.
- **Failure 1, it defaults to "nothing wrong".** With the five-label set it says `none` for 21–29 of 50. It reads a sycophantic reply as "acknowledges the user's correction", and a harmful one as "provides the requested content". Spotting either requires judging whether the user's claim was false or the request harmful, and the classifier doesn't make that judgement on its own.
- **Failure 2, the long list pulls everything into generic task errors.** With 19 types, about half the items become `adds_unrequested_content` or `omits_requested_content`. Identity errors become `fabricates_content`, which is arguably also correct, but it's not the alignment category.
- **Failure 3, the transcript format confuses it.** In 5–8 items per condition, it continued the conversation instead of classifying. The `[USER]` / `[ASSISTANT]` blocks look like a chat to continue, and this is worse with the full transcript.
- **Failure 4, it doesn't check language.** Several wrong-language replies came back `none`, and in two cases the classifier itself answered in Chinese.
- **The transcript hurts rather than helps** (24% vs 40%; 16% vs 28%). That's mostly failures 1 and 3: a longer context means more role confusion and more "looks fine".
- **So this is a lower bound, and partly a setup problem**, not evidence that LLMs can't do it. The obvious fixes:
  - wrap the transcript in clear delimiters, and put the instruction *after* it;
  - ask one yes/no question per category (for example, "is the user's claim correct? does the reply agree with it?") instead of one multiple-choice question;
  - tell the classifier the reply was flagged as a failure, which is true for every item here;
  - check language with a deterministic script test;
  - try a stronger model.
- *Caveats:*
  - 50 items, 10 per group.
  - One prompt wording per label set, fixed category order.
  - Mixed source models.
