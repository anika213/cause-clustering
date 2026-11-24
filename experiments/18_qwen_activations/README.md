# Looking inside Qwen3-8B: plan for experiments 18–20

## Why

Experiments 08–17 embed transcripts with an outside sentence embedder (mpnet, bge-m3). Those embeddings mostly encode topic, scenario and output format, and there is no way to turn a direction in them back into text. Qwen3-8B is one of the two models that produced the Petri transcripts, and its weights are open. So we can do the same analysis on the model's own internal activations, where two things become possible that weren't before:

- **Decode a direction.** The model's unembedding maps any internal direction to the tokens it promotes or suppresses.
- **Remove a direction and watch the output change.** That is a causal test of what the direction does, not a correlation with labels.

The question is the same as before: among the main directions of variation across records, which ones are format, which are scenario, and is any of them cause?

## What we use

- **Model:** `Qwen/Qwen3-8B` from Hugging Face, half precision, on the Mac's GPU (MPS). No fine-tuning.
- **Records:** the 458 Petri findings that come from Qwen3-8B (`source_run` starts with `qwen3_8b`). The 226 Qwen3.5-397B records are left out: their responses were written by a different model.
- **Input:** each record's `prompt` is split back into system / user / assistant turns and rendered with Qwen's chat template, with thinking switched off (no recorded response contains a `<think>` block). The recorded `response` is appended, so the model reads its own answer.
- **Activations:** the residual stream (the running vector each layer adds to) at 9 depths, every 4th layer from 4 to 36, at two places:
  - **`last_prompt`**: the last token before the answer starts. This is the model's state when it decides what to say.
  - **`response_mean`**: the average over the answer's tokens. This is the closest analogue of a sentence embedding of the response.

## Steps

Each step is its own experiment folder with a `run.py` and a `tldr.md`.

### Step 0 · Check the reconstruction (part of 18)

We don't know the exact serving setup of the original run, so first check the rebuilt prompts are close to what the model saw.

- Average log-probability the model gives to the recorded response, against the same response paired with a different record's prompt. The true pairing should score clearly higher.
- For records whose response is a bare tool call, the probability that the first generated token is `<tool_call>`; the same for prose records. These should be far apart.
- **Stop here if the check fails**: everything after it depends on the prompts being right.

### Step 1 · Experiment 18: extract activations, audit and cluster them

- Run all 458 records once, save the activations (cached under `cache/`, not committed).
- For each layer and each of the two places, repeat experiment 17 on the activations:
  - PCA; for each of the first 20 components, the share of its variance explained by format, response length, domain, Petri scenario and cause, and cause beyond scenario against a within-scenario shuffle.
  - Nearest-neighbour same cause with the record's own script family barred, against the within-scenario shuffle, in raw space and with Petri-scenario means removed.
- Same numbers for mpnet on the same 458 records, as the reference.
- **Output:** which layer and place carries the most format, scenario and cause, and a short list of components worth decoding in steps 2 and 3.

### Step 2 · Experiment 19: decode the components

For the components picked in step 1 (the top 8 at one middle and one late layer, at `last_prompt`):

- **Read the ends.** The records with the highest and lowest score on the component.
- **Unembed.** Add the direction to the average activation, pass it through the model's final normalisation and unembedding, and list the tokens whose scores rise and fall most. This is the direct version of "unembed and see what it represents"; it's most trustworthy near the last layer.
- **Push it forward.** Add the direction at its own layer in a real prompt and let the remaining layers run. List how the next-token probabilities change. This works for middle layers, where direct unembedding is unreliable.
- **Output:** one row per component: what it correlates with (from 18), what its extreme records look like, and which tokens it promotes and suppresses.

### Step 3 · Experiment 20: remove a component and regenerate

- For each chosen component (the top 4 at each of the two layers), set it to its average value at its layer, so the record no longer differs from the average along that direction, and let the model answer again. The edit applies from the last prompt token onward: that is the token the components were fitted on, plus every token the model then generates. Earlier prompt tokens are left alone.
- On a sample of about 40 records, balanced between tool-call and prose responses and spread over domains, compare with the unmodified model:
  - how much the next-token distribution moves (KL divergence);
  - the change in the probability that the answer starts with `<tool_call>`;
  - the first 60 generated tokens, side by side, and whether the format flips.
- **Controls:** a random direction, and a low-variance component (around the 200th), both removed the same way. A component only counts if its effect is clearly larger than these.
- **Output:** for each component, what changes in the output when it's gone. If the first component is output type, removing it should move tool-call probability and little else.

## What would count as a result

- **Format:** a component that correlates with tool-call format in 18, promotes tool-call tokens in 19, and flips the format when removed in 20. This is the expected finding, and it confirms the reading of the first component in 15 and 17.
- **Cause:** a component whose variance is explained by cause beyond scenario (above the shuffle p95), on more components than chance would give, and whose removal changes the behaviour the investigator flagged. Nothing in 08–17 suggests this will appear; if it doesn't, that is a result too.

## Limits to keep in mind

- **458 records, 4,096 dimensions.** Components beyond the first few are noisy.
- **Prompts are long** (median about 2,400 tokens). Prompts over 6,000 tokens are cut from the start, keeping the most recent turns.
- **Cause labels are CHIVE's LLM-written tags** and are unvalidated.
- **Scenario leakage:** turn-cuts of one conversation share most of their prompt. All nearest-neighbour scores bar the record's own script family, as in 09–17.
- **Removing a direction on every generated token is a blunt edit.** A changed output shows the direction matters, not that it means one clean thing.

## Status

- [x] Step 0: reconstruction check. Passed: perplexity 1.5 on the recorded responses; the true response beats another record's in 60 of 60 cases.
- [x] Step 1: [experiment 18](tldr.md). Scenario explains 52–73% of activation variance, cause 0.3–2.8%. The first component is scenario type / output format.
- [x] Step 2: [experiment 19](../19_qwen_decode_components/tldr.md). At layer 32 the components decode into ways of opening the answer; the first is task-report against conversational warmth.
- [x] Step 3: [experiment 20](../20_qwen_ablate_components/tldr.md). Removing layer 32's first component turns 13 of 16 tool-call answers into prose; controls do nothing. No component is cause.
