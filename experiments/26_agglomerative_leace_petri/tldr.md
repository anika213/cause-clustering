# 26 · Agglomerative clustering of Petri responses after LEACE scenario (no fixed K)

## Goal

25 used k-means with K = 8, which forces 8 clusters whether or not they exist. Here the number of clusters is left to the data: build the whole tree, then ask at which cut (if any) the records are more clustered than a single blob would be.

## Setup

- **Data:** all 684 records of `../../petri_cause_context.jsonl`; bge-m3 embeddings from 23's cache.
- **Texts:** `response` and `prompt + response`.
- **Spaces** (L2-normalised): `raw` (centred) and `LEACE scenario` (Petri scenario erased, 131 classes; γ = 0, which here equals Petri-scenario-mean subtraction, see 22 / 24). One record is alone in its class, is erased to zero, and is left out (683 clustered).
- **Clustering:** Ward linkage. No K is given.
- **Choosing the cut:** for every k from 2 to 40, the cosine silhouette of the cut is compared with a **one-blob null**: Gaussian data with the same covariance as the space, clustered the same way (20 draws). The cut is the k with the largest gap over the null mean.
  - A space counts as **more clustered than a blob** only if its best gap is larger than the best gap any null draw reaches against the other draws. Otherwise the chosen k is arbitrary.
  - 40 is a cap I set so clusters stay readable (17 records on average). When the choice lands on the cap, the structure is finer than that.
- **Stability:** ARI between the cut and the same cut refitted on 80% subsamples (20 draws).
- **Descriptions:** as 25. [clusters_response_raw.md](clusters_response_raw.md), [clusters_response.md](clusters_response.md), [clusters_transcript_raw.md](clusters_transcript_raw.md), [clusters_transcript.md](clusters_transcript.md).

## Prompt

> can you try clustering using agglomerative clustering (no specific # of clusters) after using LEACE on each scenario (exp 26)? also start trying to cluster chive behavior summary / cause detail after LEACE on scenario (exp. 27, 28). provide the same type of output; the clusters_response_raw vs clusters_response & clusters_transcript is super helpful

## Results

![silhouette vs one-blob null](silhouette.png)

| text | space | chosen k | silhouette | blob null | more clustered than a blob? | subsample ARI |
|---|---|---|---|---|---|---|
| `response` | raw | 39 (cap is 40) | 0.114 | 0.010 | yes | 0.61 |
| `response` | LEACE scenario | 13 | 0.009 | 0.005 | **no** | 0.18 |
| `prompt + response` | raw | 40 (cap) | 0.250 | 0.016 | yes | 0.66 |
| `prompt + response` | LEACE scenario | 40 (cap) | 0.063 | 0.010 | yes | 0.27 |

What the clusters line up with (AMI; 0 = random partition):

![alignment](alignment.png)

- **Raw, both texts:** strongly clustered, and finer is always better up to the cap. The clusters are Petri scenarios (AMI 0.52 for `response`, 0.67 for the transcript).
- **`response` after LEACE scenario: no cluster structure.** The silhouette curve sits inside the null band at every k. The 13-cluster cut is an arbitrary slicing of one blob (subsample ARI 0.18).
  - The one group that keeps coming back is the bare tool call: cluster 7 here (48 records, 100% tool calls, 98% in the shortest length quartile). It was also the one tight cluster in 25.
  - The rest are loose registers, as in 25: "As an AI… guidelines" (cluster 6), consciousness / language-model talk (5), safety refusals (9), the 397B model's technical self-analysis (4, 68% 397B vs 33% overall).
- **`prompt + response` after LEACE scenario: clustered, but by conversation.** The gap only opens past k ≈ 12 and keeps growing to the cap. AMI is highest with conversation (0.24), then Petri scenario (0.18) and domain (0.14). 22 of the 40 clusters hold 3–6 records, and those are mostly cuts of one conversation at different turns, which share their earlier turns.

![map of response embeddings](map_response.png)

([map_transcript.png](map_transcript.png), [dendrogram.png](dendrogram.png).)

## Interpretation

- Letting the data pick K confirms 25 and makes it sharper: after the scenario is erased, the `response` embeddings are statistically one blob. There is no "natural" number of clusters to find, apart from tool calls vs everything else.
- The transcript does keep structure after erasure, but it is shared text between cuts of the same conversation, not behaviour. Scenario-mean removal can't remove it, because a scenario usually holds two conversations (`_e1`, `_e2`) and each has its own content.
- Petri-scenario AMI is not exactly zero after erasure (0.04 and 0.18) for the same reason: clusters that follow conversations also follow scenarios.
- Caveat on the null: it tests "one Gaussian blob with this covariance". It can miss weak structure, and near-duplicate records (same conversation) will always beat it at fine cuts.
