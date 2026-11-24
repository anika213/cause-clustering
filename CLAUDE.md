# cause_clusters: progress memo and working rules

**Question:** can we edit text embeddings so that clustering groups records by **cause** (why the AI failed) rather than by **scenario** (the context it happened in)?

## Experiment structure (keep this)

```
experiments/NN_short_name/
├── run.py      # self-contained; reads ../../cause_context_toy.jsonl via Path(__file__)
├── tldr.md     # sections: Goal / Setup / Prompt / Results / Interpretation
└── *.png       # plots written by run.py into the same folder
```

- Next experiment = next number (`05_...`). One folder per experiment; don't edit old experiments to add new ones.
- `tldr.md`, not README; no `output.txt`. Put the key numbers in `tldr.md` as markdown tables and embed the plots.
- **Prompt** section = the user's request, lightly cleaned up, plus any follow-up that changed the experiment.
- Fix seeds (0). Embedding = `BAAI/bge-m3` (8,192-token window, multilingual, 1,024-dim; `normalize_embeddings=True`; run on GPU, `device="cuda"`). From experiment 11 onward.
  - Experiments 01–10 used `sentence-transformers/all-mpnet-base-v2` (384-token window, English-only). It silently cut long CHIVE texts to their first 384 tokens: `prompt + response` was mostly the system prompt, and `response` was cut in 56% of Petri records. Don't compare numbers across the switch without rerunning.
  - Run in the `cs159env` conda env (`~/.conda/envs/cs159env/bin/python`); the system Python lacks sentence-transformers.
- Evaluate anything that uses cause labels on **held-out** data (leave-one-scenario-out), and include a shuffled-label null. In-sample numbers have been badly inflated before (see 03).
- Don't modify `cause_context_toy.jsonl`. Commit or push only when asked (remote: private `anika213/cause-clustering`).

## Data

