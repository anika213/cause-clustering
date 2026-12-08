# 27 · Within-investigation behavioural separation

## Goal

Before evaluating the whole pipeline: inside a single CHIVE investigation, do the completions that show the investigated behaviour (P) separate from those that don't (N), in the embedding space? And does 26's contrastive fine-tuning make that separation better?

## Setup

- **Data:** [26](../26_counterfactual_contrastive/tldr.md)'s prepared set (Qwen3-8B WildChat, `data/derived/26/investigations.jsonl`).
  - Main split: the 100 held-out **test** investigations. The 350 **train** investigations are shown to reveal memorisation.
  - Each investigation has its baseline prompt and its counterfactual prompt versions, with up to 4 P and 4 N completions per version (median 35 P and 52 N per test investigation).
  - P / N comes from CHIVE's grader verdict, oriented by 26's direction rule.
- **Embedders:** MiniLM frozen; the two fine-tuned MiniLMs from 26 (spec run: lr 2e-5, 256 tokens; best-on-val run: lr 1e-4, 512 tokens, 5 epochs); bge-m3.
- **Per-investigation metrics:**

  | metric | what it tells you |
  |---|---|
  | mean cosine within P | do behaviour-present completions group together? |
  | mean cosine within N | do behaviour-absent completions group together? |
  | mean cosine between P and N | are the two separated? |
  | silhouette (cosine, P/N labels) | overall separation quality |
  | triplet accuracy | over **every** anchor a ∈ P, positive p ∈ P, negative n ∈ N: share with cos(a, p) > cos(a, n). Exhaustive, chance 0.5 |

- **Two versions of each:**
  - **pooled:** all prompt versions of the investigation together;
  - **same version:** pairs only within one prompt version, so the prompt text and topic are held fixed.

  Silhouette is pooled only (a single version has at most 4 + 4 completions).
- **Run:** `python3 run.py` in `cs159env`, GPU, about 15 min. Writes `separation_scatter.png` and `examples_pca.png`.

## Prompt

*Let's stick with 26's training set for now. Before evaluating the entire pipeline I want to visualise a couple of things. Within-investigation behavioural separation: for each CHIVE investigation, split the completions into P (target behaviour present) and N (absent) using the existing grader verdicts; embed all completions and calculate their pairwise cosine similarities. Visualise it on a scatter-like plot to see clusters, and calculate: mean similarity within P, within N, between P and N; silhouette score; triplet accuracy.*

## Results

**Pooled (all prompt versions)**, mean ± sd over investigations. "P tighter" = share of investigations with within-P > between-P/N.

| embedder | split | within P | within N | between P–N | within P − between | P tighter | silhouette | triplet acc |
|---|---|---|---|---|---|---|---|---|
| MiniLM frozen | test | 0.786 ± 0.121 | 0.736 ± 0.143 | 0.723 ± 0.170 | +0.063 | 86% | +0.073 ± 0.152 | 0.640 ± 0.139 |
| MiniLM fine-tuned (26 spec) | test | 0.949 ± 0.046 | 0.930 ± 0.077 | 0.920 ± 0.105 | +0.028 | 85% | +0.070 ± 0.170 | 0.619 ± 0.141 |
| MiniLM fine-tuned (26 best val) | test | 0.725 ± 0.149 | 0.679 ± 0.164 | 0.666 ± 0.170 | +0.059 | 75% | +0.074 ± 0.160 | 0.601 ± 0.142 |
| **bge-m3** | test | 0.856 ± 0.081 | 0.820 ± 0.093 | 0.810 ± 0.111 | +0.047 | **89%** | **+0.085 ± 0.155** | **0.666 ± 0.146** |
| MiniLM frozen | train | 0.776 | 0.737 | 0.723 | +0.053 | 82% | +0.071 | 0.623 |
| MiniLM fine-tuned (26 spec) | train | 0.952 | 0.936 | 0.929 | +0.022 | 83% | +0.066 | 0.612 |
| MiniLM fine-tuned (26 best val) | train | 0.760 | 0.647 | 0.614 | **+0.146** | **92%** | **+0.106** | **0.661** |
| bge-m3 | train | 0.845 | 0.818 | 0.809 | +0.036 | 88% | +0.073 | 0.642 |

