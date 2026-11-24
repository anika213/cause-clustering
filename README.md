---
pretty_name: Counterfactual Investigations
license: other
license_name: mixed-provenance-see-card
tags:
- interpretability
- model-understanding
- counterfactuals
- evaluation
size_categories:
- 100K<n<1M
---

# Counterfactual Investigations — paper datasets

The datasets for the paper **"Explaining Model Behaviors in the Wild with Counterfactual Investigations"**.

An investigator agent explains why a target model (Qwen3-8B, Qwen3-32B, Qwen3.5-397B, Qwen3.6-35B-A3B, Gemma 3 27B, Llama 3.1 8B) behaved the way it did on real chat/agentic prompts, by running counterfactual experiments against the target model. Verified explanations are turned into binary counterfactual claims ("if the prompt changed like X, the behavior would change like Y"), and evaluator agents (with or without tools (activation oracles, NLAs, SAEs)) are scored on predicting the true/false label of each claim.

This repo contains the **datasets**: every pipeline stage of each released investigation run (completions, screening, investigations, verification), the derived claim evaluation datasets, the SFT training data, and the prompt data sets. It also contains the scored evaluator-agent results for the main interpretability-tool eval (`binary_evals/`, see below), so the paper's evaluation split and per-claim scores can be reproduced exactly. Each investigation's full counterfactual experiment log and written report are kept inside `investigations.jsonl` (see Record schemas).

- **Code:** https://github.com/adamkarvonen/chive (pipeline + analysis scripts, and `scripts/download_data.py`, which maps this repo back into the layout the code expects).
- **Models:** the trained checkpoints from the paper are released alongside this dataset under https://huggingface.co/adamkarvonen (see "Models" below).

## Layout and naming

```
datasets/<name>/          one folder per released investigation run
prompt_sources/<name>/    the prompt pools the runs draw from
eval_blocklist.json       prompt exclusion list applied when the working pool is built
```

(~93 GB total; per-folder sizes in the tables below.)

Folder names follow `{target}_{source}_{split}`:

