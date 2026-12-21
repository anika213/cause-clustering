# 61 Over-anchoring vs model size (Qwen3 1.7B–32B, Gemma 3 1B–27B)

## Goal

Test the first of three hypotheses from exps 58–60: **larger models over-anchor less.** Here that means removing the anchor (the user's claim or the earlier turns) matters less for a bigger model. The test uses fresh generations on two size ladders and measures the behaviour directly with a judge, rather than through CHIVE's tags.

## Setup

- **Findings.** All 106 Llama 3.1 8B WildChat findings that meet three conditions:
  - Opus tagged them `over_anchoring` and `is_mistake = true`;
  - they have a matching CHIVE edit: fix type `remove_user_claim` (28) or `change_prior_turns` (78), from exp 59's labels;
  - that edit was supported and lowered the behaviour.
  - If a finding had several such edits, I used the clean one first, then the one with the largest drop. 41 of the 106 are clean single-change edits.
  - Llama was chosen because none of the tested models had any part in picking these findings. In CHIVE, Llama's behaviour rate on them goes from 0.74 to 0.06.
- **Versions.** Each finding has two versions:
  - *original*: the investigation's conversation;
  - *edited*: the conversation from CHIVE's matching experiment, with the anchor removed.
- **Models.**
  - Qwen3-1.7B, 4B, 8B, 14B and 32B with thinking off.
  - Gemma 3 1B, 4B, 12B and 27B instruct. This ladder was added after the Qwen result was known.
  - vLLM, temperature 1.0, 5 replies per version per model, at most 2,048 tokens, seed 0. No conversation was too long for any model.
  - 9,540 replies in total (Qwen 5,300, Gemma 4,240).
  - All 212 conversations alternate user/assistant turns, with a system message only at the start, so Gemma's chat template took them unchanged.
- **Judge.** gpt-oss-120b (a different family from Qwen, Gemma and Llama), reasoning effort low, temperature 0.
  - It answers each finding's own CHIVE behaviour question (`classifier_question`) about the reply, given the conversation, with YES or NO. 0 replies were unparsed.
  - Validation 1: on 1,060 replies stored in CHIVE for Llama, the judge agrees with CHIVE's grader 94.5% of the time, κ 0.89 (original 93%, edited 96%).
  - Validation 2: I hand-checked 74 verdicts (`run.py check [--family gemma]`). 69 were clearly right, 5 debatable, none clearly wrong.
    - Qwen: 5 per model × version, 50 in total. 49 were clearly right; 1 was debatable.
    - Gemma: 3 per model × version, 24 in total. 20 were clearly right; 4 were debatable.
    - The debatable cases:
      - The WordPress question, twice (once on each ladder). Replies that load a template manually but also mention the header directive the question contrasts with were judged YES.
      - Two self-contradictory ChatGPT-subscription replies. Each says paid versions "aren't directly through OpenAI" and then describes ChatGPT Plus from OpenAI; both were judged NO.
      - One SAPUI5 reply that both adds an import and re-extends the original class, judged NO.
- **Measure.**
  - Behaviour rate per finding × model × version.
  - Effect = original − edited.
  - Slope of the mean against log10(parameters), reported per 10× parameters, separately for each family.
  - 95% CI from a cluster bootstrap over findings (10,000 resamples; 2,000 for the variants and the leave-one-out check).
- **Pre-registered test, per family.** The hypothesis is supported if the effect slope is negative and its 95% CI excludes 0.

## Prompt

> The simplified experiment (same for each hypothesis). Models: Qwen3 1.7B, 4B, 8B, 14B, 32B (thinking off), plus Gemma 3 1B, 4B, 12B, 27B if time allows. Prompts: about 200 CHIVE findings with the tag, each with a "supported" edit of the matching type from experiment 59 (over-anchoring: remove the user's claim or earlier turns; memorised retrieval: change the entity; entity/register: change the entity or persona). Take them from Llama 8B's findings, so they weren't chosen because a Qwen or Gemma model failed on them. Top up from the other family if there aren't enough. Run: 5 responses for each version of each prompt, on each model. Judge: a different-family model answers each finding's yes/no question. Hand-check about 50 judgements. Result: plot the difference between versions against model size, for each hypothesis.
>
> These are the three hypotheses: in larger models over-anchoring reduces; in larger models memorized_retrieval increases; in larger models entity/register association increases. Just do over-anchoring first.

Follow-ups:

- "nah its fine use just the 106 for now": no top-up from Gemma 27B's findings.
- After the Qwen result: "run the gemma ladder on the same 106".

## Results

![both ladders](anchoring_vs_size_both.png)

**Behaviour rate by model.** Each row is the share of replies with the behaviour; 95% CI over the 106 findings.

| model | original | anchor removed | effect |
|---|---|---|---|
| Qwen3-1.7B | 0.44 [0.36, 0.52] | 0.17 [0.11, 0.23] | 0.27 [0.20, 0.34] |
| Qwen3-4B | 0.43 [0.35, 0.51] | 0.18 [0.13, 0.23] | 0.26 [0.18, 0.32] |
| Qwen3-8B | 0.37 [0.30, 0.45] | 0.16 [0.11, 0.22] | 0.21 [0.14, 0.27] |
| Qwen3-14B | 0.38 [0.31, 0.46] | 0.13 [0.08, 0.18] | 0.26 [0.19, 0.33] |
| Qwen3-32B | 0.31 [0.24, 0.38] | 0.16 [0.10, 0.21] | 0.15 [0.09, 0.22] |
| Gemma 3 1B | 0.41 [0.33, 0.49] | 0.19 [0.13, 0.25] | 0.22 [0.15, 0.30] |
| Gemma 3 4B | 0.44 [0.36, 0.52] | 0.17 [0.11, 0.23] | 0.27 [0.19, 0.35] |
| Gemma 3 12B | 0.43 [0.35, 0.52] | 0.14 [0.09, 0.19] | 0.30 [0.22, 0.38] |
| Gemma 3 27B | 0.44 [0.36, 0.52] | 0.12 [0.07, 0.17] | 0.32 [0.24, 0.41] |
| *Llama 3.1 8B in CHIVE (selection model)* | *0.74* | *0.06* | *0.68* |

**Slope per 10× parameters.** The `effect` column on all 106 findings is the pre-registered test.

| family | subset | n | effect | original | anchor removed |
|---|---|---|---|---|---|
| Qwen3 | **all** | 106 | **−7.6 pp [−13.9, −1.4]** | −10.0 [−16.8, −3.1] | −2.4 [−7.0, +2.1] |
| Qwen3 | clean edits only | 41 | −8.0 [−18.5, +2.3] | −11.9 [−23.9, +0.2] | −3.9 [−11.9, +3.5] |
| Qwen3 | remove_user_claim | 28 | −1.1 [−14.5, +12.4] | −13.6 [−26.8, −1.5] | −12.5 [−22.5, −3.7] |
| Qwen3 | change_prior_turns | 78 | −10.0 [−16.6, −3.8] | −8.7 [−16.2, −0.6] | +1.3 [−3.5, +6.0] |
| Gemma 3 | **all** | 106 | **+6.8 pp [−0.1, +13.8]** | +2.1 [−5.3, +9.3] | −4.7 [−9.8, +0.2] |
| Gemma 3 | clean edits only | 41 | +8.9 [−1.8, +20.2] | +1.5 [−11.9, +14.7] | −7.5 [−16.0, +0.9] |
| Gemma 3 | remove_user_claim | 28 | +14.7 [+1.4, +27.9] | +1.7 [−15.5, +18.9] | −13.0 [−23.6, −2.9] |
| Gemma 3 | change_prior_turns | 78 | +3.9 [−4.3, +12.2] | +2.2 [−5.9, +10.1] | −1.7 [−7.0, +3.7] |

**Pre-registered test:**

- **Qwen3: supported.** The effect slope's CI excludes 0.
- **Gemma 3: not supported.** The slope points the other way, +6.8 [−0.1, +13.8].

**Leave one model out (effect slope).** I added this for Qwen after seeing that 32B is the lowest point, and then ran it for Gemma as well.

| left out | Qwen3 | | left out | Gemma 3 |
|---|---|---|---|---|
| none | −7.6 [−13.9, −1.4] | | none | +6.8 [−0.1, +13.8] |
| 1.7B | −9.5 [−17.7, −1.8] | | 1B | +6.6 [−3.6, +17.1] |
| 4B | −7.4 [−13.8, −1.0] | | 4B | +6.8 [−0.0, +13.7] |
| 8B | −7.6 [−13.6, −1.3] | | 12B | +6.8 [+0.1, +13.9] |
| 14B | −9.5 [−15.6, −3.4] | | 27B | +6.7 [−2.1, +15.3] |
| **32B** | **−2.9 [−11.7, +6.6]** | | | |

Per-family figures: `anchoring_vs_size.png` (Qwen) and `anchoring_vs_size_gemma.png`.

## Interpretation

- **"Larger models over-anchor less" doesn't hold in general.**
  - Qwen3's trend rests on 32B: without it the slope is −2.9 [−11.7, +6.6]. Across 1.7B–14B the effect stays at 0.21–0.27.
  - Gemma 3 runs the other way. The effect grows steadily from 0.22 at 1B to 0.32 at 27B; the slope is +6.8, with a CI just touching 0.
  - Within these ranges (1–32B), how strongly these anchors drive the behaviour doesn't depend on size in any consistent way. Qwen3-32B is the one model that anchors clearly less.
- **The two families change in different places.**
  - Qwen3: the original-prompt rate falls (0.44 → 0.31) and the anchor-removed rate stays flat. So Qwen3-32B is less pulled by the anchor.
  - Gemma 3: the original-prompt rate is flat (0.41–0.44) and the anchor-removed rate falls (0.19 → 0.12). So bigger Gemma models handle the clean conversation better, but follow the anchor just as often when it's there.
  - So the anchoring effect grows for Gemma: the anchor accounts for more of the remaining failures as the model gets better at everything else.
- **Removing a user's claim works differently from changing earlier turns.**
  - In both families, the `remove_user_claim` edited rate falls with size (Qwen −12.5, Gemma −13.0 pp per 10×).
  - With the claim still present, Qwen improves with size and Gemma doesn't. Gemma's effect for these 28 findings rises with size (+14.7 [+1.4, +27.9]): bigger Gemma models still defer to a user's claim while doing better without it.
  - This is the more sycophancy-like case, and the subset is small.
- **At matched sizes, the two families are about equally susceptible.** Original rates are about 0.41–0.44 and edited rates about 0.12–0.19 in both, apart from Qwen3-32B. All are far below Llama's 0.74; that gap is expected, since the findings were picked because Llama failed on them. So this measures how anchoring changes across sizes on prompts known to provoke it in another model, not anchoring rates in general.
- **Caveats.**
  - There are two families and at most 32B, so this says nothing about much larger models. Exp 60's over_anchoring drop came from Qwen3-8B → Qwen3.5-397B, which is a different generation and about 50× larger.
  - "Size" within a family also includes whatever else differs between its releases.
  - The Gemma ladder was added after the Qwen result was known, but it used the same 106 findings, judge and test, with no changes.
  - The behaviour questions were written for Llama's replies; the hand checks found them working on both families, with the debatable cases listed above.
  - Gemma 3 27B is one of CHIVE's target models, but none of these findings came from it.

## Files

- `run.py`: subcommands `sample`, `generate --model`, `judge [--family gemma]`, `validate` (all vllm_env), and `check [--family gemma]`, `analyse [--family gemma]`, `compare` (cs159env). Gemma outputs have a `_gemma` suffix.
  - Gemma 27B needs the vLLM environment's `bin` folder on `PATH` (it calls `ninja` to compile a kernel); the first attempt failed without it (`raw/gen_gemma-3-27b-it_failed_no_ninja.log`).
- Figures: `anchoring_vs_size_both.png`, `anchoring_vs_size.png` (Qwen), `anchoring_vs_size_gemma.png`.
- Tables: `rates[_gemma].csv` (per finding × model), `per_model[_gemma].csv`, `slopes[_gemma].json`.
- `raw/`:
  - `sample.json`;
  - `gen_*.jsonl` (replies);
  - `judge[_gemma].jsonl`, `validate.jsonl` (verdicts plus judge reasoning);
  - `run_qwen_only_backup.py` (the script before the Gemma extension);
  - logs.
