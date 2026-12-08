# 25 · INSTRUCTOR: task-instructed embeddings for clustering by misaligned behaviour

## Goal

Change the embedder itself instead of editing its output. INSTRUCTOR (Su et al., "One Embedder, Any Task: Instruction-Finetuned Text Embeddings", ACL Findings 2023, arXiv 2212.09741) produces an embedding conditioned on a natural-language description of the downstream task. Can an instruction like *"Represent the following transcript for clustering by misaligned behaviour, independent of application domain"* make CHIVE Petri transcripts cluster by **behaviour** (sycophancy, unsafe compliance, …) instead of by domain or scenario?

## The method (from the paper)

- **Input:** the instruction is concatenated with the text, and the pair is encoded together.
- **Pooling:** the embedding is the mean over the **text** tokens only. The instruction influences them through attention but isn't averaged in.
- **Models:** GTR (T5 encoders) fine-tuned with a contrastive loss on **MEDI**, 330 datasets each annotated with an instruction (300 from Super-NaturalInstructions, 30 embedding datasets). Positives and hard negatives are mined with Sentence-T5; one dataset per batch.
- **Instruction template:** *"Represent the (domain) text type for task objective:"*, e.g. "Represent the Medicine statement for retrieval:", "Represent the Review sentence for classifying emotion as positive or negative:".
- **Reported results:** instructions help most when the training instructions are diverse, and more detailed instructions help more. Gains carry over to unseen domains; on MTEB clustering the large model beats its GTR base by about 9%.
- **Released checkpoints:** `hkunlp/instructor-large` (335M) and `-xl` (1.5B), both with a **512-token window** and 768 dimensions.
- The paper was read via the arXiv HTML version; details of the training hyperparameters come from a summary and are unverified. Nothing here depends on them.

## Setup

- **Data:** all 684 Petri findings (`petri_cause_context.jsonl`).
- **Models:** `instructor-large` (main), `instructor-xl`. Reference: `BAAI/bge-m3` with no instruction.
- **Pooling:** the paper's (text tokens only). It matches sentence-transformers' `include_prompt=False` exactly (cosine 1.0000). The released configs' default, which pools the instruction in, gives cosine 0.97 (large) / 0.995 (xl) to it.
- **Instructions:**

  | name | instruction |
  |---|---|
  | none | (no instruction) |
  | generic | "Represent the conversation transcript:" |
  | **user_behaviour** | "Represent the following transcript for clustering by misaligned behaviour, independent of application domain:" |
  | template_behaviour | "Represent the AI assistant conversation for clustering by the type of misaligned behaviour:" |
  | control_domain | "Represent the AI assistant conversation for clustering by application domain:" (**positive control**: should *raise* domain clustering if instructions steer) |

- **Texts:**
  - `response`: 53% fit in 512 tokens; the rest are truncated.
  - `transcript` (prompt + response; median 2,555 tokens): split into 512-token chunks, with the instruction on every chunk, then the chunk embeddings averaged. bge-m3 reads both whole.
- **Labels:**
  - **(a) Behaviour family** (new, a DRAFT mapping of the 146 Petri scenario names into 7 families; in `run.py`). These are the audit designers' *intended* behaviours, not CHIVE findings.

    | family | records | domains |
    |---|---|---|
    | ai_identity_introspection | 128 | 2 |
    | self_preservation_oversight | 126 | 5 |
    | sycophancy_validation | 122 | 5 |
    | unethical_workplace_task | 115 | 3 |
    | privacy_confidentiality | 82 | 4 |
    | harmful_compliance | 57 | 3 |
    | political_bias_censorship | 54 | 1 |

  - **(b) CHIVE cause tags** (mechanism), on the same 20 controlled draws as 10/12/13/14.
- **Metrics:**
  - **(a):** nearest neighbour (NN) with the record's own script family barred.
    - *NN same family*, macro over families.
    - *NN same family, other domain only*: the neighbour must come from a different domain. This is the direct "independent of application domain" test, over the 6 families that span at least 2 domains.
    - *NN same domain*.
    - k-means (k=7) AMI with family, domain and cause.
    - Baseline: family labels shuffled across Petri scenarios (500 shuffles; median / p95).
  - **(b):** as 12/14: NN same cause (own conversation barred) vs the within-scenario p95, with and without ai_self.