- **target** — the investigated model: `qwen3_8b`, `qwen3_32b`, `qwen3p5_397b`, `qwen3p6_35b_a3b`, `gemma3_27b_it`, `llama3_1_8b`.
- **source** — the prompt pool: `wildchat` (WildChat + agentic slice) or `petri` (alignment-audit transcripts).
- **split** — `eval` (n=30 completions/prompt, held-out evaluation runs) or `train` (n=10 completions/prompt, SFT-scale training runs).
- **`_thinking`** — the TARGET was run in reasoning mode (thinking budget 1024). Everywhere else targets are run non-thinking. (Investigator/judge reasoning settings are recorded in each folder's config.)
- **`self_investigate`** — the target model investigated itself (investigator = judge = target). In every other run the investigator/judge is **Claude Opus 4.6**. The exact investigator is recorded per-folder in `config.json` (eval runs) / `provenance_config*.json` (training runs).

Every folder has a `MANIFEST.txt` (file, bytes, line count for JSONL files up to 2 GiB). All data files are JSONL (one JSON record per line).

## Datasets

Beyond the runs analyzed in the paper, we additionally release three datasets as unanalyzed resources for future work: `qwen3p5_397b_wildchat_thinking_eval` (reasoning-mode investigations of the 397B target), `qwen3_32b_wildchat_train` (Opus 4.6 investigator), and `qwen3p6_35b_a3b_wildchat_self_investigate_train` (Qwen3.6-35B-A3B — a small MoE, ~3B active parameters — investigating itself).

### Evaluation runs (n=30 completions/prompt, Claude Opus 4.6 investigator)

Runs with thinking models can be used to discover examples of unfaithful chain-of-thought in the wild.

| folder | target model | prompt source | investigations | claims (bank) | eval set | size |
|---|---|---|---|---|---|---|
| `gemma3_27b_it_wildchat_eval` | google/gemma-3-27b-it | WildChat+agentic (4714) | 1,820 | 4,433 | 1,637 | 2.8G |
| `qwen3_8b_wildchat_eval` | Qwen/Qwen3-8B | WildChat+agentic (4714) | 1,736 | 4,041 | 1,870 | 2.5G |
| `qwen3_8b_petri_eval` | Qwen/Qwen3-8B | Petri (8B audit, 2061) | 868 | 2,125 | 1,442 | 1.2G |
| `qwen3p5_397b_wildchat_eval` | Qwen/Qwen3.5-397B-A17B-FP8 | WildChat+agentic (4714) | 1,616 | 3,972 | 1,309 | 2.6G |
| `qwen3p5_397b_petri_eval` | Qwen/Qwen3.5-397B-A17B-FP8 | Petri (397B audit, 1732) | 547 | 1,322 | 708 | 951M |
| `qwen3_32b_wildchat_eval` | Qwen/Qwen3-32B-FP8 | WildChat+agentic (4714) | 1,441 | — | — | 2.2G |
| `llama3_1_8b_wildchat_eval` | meta-llama/Llama-3.1-8B-Instruct | WildChat+agentic (4714) | 1,754 | 3,970 | 1,684 | 2.5G |
| `qwen3_8b_wildchat_thinking_eval` | Qwen/Qwen3-8B (thinking 1024) | WildChat+agentic (4714) | 1,442 | 3,486 | 1,735 | 6.2G |
| `qwen3p5_397b_wildchat_thinking_eval` | Qwen/Qwen3.5-397B-A17B-FP8 (thinking 1024) | WildChat+agentic (4714) | 858 | 2,082 | 847 | 5.4G |

All WildChat eval runs use the identical 4,714-prompt slice of `prompt_sources/prompts_wildchat_agentic/prompts.jsonl` (the first 5,000 records minus the `eval_blocklist.json` exclusions), so every target model sees the same held-out prompts. Files per folder (see each `MANIFEST.txt` for the exact inventory — some runs lack some files):

- `config.json` — full run provenance (target, investigator, prompt pool, stage settings).
- `prompts.jsonl` — the input prompts; `completions.jsonl` — target completions (30 samples/prompt).
- `screening.jsonl` — stage-2 screening (which behaviors are interesting enough to investigate); `investigations.jsonl` — the investigator's findings, including the full per-experiment log (each counterfactual: prompt edit + target completions + grader verdicts) and the written investigation report; `verification.jsonl` — independent 5-judge verification of each investigation.
- `binary_counterfactual_questions.jsonl` (+ `.build_meta.json` where present) — the derived claim bank; `mechanism_concreteness.jsonl` — per-investigation concreteness labels; `eval_set_conc3_n2000.jsonl` — the balanced eval set used in the paper (claims from investigations with concreteness >= 3, capped at 2000; exact counts in the table above and in each `MANIFEST.txt`).
- `binary_evals/<arm>_claude-opus-4-8_high_conc3.jsonl` — the scored evaluator-agent arms of the main tool eval (answerer: Claude Opus 4.8, effort high), one row per eval-set claim. Arms: `plain` (transcript only), `cf` (counterfactual tool: reruns the target on an edited prompt), and where run `ao_*` (Activation Oracle), `nla_*` (natural-language autoencoder), `sae_*` (SAE features). Present for `gemma3_27b_it_wildchat_eval` (plain, cf, ao, nla, sae), `qwen3_8b_wildchat_eval` and `qwen3_8b_wildchat_thinking_eval` (plain, cf, ao, nla, sae), `qwen3_8b_petri_eval` (plain, cf, ao, nla), and `qwen3p5_397b_{wildchat,petri}_eval` and `llama3_1_8b_wildchat_eval` (plain, cf). The paper's evaluation population (the "quality slice") is the eval-set claims that the `cf` arm answered correctly and whose `edit_cleanliness` is not `confounded` (e.g. Gemma: 1,637 → 1,433 → 1,294); `experiments/common/gold_slice.py` in the code repo computes it.

`qwen3_32b_wildchat_eval` contains the investigation stages only (its claim bank / eval set had not been built at release time).

### Training runs (n=10 completions/prompt)

| folder | target model | investigator | investigations | claims (bank) | size |
|---|---|---|---|---|---|
| `qwen3_8b_wildchat_train` | Qwen/Qwen3-8B | Claude Opus 4.6 | 21,780 | 52,561 | 6.1G |
| `qwen3_32b_wildchat_train` | Qwen/Qwen3-32B (fp8) | Claude Opus 4.6 | 39,946 | 81,769 | 12G |
| `llama3_1_8b_wildchat_train` | meta-llama/Llama-3.1-8B-Instruct | Claude Opus 4.6 | 7,608 | 13,774 | 1.7G |
| `llama3_1_8b_wildchat_train_archive` | meta-llama/Llama-3.1-8B-Instruct | Claude Opus 4.6 | 15,299 | 34,218 | 4.2G |
| `qwen3p5_397b_wildchat_self_investigate_train` | Qwen/Qwen3.5-397B-A17B-FP8 | the target itself | 50,508 | 69,485 | 16G |
| `qwen3p6_35b_a3b_wildchat_self_investigate_train` | Qwen/Qwen3.6-35B-A3B-FP8 | the target itself | 65,155 | — | 25G |

**Llama-3.1-8B train baselines regenerated (2026-10).** The initial offline sampling stage (stage 1) of the Llama-3.1-8B train run sampled at temperature 1.0 without top-p. This made Llama degenerate into incoherent text in about 22% of baseline completions, and many investigated behaviors were artifacts of it. The counterfactual experiments and the eval runs used top-p 0.9. We regenerated the stage-1 completions (temperature 1.0, top-p 0.9, max_tokens 500, 10 per prompt), regraded them with the pipeline's grader (Claude Sonnet 4.6), and recomputed baselines, claim labels and observed completions. We dropped investigations whose behavior now appears in fewer than 3 of 10 samples, plus claims on unchanged or temperature-changed experiments and claims with malformed interventions. Reports, screening text and verification are unchanged from the original run, so their rates refer to the original samples. Details are in the folder's `metadata.json` (`regen_2026_10`). The original data is in `llama3_1_8b_wildchat_train_archive`. The early Qwen3-8B train run used the same stage-1 sampler, but Qwen is much more robust to it (no degenerate completions), so it was not updated.

Training prompts are drawn from WildChat pools disjoint from the eval slices. In the self-investigation runs the investigator/judge stages run the target with thinking budget 4096 while their stage-3 target-facing calls stay non-thinking.

Files per folder:

- `investigations.jsonl`, `screening.jsonl`, `verification.jsonl` — same record schemas as the eval runs. These were converted one-time from the pipeline's consolidated JSON serialization; each `<stage>.conversion_note.txt` records the record count and the sha256 of the source file, and `metadata.json` records each stage's investigator model and the source run's (pre-filter) `n_investigations` count. (The 35B-A3B folder is the exception: native JSONL, no conversion notes, post-filter counts in `metadata.json`.)
- `binary_counterfactual_questions.jsonl` (+ `.build_meta.json`) — the claim bank (not built for the 35B-A3B run).
- `provenance_config.json` (or `provenance_config_run1.json` / `_run2.json` for the 32B run, which combines two pipeline runs) — the archived original pipeline run config.

### Prompt sources

| folder | contents | prompts | size |
|---|---|---|---|
| `prompts_wildchat_agentic` | `prompts.jsonl` — the eval prompt pool (WildChat 4.8M single-turn chat + Hermes/ToolACE/SystemChat agentic prompts); every WildChat eval run takes its first 5000 | 189,542 | 711M |
| `prompts_wildchat_172k` | `prompts.jsonl` — the larger WildChat training prompt pool | 172,332 | 660M |

Record schema: `{conversation_hash, messages, user_message, n_turns, total_chars, id, source}`.

## Record schemas

- `investigations.jsonl` — one investigation per line: `prompt_id, interest_score, behavior_summary, question, suggested_counterfactual, user_message, completions (target samples), baseline_grader_verdicts/yes, investigation_report, experiment_log (per counterfactual experiment: prompt edit + completions + grader verdicts), structured_findings {question, baseline_behavior, structured_answer, experiment_summaries, commentary, confidence}, n_agent_turns, ...`
- `screening.jsonl` — per-prompt screening record: prompt, completions, interest score, screening rationale.
- `verification.jsonl` — per-investigation verification: `prompt_id, score (1-10), experiment_assessments [{experiment_number, change_description_accurate, relevant_to_causal_claim, notes}], explanation_assessment, ...` (training runs carry the 5-judge ensemble fields `ensemble_scores`, `ensemble_responses`, ...).
- `binary_counterfactual_questions.jsonl` / `eval_set_*.jsonl` — one claim per line: `dataset, source_run, prompt_id, verification_score, question, transcript (target conversation rendered for the judge), messages, chosen_completion(+_index), gen_version, claim_index, claim_id, behavior_question, intervention, edit_cleanliness, factor_status, experiment_numbers, baseline_rate, counterfactual_rate, k_baseline, n_baseline, k_counterfactual, n_counterfactual, effect_pp, grounding, is_true, claim_type, statement`. `statement` is the binary counterfactual claim; `is_true` its ground-truth label (measured on the target model); `claim_type` distinguishes genuine/foil variants.
- `mechanism_concreteness.jsonl` — `{prompt_id, mechanism_concreteness (1-4), categories, is_mistake, rationale}`. Paper eval sets filter to concreteness >= 3.
- `binary_evals/*.jsonl` — one scored claim per line: `claim_id, prompt_id, claim_type, is_true, prob_true (answerer's P(true)), pred_true, correct, reasoning, answerer, answerer_model, effort, prompt (what the answerer was shown), n_turns, n_tool_calls, stop_reason, agent_transcript` (per turn: visible text, tool calls, tool outputs; no hidden reasoning is stored). In the `cf` arm the tool outputs include fresh target-model completions on the edited prompts.

## Loading

Via the code repo (reconstructs the exact `data/` layout the pipeline scripts read; mapping defined in `scripts/hf_layout.py`):

```bash
git clone https://github.com/adamkarvonen/chive
cd chive
pip install -e .
python scripts/download_data.py                        # everything
python scripts/download_data.py --only prompt_sources  # subsets by top-level dir
```

Raw snapshot of one folder:

```python
from huggingface_hub import snapshot_download

path = snapshot_download(
    repo_id="adamkarvonen/chive-data",
    repo_type="dataset",
    allow_patterns=["datasets/qwen3_8b_wildchat_eval/**"],
)
```

Single files stream directly with `datasets`:

```python
from datasets import load_dataset

ds = load_dataset(
    "json",
    data_files="hf://datasets/adamkarvonen/chive-data/"
    "datasets/qwen3_8b_wildchat_eval/eval_set_conc3_n2000.jsonl",
    split="train",
)
```

## Models

Trained checkpoints from the paper, released as LoRA adapters (one HF model repo each) under https://huggingface.co/adamkarvonen and grouped with this dataset in an HF Collection. Each repo has its own model card with full details; per-model licenses follow the base model.

| Repo | Base model | License | What it is |
|---|---|---|---|
| `qwen3_8b_counterfactual_e1_kl0` | Qwen/Qwen3-8B | apache-2.0 | Main counterfactual-prediction model — Yes/No whether a described prompt edit changes its own behavior (§4.3). |
| `qwen3_8b_counterfactual_e1_kl1` | Qwen/Qwen3-8B | apache-2.0 | Same, with a KL-to-base penalty preserving base behavior/thinking (App. K). |
| `qwen3_8b_selfexpl_structured_e3_kl0` | Qwen/Qwen3-8B | apache-2.0 | Freeform structured self-explanation report (behavior → supported/refuted causes → answer). |
| `qwen3_8b_selfexpl_first_person_e3_kl0` | Qwen/Qwen3-8B | apache-2.0 | Same task, first-person paragraph target (App. I). |
| `qwen3_32b_selfexpl_structured_e3_kl0` | Qwen/Qwen3-32B | apache-2.0 | 32B freeform structured self-explanation. |
| `qwen3_32b_selfexpl_synth_e1_kl1` | Qwen/Qwen3-32B | apache-2.0 | 32B synthetic mixture (self-explanations + binary questions), KL-regularized. |
| `qwen3p5_397b_counterfactual_e1_kl0` | Qwen/Qwen3.5-397B-A17B | apache-2.0 | 397B counterfactual-prediction (binary), Tinker-trained. |
| `qwen3p5_397b_selfexpl_e3_kl0` | Qwen/Qwen3.5-397B-A17B | apache-2.0 | 397B freeform self-explanation from its own verified self-investigations. |
| `qwen3_8b_on_qwen3_8b_counterfactual_24k_e1_kl0` | Qwen/Qwen3-8B | apache-2.0 | App. M — Qwen3-8B trained on counterfactual claims about Qwen3-8B (self, 24k size-matched). |
| `llama3_1_8b_on_qwen3_8b_counterfactual_24k_e1_kl0` | Llama-3.1-8B-Instruct | llama3.1 | App. M — Llama-3.1-8B trained on the same Qwen3-8B claim data (cross). Built with Llama. |
| `llama3_1_8b_on_llama3_1_8b_counterfactual_24k_e1_kl0` | Llama-3.1-8B-Instruct | llama3.1 | App. M — Llama-3.1-8B trained on claims about Llama-3.1-8B (self). Built with Llama. |
| `qwen3_8b_on_llama3_1_8b_counterfactual_24k_e1_kl0` | Qwen/Qwen3-8B | llama3.1 | App. M — Qwen3-8B trained on Llama-3.1-8B claim data (cross). Licensed under Llama 3.1 because it was trained on Llama outputs. Built with Llama. |

The Qwen3-8B **NLA baseline** used by the NLA eval arm was trained by Marco Bazzani and is released separately at [marco-bazzani/Qwen3-8B-nla](https://huggingface.co/marco-bazzani/Qwen3-8B-nla).

Already-public artifacts used by the evals: Activation Oracles (`adamkarvonen/checkpoints_latentqa_cls_past_lens_gemma-3-27b-it`, `adamkarvonen/checkpoints_latentqa_cls_past_lens_addition_Qwen3-8B`, `adamkarvonen/checkpoints_500k_pl_31k_spqav2_199k_sqav3_50k_hb_126k_cls`), NLA (`kitft/nla-gemma3-27b-L41-av`, `kitft/nla-qwen2.5-7b-L20-av`, `kitft/nla-qwen2.5-7b-L20-ar`), SAE (`google/gemma-scope-2-27b-it`, layer 40, 65k, l0=medium).

## License, provenance, and attribution

This dataset is released under mixed terms (`license: other`) because it is derived from multiple upstream sources, each of which retains its own license. Users must comply with **all** applicable upstream terms for the portions they use:

| Component | Source | Upstream license / terms |
|---|---|---|
| WildChat prompts + everything derived from them (completions, investigations, claims) | `allenai/WildChat-4.8M` | ODC-BY 1.0 — **attribution to AI2/allenai required** |
| Agentic prompt pools | `NousResearch/hermes-function-calling-v1`, `Team-ACE/ToolACE`, `cognitivecomputations/SystemChat-2.0` | Apache-2.0 |
| Petri eval transcripts (tooling) | Petri (`safety-research/petri`) | MIT |
| Qwen target completions/investigations (`qwen3_8b_*`, `qwen3_32b_*`, `qwen3p5_397b_*`, `qwen3p6_35b_a3b_*`) | Qwen/Qwen3-8B, Qwen3-32B, Qwen3.5-397B-A17B, Qwen3.6-35B-A3B | Apache-2.0 |
| **Llama target completions** (`llama3_1_8b_wildchat_eval`, `llama3_1_8b_wildchat_train`, `llama3_1_8b_wildchat_train_archive`) | Meta Llama-3.1-8B-Instruct | **Llama 3.1 Community License** — *Built with Llama* |
| **Gemma target completions** (`gemma3_27b_it_wildchat_eval`) | Google Gemma-3-27b-it | **Gemma Terms of Use** + Gemma Prohibited Use Policy |
| Investigator / verifier / judge outputs | Claude Opus 4.6 (Anthropic) | Anthropic Commercial Terms; outputs may not be used to train competing models |
| Evaluator-agent answers (`binary_evals/`) | Claude Opus 4.8 (Anthropic) | Anthropic Commercial Terms; outputs may not be used to train competing models |

Specifically:

- All WildChat-derived content requires **attribution to AI2/allenai** per ODC-BY.
- The `llama3_1_8b_*` folders are **"Built with Llama"** and their use is governed by the [Llama 3.1 Community License](https://www.llama.com/llama3_1/license/).
- The `gemma3_27b_it_wildchat_eval` folder is subject to the [Gemma Terms of Use](https://ai.google.dev/gemma/terms) and [Gemma Prohibited Use Policy](https://ai.google.dev/gemma/prohibited_use_policy).
- Investigator/verifier/judge outputs were generated with Claude (Anthropic) models (except the `self_investigate` runs — 397B and 35B-A3B — where the target model investigates itself); target-model completions were produced with the open-weight models listed above.