**Same prompt version only** (topic held fixed)

| embedder | split | within P | within N | between P–N | within P − between | P tighter | triplet acc |
|---|---|---|---|---|---|---|---|
| MiniLM frozen | test | 0.881 | 0.871 | 0.830 | +0.051 | 88% | 0.650 ± 0.160 |
| MiniLM fine-tuned (26 spec) | test | 0.971 | 0.966 | 0.946 | +0.025 | 83% | 0.641 ± 0.156 |
| MiniLM fine-tuned (26 best val) | test | 0.775 | 0.761 | 0.718 | +0.055 | 66% | 0.605 ± 0.165 |
| **bge-m3** | test | 0.921 | 0.913 | 0.882 | +0.038 | 88% | **0.689 ± 0.165** |
| MiniLM fine-tuned (26 best val) | train | 0.792 | 0.727 | 0.636 | +0.156 | 91% | 0.667 |

**Scatter:** one dot per held-out investigation; above the dotted line = behaviour-present completions are closer to each other than to behaviour-absent ones.

![separation scatter](separation_scatter.png)

**PCA of four held-out investigations:** every completion; orange = behaviour present, grey = absent; diamonds = completions of the original prompt, dots = edited prompts.

![PCA examples](examples_pca.png)

## Interpretation

- **P and N separate only weakly inside an investigation, for every embedder.**
  - In 75–89% of held-out investigations the behaviour-present completions are closer to each other than to the absent ones, but only by a few hundredths of cosine.
  - Silhouette is +0.07 to +0.09: the two groups overlap almost completely.
  - Triplet accuracy is 0.60–0.69, above chance but far from clean.
- **Within P is consistently higher than within N.** When the model shows the behaviour, its answers resemble each other more; when it doesn't, they vary more. That fits CHIVE's behaviours, many of which are convergences on a specific detail.
- **The visible structure is prompt version, not behaviour.** In the PCA plots, completions group by which counterfactual edit they answer, with P and N mixed inside each group. The die-roll investigation (third row) splits into two tight clusters, each containing both.
- **26's fine-tuning doesn't improve held-out separation.**
  - The spec model compresses the whole space (cosines ≈ 0.93–0.97), leaving rankings about where they were (0.619 vs 0.640).
  - The best-on-val model separates its *training* investigations clearly better (gap +0.146, silhouette +0.106, triplet 0.661) but held-out ones *worse* than frozen (0.601 vs 0.640). It memorised the training investigations' specific details, which matches 26.