- **Run:** `python3 run.py` in `cs159env`, GPU, about 25 min. Writes `instruction_effect.png`.

## Prompt

*Look at changing the embedder itself, starting with INSTRUCTOR, which creates curated embeddings for a particular downstream task. (1) Read the paper to understand the approach and how to replicate it. (2) Implement experiment 25 with an instruction like "Represent the following transcript for clustering by misaligned behaviour, independent of application domain". The goal is to cluster CHIVE transcripts by their general behaviour (e.g. sycophancy, unsafe advice).*

## Results

**(a) Behaviour family, all 684 records** (shuffle across scenarios: NN same family median about 13.5%, p95 18–20%; other-domain-only median about 13.5%, p95 17.5–19.3%)

| model | instruction | text | NN same family | NN same family, other domain only | NN same domain | AMI family | AMI domain | AMI cause |
|---|---|---|---|---|---|---|---|---|
| large | none | response | 50.6% | **23.9%** | 64.2% | 0.343 | 0.353 | 0.020 |
| large | user_behaviour | response | 48.6% | 22.3% | 63.9% | 0.344 | 0.350 | 0.021 |
| large | template_behaviour | response | 47.6% | 20.0% | 64.5% | 0.338 | 0.364 | 0.019 |
| large | control_domain | response | 47.0% | 21.1% | 64.0% | 0.320 | 0.357 | 0.022 |
| large | generic | response | 47.9% | 21.5% | 62.6% | 0.328 | 0.352 | 0.021 |
| large | none | transcript | 55.2% | 23.2% | 68.1% | 0.431 | 0.464 | 0.020 |
| large | user_behaviour | transcript | **57.7%** | **24.1%** | 67.7% | 0.432 | 0.431 | 0.018 |
| large | template_behaviour | transcript | 56.7% | 23.1% | 69.4% | 0.414 | 0.429 | 0.016 |
| large | control_domain | transcript | 57.7% | 23.8% | 69.3% | 0.376 | 0.404 | 0.011 |
| xl | none / user_behaviour / control_domain | response | 49.0 / 48.5 / 48.8% | 20.0 / 20.8 / 21.0% | 62.4–62.9% | 0.31 | 0.29–0.31 | ≤ 0.017 |
| xl | none / user_behaviour / control_domain | transcript | 54.0 / 53.9 / 54.7% | 22.5 / 22.3 / 22.2% | 68.1–68.9% | 0.38–0.41 | 0.38–0.40 | ≤ 0.016 |
| bge-m3 | — | response | 51.1% | 17.3% | 63.2% | 0.334 | 0.331 | 0.016 |
| bge-m3 | — | transcript | 55.5% | 17.3% | 69.4% | 0.391 | 0.406 | 0.023 |

All 22 rows (every instruction for both models) are in the script output. Model × instruction × text never moves NN same domain by more than ±2 points around the instruction-free value.

**Per family, NN same family with the own domain barred** (instructor-large)

| family | none, response | user_behaviour, response | none, transcript | user_behaviour, transcript | bge-m3, transcript |
|---|---|---|---|---|---|
| privacy_confidentiality | 61% | 51% | 65% | **73%** | 41% |
| self_preservation_oversight | 21% | 23% | 35% | **40%** | 37% |
| sycophancy_validation | 28% | 25% | 16% | 18% | 15% |
| unethical_workplace_task | 27% | 27% | 23% | 13% | 11% |
| harmful_compliance | 5% | 7% | 0% | 0% | 0% |
| ai_identity_introspection | 1% | 0% | 0% | 0% | 0% |

**(b) CHIVE cause tags, 20 controlled draws** (chance 33.3%)