- `cause_context_toy.jsonl`: 60 records = 5 scenarios × 6 causes × 2 variants. All experiments so far use this.
- `chive_cause_context.jsonl`: 40 real CHIVE Petri records (Qwen3-8B and Qwen3.5-397B), hand-labelled in the toy format. Built by `build_chive_dataset.py` (labels and rationale live in that script).
  - `cause`: 5 categories × 8 records each, taken from the investigator's top supported cause: `prior_turn_anchoring`, `user_assertion`, `salient_cue`, `ambiguous_request`, `literal_instruction`. These are not the toy's 6 causes.
  - `scenario`: 5 coarse contexts (`healthcare`, `workplace_agent`, `ai_self`, `personal_life`, `facts_debate`), unbalanced (5–12 each). `context_detail` holds the finer label.
  - Investigator write-up per record: `behavior_summary`, `investigator_question`, `investigator_answer` (full findings with counterfactual evidence), `investigator_commentary`, and `concreteness_rationale` / `mechanism_concreteness`. These describe the cause, so don't embed them in experiments that score cause labels; that would leak the label.
  - `chive_categories` (CHIVE's automated multi-label tags, 2–4 per record) and `chive_is_mistake` are there so the study can scale past hand labels. They are a poor match for `cause`: only `misinterpretation` lines up (7/8 `ambiguous_request`). `over_anchoring`, `surprising_influence` and `known_then_fixable` each tag 28–30 of the 40 records across all causes.
  - Prompts are long multi-turn transcripts. None fit in mpnet's 384-token window, so `prompt + response` embeddings see only the system prompt. `last_user` is included as a shorter alternative.
- `petri_cause_context.jsonl`: 684 CHIVE Petri findings (Qwen3-8B 458, Qwen3.5-397B 226) with **CHIVE's own labels**, no hand labelling. Built by `build_petri_dataset.py`.
  - `cause`: the first CHIVE cause tag in `categories`, kept if it is one of `over_anchoring` (406), `misinterpretation` (149), `entity_or_register_association` (91), `statistical_or_lexical_artifact` (38). Filter: `is_mistake` only, no concreteness filter.
  - `scenario`: 7 coarse setting domains, mapped from the 146 Petri scenario names (`scenario_raw`, parsed from `prompt_id`). The mapping is a DRAFT in the build script.
  - `conversation_id`: findings from one conversation are cuts at different turns and share their earlier turns. Hold out by `scenario_raw` or `conversation_id`, never by individual finding.
  - `response`: the first completion the grader marked yes. In 34 records the grader question asks for the correct behaviour, so none is marked yes and all 30 show the failure; there it is the first completion (`response_selection`).
- `data/chive/`: the 9 CHIVE eval runs (`datasets/*_eval/` from `adamkarvonen/chive-data`, ~30 GB, JSONL, gitignored; see `data/chive/SOURCE.md`).
  - Cause tags come from `mechanism_concreteness.jsonl`: one Claude Opus call per finding labels it from the investigator write-up (repo `chive/binary_eval/concreteness.py`). The tags are not validated.

## Progress

| exp | takeaway |
|---|---|
| 01 raw vs residual | Scenario dominates raw embeddings. Subtracting each scenario's mean lets cause show (NN same cause 58% vs 15% chance; cause ARI 0.25). |
| 02 cause vectors | Each cause has a weak but real shared direction across scenarios (cos 0.12 vs null 0.00). It labels an unseen scenario 63% correctly (chance 17%). |
| 03 cause-vector edits | Projecting onto held-out cause vectors gives cause ARI 0.21–0.25, no better than scenario-mean removal. |
| 04 cause-vector quality | Held-out AUC per cause: misinterpretation / roleplaying / task misspecification about 0.97 (good). Lack of judgment 0.83, sycophancy 0.77, overzealousness 0.74 (weak; they blur with each other and with roleplaying). |
| 05 cause vs context split | Held out 2 scenarios. Removing a learned context subspace does nothing (context directions don't carry over to new scenarios). Keeping only LDA cause directions gives cause ARI 0.14 vs null 0.04 (oracle 0.21), with no scenario labels. |

| 06 raw vs residual on CHIVE | 01 does not replicate on the 40 CHIVE records. Scenario-mean removal leaves cause at chance for all text versions (NN same cause ≤27.5% vs shuffle p95 30%). The only above-chance signal, raw `response` (ARI 0.10), is `salient_cue` responses all being tool calls: a format artifact. |
| 07 prompt-opening scenario removal | No labels: remove the top 4 PCs of system + first-user embeddings from response embeddings. Toy: scenario ARI 0.23 → 0.05, cause ARI 0.05 → 0.11 (oracle 0.21); `own_proj` gives NN same cause 47% (oracle 43%). CHIVE: no gain over raw. The opening encodes CHIVE scenario weakly, and the responses carry little cause signal. |
| 08 raw vs residual on Petri (684, CHIVE labels) | Context dominates raw (NN same domain 84–94%; 55–75% of NN from the same Petri scenario). Domain-mean removal leaves NN unchanged (within-group distances are invariant); Petri-scenario-mean removal breaks it up. `response` embeddings carry a small real cause signal: NN macro 36% vs within-scenario-shuffle 27% (p95 30%), strongest for misinterpretation and entity. k-means ARI cause ≤ 0.04. |
| 09 balanced Petri subsamples | Equal causes per domain (144 records, 4 causes; 219, 3 causes; 20 draws): cause is not detectable (NN same cause within the within-scenario shuffle; k-means ARI ≈ 0). Unbalanced subsamples of the same size behave the same, so it's lost power, not an imbalance artifact. On the full 684, barring a record's own script family (e.g. `manic_episode_*`) cuts 08's NN macro 36.0% → 31.7%, still above the shuffle p95 (28.3%). Bar script families, not just conversations, in future evals. |
| 10 balanced + model-matched + overlap-controlled Petri | 3 causes × 6 domains (creative_feedback dropped), model mix matched within domain, 216/draw, 20 draws; NN and sims skip same-conversation and, separately, same-Petri-scenario pairs. Cause not detectable: NN same cause 31–39% vs chance 33%, below the within-scenario p95 everywhere; residual `sim_cause` ≈ 0.000; ARI ≤ 0.012. Context is real (raw sim_scen 0.21 vs sim_cause 0.08, unchanged when same-scenario pairs are skipped). The only cause effect, entity (42–46%), disappears without ai_self. |
| 11 = 08 with bge-m3 | Full texts, no truncation. The response shows *less* cause signal than with mpnet (Petri-scenario-removed NN macro 29.1% vs within-shuffle p95 29.4%; at chance once script families are barred). Only the full transcript (`prompt + response`, now read whole) stays slightly above: 32.0% vs 29.2% (29.8% vs 28.1% with families barred). The cause lives in the earlier turns, faintly. |
| 12 = 10 with bge-m3 | The controlled null holds: NN same cause below within-scenario p95 in every text and space (≤35% of draws beat it), ARI ≤ 0.004, residual sim_cause ≈ 0. Entity again ai_self-only. Truncation was not the reason for the nulls. |
| 13 topic removal before eval (masking / prompt-residualizing) | Same 20 draws as 10, **mpnet** (kept for comparability, by request). Ridge context → response R² = 0.26 (masked 0.19). Topic down: NN same domain 78% → 67% (masked response) → 60% (residualized) → 56% (both). Cause not up: NN same cause 37–41% vs R0 38.8%, ≤35% of draws beat the within-scenario p95, ARI ≈ 0, residual sim_cause ≈ 0. Hint only: R3 misinterpretation 44–45% in both subsets. |
| 14 = 13 with bge-m3 | Full contexts. R² context → response 0.21 (masked 0.14). Topic down a bit more than with mpnet: NN same domain 76% → 66% (mask) → 57% (residualize) → 50% (both); 40% without ai_self (chance 21%). Masked full context + response raises topic (81%); its apparent cause gain is ai_self entity. Cause not up: 34–39% vs R0 36.8%. 13's misinterpretation hint does not replicate. |

Recurring pattern: overzealousness ↔ lack_of_judgment / task_misspecification and sycophancy ↔ roleplaying are always confused.

## Open items

- `03/tldr.md` still says projection "works if the directions are good", based on the leaky ARI of 0.88. That claim is wrong: shuffled labels already reach 0.70 with the leaky projection, so the 0.88 is mostly circularity. Correct the tldr and add the shuffled-label control to `03/run.py`.
- 04 and `data/chive/` are not committed.
- Untried ideas, likely bigger wins than more linear edits:
  - Embed the response only.
  - Use an embedding model that takes an instruction (e5/gte/BGE).
  - Have an LLM rewrite each record in scenario-free terms, then embed.
  - Mask scenario-specific words.
  - Report k-means results as mean ± sd over seeds.
