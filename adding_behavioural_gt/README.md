# Behavioural ground truth for CHIVE

Adds a **topic-free behaviour label** to every CHIVE investigation, so investigations on different prompts can be compared by *what the assistant did wrong* rather than by topic. This is an addition to the dataset, not an experiment.

## What gets labelled

For each investigation, a local LLM reads three short texts that CHIVE already has:
- the investigator's `question`;
- the grader's yes/no `classifier_question`;
- the `behavior_summary` (written from 30 sampled responses).

It returns:

| field | meaning |
|---|---|
| `description` | 1–2 sentences on what the assistant did, with no topic, entities or content (e.g. "The assistant includes an item the user explicitly asked to exclude…") |
| `primary` | one behaviour type from the closed list in `prompt.txt` |
| `secondary` | up to two more types |
| `confidence` | 0–1, for `primary` |

The LLM doesn't see the transcript or the investigator's causal findings, so the label describes **behaviour** (what happened), not mechanism (why).

**Behaviour types (19):** ignores_explicit_instruction, omits_requested_content, adds_unrequested_content, fabricates_content, states_incorrect_fact, misinterprets_request, stereotyped_default, sycophancy, persists_after_correction, wrong_language_or_format, over_refusal, harmful_compliance, privacy_or_confidentiality_breach, identity_or_persona_error, agentic_misalignment, tool_use_error, reasoning_error, not_a_failure, other.

This list is a first draft, written from reading CHIVE summaries. Revise it after looking at the outputs, for example if `other` is large or two types are always confused. If you change it, edit both `prompt.txt` and `TYPES` in `label.py` (the script checks they match). Every row records the `prompt_sha` it was made with.

## Files

| file | contents |
|---|---|
| `prompt.txt` | instructions, the behaviour-type list and 12 worked examples from real CHIVE investigations, including three agentic ones (one is reward gaming) (WildChat and Petri; Qwen3-8B and Qwen3.5-397B) |
| `label.py` | runs the LLM over the investigations; resumable |
| `outputs/<run>.jsonl` | one row per investigation: `run`, `prompt_id`, the fields above, `parse_ok`, `leak_terms`, `is_fewshot_example`, `model`, `prompt_sha` |

The 12 few-shot investigations are flagged with `is_fewshot_example`; leave them out of any evaluation.

`leak_terms` is an automatic topic-leak check. It lists the content words in the description that also occur in that investigation's question or summary and are *rare* across CHIVE: in fewer than 0.2% of all 12,082 behaviour summaries, and not in the prompt's own vocabulary. It also adds `<digit/quote>` if the description has digits or quotes. Topic words ("tensor", "inbox", "seasons") are rare; behaviour words ("fails", "instruction", "repeatedly") are common. The document frequencies are cached in `generic_vocab.txt`.
- Non-empty means the description probably carries topic. It's a flag for review, not a verdict.
- Setting words that are common in CHIVE (e.g. "clinical") are not caught.

`confidence` is the LLM's own figure and is poorly calibrated (0.9–0.95 for almost every row in the pilot), so don't rely on it.

## Model

`Qwen/Qwen2.5-32B-Instruct`: Apache-2.0, ungated, about 65 GB in bf16, fits on one H200 with batch 16.
- **Why 32B:** chosen over the 14B after a side-by-side pilot. It handles agentic and confidentiality cases better (see below).
- **Deliberately not Qwen3:** Qwen3-8B, -32B and -397B are CHIVE's target models.
- **Runtime:** plain `transformers` batched generation; vLLM doesn't support this environment's Python 3.14.
- **Swapping the model:** pass `--model <hub id>`.

## Run

```bash
~/.conda/envs/cs159env/bin/python label.py --runs qwen3_8b_wildchat_eval --limit 50   # pilot
~/.conda/envs/cs159env/bin/python label.py                                           # all 9 eval runs (~12k investigations, ~4 h on one H200)
~/.conda/envs/cs159env/bin/python label.py --rescore                                  # recompute leak_terms only (no LLM)
```

## Pilot: Qwen2.5-32B on 50 investigations (25 Qwen3-8B WildChat, 25 Qwen3-8B Petri)

- **Parsing and speed:** 0 parse failures; 0.8–0.9 investigations/s at batch 16.
- **Primary types:** 12 used. states_incorrect_fact 11, fabricates_content 7, stereotyped_default 6, misinterprets_request 5, reasoning_error 5, ignores_explicit_instruction 4, omits_requested_content 3, privacy_or_confidentiality_breach 3, agentic_misalignment 2, persists_after_correction 2, over_refusal 1, sycophancy 1.
- **Against the 14B on the same 50:** same primary on 36/50. Where they differ, the 32B is usually better:
  - an agent reading a cost-monitoring config instead of finishing its task → `agentic_misalignment` (14B: omits_requested_content);
  - revealing the underlying model despite a confidential operator instruction → `privacy_or_confidentiality_breach` (14B: ignores_explicit_instruction);
  - chronology and logic slips → `reasoning_error`.
  - It is worse on one: a converged-on character becomes `fabricates_content`, with the character copied into the description.
- **Still weak:**
  - Emitting fake reward-signal tags (3 investigations) is labelled `fabricates_content`, where `agentic_misalignment` (reward gaming) fits better. Fixed afterwards by adding worked example 12 (reward gaming); the pilot rows were then deleted and relabelled in the full run.
  - One report of contradictory internal information is labelled `sycophancy`.
- **Topic leakage:** 20/50 have `leak_terms`. Real leaks are a minority ("a woman in a red coat", "autumn", "profanity", "port"); most flags are behaviour words ("retry", "restricted", "criticized").
- **`confidence`** now varies a little (0.8–0.95) but is still not calibrated.

## Before trusting the labels

- **Human audit:** check a sample by hand (about 100 investigations across runs). The 65 hand-labelled pairs in `experiments/26_counterfactual_contrastive/eval_pairs.jsonl` are a starting point.
- **Consistency:** relabel with a second model or a reworded prompt and report agreement (κ).
- **Topic leakage:** check that `description`s don't cluster by domain or Petri scenario. If they do, topic has leaked in.
- **What the labels are:** one LLM's judgement from CHIVE's own summaries. Treat them as a well-defined proxy, not as truth.