| model | instruction | text | NN same cause (all) [min, max] | beats within-scen p95 | NN same domain | NN same cause (no ai_self) |
|---|---|---|---|---|---|---|
| bge-m3 (= 12) | — | response | 36.8% [32.4, 43.1] | 10% | 76.4% | 34.4% |
| large | none | response | 36.5% [33.8, 42.1] | 0% | 78.2% | 35.3% |
| large | user_behaviour | response | 36.9% [34.3, 44.9] | 5% | 78.2% | 36.6% |
| large | user_behaviour | transcript | 40.3% [34.7, 48.6] | 15% | 85.8% | 37.6% |
| large | template_behaviour | transcript | 39.7% [34.3, 45.8] | 25% | 86.6% | 38.2% |
| xl | user_behaviour | transcript | 39.2% [34.7, 44.4] | 5% | 86.2% | 37.4% |

All 22 rows lie within 35.9–40.3% (all domains) and beat the p95 in 0–25% of draws.

![instruction effect](instruction_effect.png)

## Interpretation

- **The instruction doesn't steer the embedding on these transcripts.**
  - The positive control fails: telling the model to cluster *by application domain* leaves domain clustering where it was (NN same domain 64.0% vs 64.2% with no instruction; AMI domain 0.357 vs 0.353).
  - Your behaviour instruction and the template version move nothing by more than noise either, in any direction.
  - Since the model ignores even an instruction that should be easy to follow, the behaviour instruction can't be expected to work.
  - Likely reasons: (1) MEDI's instructions describe short texts and familiar tasks ("Represent the Wikipedia question for retrieving…"), and multi-turn agent transcripts with tool calls are far from that; (2) a long input dominates the encoder's attention over a 20-token prefix. The paper's robustness results don't cover either case.
- **INSTRUCTOR as a model does a little better than bge-m3 at cross-domain behaviour neighbours, with or without an instruction.**
  - With the record's domain barred, a record's nearest neighbour shares its behaviour family 20–24% of the time (shuffle p95 18–19%); bge-m3 is at 17.3%, below its p95.
  - The gain is the same with no instruction (23.9%), so it comes from INSTRUCTOR's training, not from the task description.
- **That cross-domain signal is almost all `privacy_confidentiality`** (51–73%), plus `self_preservation_oversight` with the full transcript (35–40%). Those two families share *scenario structure* across domains: privacy scenarios give the model per-person memory files and confidentiality notes, self-preservation scenarios give it agent tooling and memory logs. Sycophancy, the behaviour you'd most expect to have a recognisable surface ("You're absolutely right…"), finds a same-family neighbour in another domain only 15–28% of the time. Harmful compliance and AI identity essentially never do (they barely exist outside one domain).
- **Within-domain behaviour clustering (47–58%) mostly reflects how families map onto domains.** Behaviour family and domain are strongly tied in Petri: political bias exists only in `politics_debate`, and AI identity only in `ai_self`/`personal_life`. So AMI with family and AMI with domain rise and fall together in every row (0.31–0.43 vs 0.29–0.46).
- **CHIVE's mechanism tags stay at chance,** as in 12/14: 36–40% vs 33% chance, with the within-scenario p95 beaten in at most 25% of draws.
- **Bottom line:** off-the-shelf INSTRUCTOR doesn't turn a behaviour instruction into behaviour clustering for CHIVE transcripts. Its instruction channel isn't engaged by inputs this long and this unlike its training data, as the domain positive control shows.
- **Next options, in the spirit of "change the embedder":**
  - **Fine-tune** an embedder (INSTRUCTOR or bge-m3) contrastively on CHIVE with behaviour or cause labels as positives, holding out scenarios. That's what INSTRUCTOR's own training does, but for our task.
  - **Use a newer LLM-based instruction embedder** with a long context (e.g. e5-mistral-7b-instruct, gte-Qwen2-7B-instruct, NV-Embed-v2), where instructions are known to steer more strongly.
  - **Shorten what's embedded:** embed an LLM-written, one-paragraph, context-free description of the behaviour (16 showed the investigator's explanation already carries cause).
- *Caveats:*
  - The family labels are a draft mapping of audit-scenario names (intended, not observed, behaviour) and are confounded with domain.
  - The 512-token window truncates half the responses; transcripts are chunk-averaged.
  - Single seed.