- **bge-m3, untrained, is the best on held-out investigations** (triplet 0.666 pooled and 0.689 within a version; silhouette +0.085), probably because it reads whole responses: many behaviours sit late in long answers that MiniLM truncates.
- **Relation to 26's triplet accuracy (0.456 frozen):** 26 sampled deliberately *hard* triplets (positive from a different prompt version, negative from the anchor's own version), where shared prompt text works against the behaviour. The exhaustive version here also includes easy triplets in which the positive shares the anchor's prompt. Both are valid; this one is more generous.
- *Caveats:*
  - Up to 4 + 4 completions per prompt version (sampled in 26's prepare step), so same-version numbers rest on few pairs.
  - Grader verdicts can be noisy at the P/N boundary.


---

## Addition: pairwise-similarity heatmaps (`heatmaps.py`)

**Prompt:** *For each investigation, compute the full pairwise cosine-similarity matrix and sort completions by behavioural verdict. Produce the same heatmap twice, ordering by behavioural verdict (does block structure emerge?) and by prompt version (is the block structure stronger?).*

- **Method:** for each of the 100 held-out investigations, the cosine matrix of all its completions, drawn twice on the same colour scale:
  - ordered by verdict (P then N, prompt version inside each);
  - ordered by prompt version (verdict inside each).
- **Block contrast** = mean cosine within blocks − mean cosine between blocks (diagonal excluded). Behaviour blocks: 2; prompt-version blocks: one per version with ≥ 2 completions.
- **Embedders:** MiniLM frozen, MiniLM fine-tuned (26 best val), bge-m3. After this run, the user asked to use a single embedder (bge-m3) going forward.
- **Run:** `python3 heatmaps.py`. Writes `heatmaps_<prompt_id>.png` (four example investigations) and `heatmap_block_contrast.png`.

| embedder | block contrast, behaviour: mean (median) | block contrast, prompt version: mean (median) | version > behaviour |
|---|---|---|---|
| MiniLM frozen | +0.027 (+0.003) | **+0.128 (+0.086)** | 93% of investigations |
| MiniLM fine-tuned (26 best val) | +0.028 (+0.004) | +0.073 (+0.042) | 84% |
| bge-m3 | +0.021 (+0.004) | +0.088 (+0.060) | 92% |

![block contrast](heatmap_block_contrast.png)

![die-roll investigation](heatmaps_prompt_003561.png)

- **Ordered by verdict, no block structure emerges in the typical investigation** (median contrast +0.003 to +0.004).
  - In the die-roll example, the P/P, N/N and P/N quadrants show the same stripe pattern four times: whether the simulated roll came out 4 doesn't change similarity.
  - Only a handful of investigations have strong behaviour blocks.
- **Ordered by prompt version, the block structure is clearly stronger**, in 84–93% of investigations. Completions of the same edited prompt are near-identical, and the verdict strip shows P and N mixed inside each block.
- **Fine-tuning (26)** weakens the prompt-version blocks (+0.128 → +0.073) without creating behaviour blocks, consistent with 26's "topic suppression, no behaviour".
- **Transcript explorer:** `transcript_viewer/` (published as a private claude.ai artifact). It lets you click any cell of these matrices (bge-m3, the four example investigations) and read the two transcripts, their prompt versions and verdicts.

## Addition: UMAP views (`umap_views.py`)

**Prompt:** *Try UMAP instead of PCA. Use cosine distance, several random seeds and n_neighbors 5, 15, 30. Colour by behaviour and separately by prompt version.*

- **Method:** bge-m3 only. UMAP (cosine, min_dist 0.1) of every completion in each held-out investigation, with n_neighbors ∈ {5, 15, 30} and seeds {0, 1, 2}: 900 layouts. Each layout is coloured by behaviour and, separately, by prompt version (original prompt + the 6 largest edits in colour, the rest grey).
- **Quantitative check** in the 2-D layouts, over all 100 investigations × 3 seeds:
  - silhouette with each labelling;
  - 5-NN purity (share of a point's 5 nearest 2-D neighbours with the same label) against the chance rate from label frequencies.
- **Run:** `python3 umap_views.py`. Writes `umap_summary.png`, `umap_seeds.png` and `umap_examples_<prompt_id>.png`.

| space | silhouette: behaviour | silhouette: prompt version | 5-NN same behaviour (chance) | 5-NN same version (chance) |
|---|---|---|---|---|
| original (cosine) | +0.085 | +0.015 | 70.5% (53.6%) | 34.8% (7.2%) |
| UMAP n_neighbors = 5 | +0.109 | −0.053 | 69.7% (53.6%) | 35.2% (7.2%) |
| UMAP n_neighbors = 15 | +0.123 | −0.072 | 69.5% (53.6%) | 34.6% (7.2%) |
| UMAP n_neighbors = 30 | +0.120 | −0.081 | 68.9% (53.6%) | 33.7% (7.2%) |

Across seeds, the sd of each mean is ≤ 0.004.

![UMAP summary](umap_summary.png)

![UMAP, die-roll investigation](umap_examples_prompt_003561.png)

![UMAP seed stability](umap_seeds.png)

- **Local neighbourhoods follow prompt version far more than behaviour.** A completion's nearest neighbours share its prompt version 4.8× as often as chance (34.6% vs 7.2%), but its verdict only 1.3× as often (69.5% vs 53.6%).
- **The silhouette ranking is misleading here:** version silhouette is negative because many edits produce near-identical answers and fall into one shared cluster (in the die-roll example, the original prompt and five edits form one blob). Those versions interleave, which silhouette penalises. The clusters UMAP draws are therefore *groups of prompt versions*, with P and N mixed inside them.
- **Robustness:** layouts are stable across seeds (cluster membership unchanged; only position and rotation vary), and n_neighbors 5–30 changes nothing material. UMAP adds no behaviour structure that the original space lacks; the numbers barely move from the original cosine space.
