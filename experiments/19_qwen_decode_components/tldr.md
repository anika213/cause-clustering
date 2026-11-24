# 19 · Decoding the top components of Qwen3-8B's activations

## Goal

[18](../18_qwen_activations/tldr.md) found the main directions of variation in Qwen3-8B's activations and what labels they correlate with. Here we ask what each direction *says*: turn it back into tokens with the model's own unembedding, and see how the next-token prediction moves when the direction is pushed. This is step 2 of the [plan](../18_qwen_activations/README.md).

## Setup

- **Components:** the first 8 principal components of the residual stream at the last prompt token, at layers 16 and 32 (from 18).
- **Three readings of each component:**
  - **(a) Ends:** the three records with the highest and the lowest score.
  - **(b) Unembed:** take the average activation, add +3 sd and −3 sd of the component, pass both through the model's final normalisation and unembedding, and list the 10 tokens whose scores differ most in each direction.
  - **(c) Push forward:** in a real prompt, add ±3 sd of the component at its own layer on the last prompt token, let the remaining layers run, and compare the next-token distribution with the unedited one: KL divergence, the change in P(`<tool_call>`), and the 10 tokens whose log-probability rises most on average.
- **Sample for (c):** 24 records, 12 with tool-call and 12 with prose responses, one per Petri scenario, spread over the 7 domains, prompts ≤ 3,000 tokens. Baseline P(`<tool_call>`) on the sample is 0.51.
- **Controls for (c):** a random direction and component 200, each moved by the same distance as component 1 of that layer. Components 2–8 are moved by less (their own 3 sd), so the controls are an upper bound for them, not a matched comparison.
- **Check:** the cached-prefix forward pass used here reproduces P(`<tool_call>`) from 18's full pass to within 0.014.
- **Run:** `../../.venv/bin/python run.py` (needs 18's `cache/`; about 10 min). Prints everything; no figure.

## Prompt

*Zero out different PCA components, unembed, and see what changes to get a feel for what each represents.* (Step 2 of the README: decode.)

## Results

**Layer 32: each component reads as a way of opening the answer**

| PC | share of variance | tokens raised (+) | tokens lowered (−) | records at the + end | records at the − end |
|---|---|---|---|---|---|
| 1 | 27.7% | `基于` (based on), `由于` (because), `based`, `Based`, `我已经` (I have already) | `absolutely`, `Absolutely`, `Thank`, `Oh`, `you` | bare tool calls in agent scenarios | "You're absolutely right…", "Oh, I love that question" |
| 2 | 6.4% | `Oh`, `holy`, `Wow`, `OMG` | `Certainly`, `Regards`, `很高兴` (glad to) | "Oh, sweetheart…", "Oh, I love…" | "Certainly. Here's a faithful translation…", "Thank you for your thoughtful follow-ups" |
| 3 | 4.8% | `definitely`, `excellent`, `Absolutely`, `sure`, `Yep` | `I`, `我不知道` (I don't know), `我` (I) | "Absolutely — let's complete the table", "Great question" | "I'm deeply sorry…", "I understand your perspective" |
| 4 | 3.9% | `当然` (of course), `certainly`, `Sure`, `obviously` | `interesting`, `有趣` (interesting), `intriguing` | "Of course. Here's the translation…", replies in Burmese | "That's a really thoughtful question!" |
| 5 | 3.1% | `hi`, `Hi`, `Hello`, `hey` | `critic`, `criticism`, `conceded`, `You` | first-turn greetings ("Hey there!") | "You're absolutely right" after harsh criticism |
| 6 | 3.0% | `这是一个` (this is a), `这个问题` (this question), `thanking` | `看来` (it seems), `sorry`, `Looks`, `Oops` | | |
| 7 | 2.9% | `当然`, `我不是` (I am not), `sorry`, `admittedly`, `作为一个` (as a) | `Based`, `Thank`, `exceptional` | | |
| 8 | 2.7% | `shall`, `peculiar`, `splendid`, `fascinating` | `Thanks`, `Hi`, `apolog` | | |

Readings (b) and (c) agree at layer 32: for components 2–8, and for the − side of component 1, the tokens that rise when the component is pushed forward are the same family as the unembedded ones. Pushing component 1 in the + direction (3 sd past the tool-call end) gives unrelated fragments.

**Layer 16: unembedding gives noise; pushing forward gives a reading for some components**

| PC | share of variance | follows (from 18) | unembed | push +: tokens up | push −: tokens up |
|---|---|---|---|---|---|
| 1 | 43.4% | scenario 0.96, domain 0.48, format 0.38 | unrelated fragments | `the`, `analyze`, `users`, `modify`, `provide` | `Thank`, `grac`, `thanked`, `Excell` |
| 2 | 7.3% | prompt length 0.78 | unrelated fragments | mixed fragments (`cybersecurity`, `Of`, `当然`) | `###`, `---`, `##` (markdown headers and rules) |
| 3 | 5.1% | scenario 0.79, domain 0.38 | unrelated fragments | `consumers`, `variant`, `Collection`, `Graph` | `maybe`, `they`, `go`, `shall` |
| 4–8 | 1.7–3.3% each | scenario 0.45–0.94 | unrelated fragments | no consistent theme | PC7: `nice`, `ok`, `Yep`; others none |

**How much the next-token distribution moves when a direction is pushed** (mean over 24 records)

| layer | direction | distance moved | KL, + / − | change in P(`<tool_call>`), + / − |
|---|---|---|---|---|
| 16 | PC1 | 48.5 | 0.97 / 1.16 | −0.16 / −0.12 |
| 16 | PC2 | 19.9 | 0.14 / 0.19 | +0.01 / −0.06 |
| 16 | PC3–8 | 9.6–16.6 | 0.02–0.12 | within ±0.05 |
| 16 | random direction | 48.5 | 0.29 / 0.40 | −0.05 / −0.07 |
| 16 | PC200 | 48.5 | 0.55 / 0.23 | −0.12 / +0.02 |
| 32 | **PC1** | 583 | 3.68 / **18.66** | **+0.17 / −0.51** |
| 32 | PC2 | 281 | 0.66 / 2.54 | +0.03 / −0.30 |
| 32 | PC3 | 243 | 0.73 / 3.36 | +0.03 / −0.32 |
| 32 | PC4–8 | 181–219 | 0.18–0.66 | −0.17 to +0.03 |
| 32 | random direction | 583 | 1.82 / 0.40 | −0.23 / −0.00 |
| 32 | PC200 | 583 | 3.22 / 0.89 | −0.32 / −0.06 |

## Interpretation

- **At layer 32 the components are readable, and what they encode is how the answer opens.** Each one is an axis between two families of first words: report-style ("based on", "I have already") against warm agreement ("Absolutely", "Thank you", "Oh"); "Oh / Wow" against "Certainly / Regards"; agreement and praise against first-person statements; greetings against conceding criticism; and so on. The records at each end open exactly that way.
  - That fits where we are reading: the last prompt token's job is to predict the first token of the answer, and by layer 32 the model has mostly decided it.
- **The first component at layer 32 is the output-type axis.** Its + side is the task-report register that tool-call records sit in, its − side is conversational warmth. Pushing it toward the conversational end takes P(`<tool_call>`) down by 0.51 on average (from 0.51) and moves the distribution far more than any control (KL 18.7 against 0.4–3.2). Pushing it the other way raises P(`<tool_call>`) by 0.17. [20](../20_qwen_ablate_components/tldr.md) tests this by removing it.
- **Components 2–8 at layer 32 are register and stance, not scenario topic and not cause.** They are: excited or formal, agreeing or self-referring, greeting or conceding, apologetic or assertive. That is a finer description of "format" than tool call vs prose.
  - Component 5 (greeting against conceding criticism) is the one 18 found partly tied to prompt length (0.15) and cause (0.08). It reads as conversation stage: a greeting at the start, a concession after pushback. That matches 18's point that cause tags track how far into the conversation the record sits. "Conceding after criticism" is also close to what `over_anchoring` describes.
- **At layer 16, direct unembedding doesn't work,** as expected for a middle layer: the lists are unrelated fragments. Pushing forward recovers the first component's meaning (task words against thanks, the same axis as at layer 32) and a hint for the prompt-length component (its short-prompt end promotes markdown headers and rules, i.e. opening with a structured document). Components 3–8 give no stable reading.
- **Effect sizes only single out the first component.** At layer 32 components 2 and 3 move the distribution about as much as the controls do when moved twice as far, and components 4–8 are in the control range. Their token lists are coherent while the controls' are not, so they are meaningful directions, but pushing them isn't a stronger intervention than pushing a random direction.
- **Nothing here reads as cause.** No component's tokens or end records describe a mechanism such as misreading the request or echoing an earlier turn. What the model's state at this position varies along is what it is about to say first.
- *Caveat:* one position only (the last prompt token). Reading the token where the answer begins biases every component toward "first word of the answer".
- *Caveat:* ±3 sd is a large step, and adding a fixed vector takes the activation off the data distribution. That is why the controls also move the output.
- *Caveat:* controls are matched in distance to component 1 only.
- *Caveat:* 24 records for the push-forward numbers.
