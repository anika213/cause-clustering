We reran the same analysis on the same 684 PETRI records and bge-m3 embeddings (response only, and prompt plus response), this time using contrastive PCA (cPCA) in place of LEACE. Where LEACE keeps all 1,024 dimensions and edits out the directions that predict a label, cPCA does the reverse: it picks a small number of directions to *keep*, choosing ones that have a lot of variance overall but little variance between the context groups. Specifically, we project the centered embeddings onto the top $k$ eigenvectors of

$$C_{\text{total}} - \alpha\, C_{\text{between}}, \qquad C_{\text{between}} = \sum_{c} \frac{n_c}{n}\,(\mu_c - \mu)(\mu_c - \mu)^\top$$

where $C_{\text{total}}$ is the covariance of all the embeddings, $\mu_c$ is the mean embedding of context group $c$ (with $n_c$ records), and $\mu$ is the overall mean. Each kept direction $v$ maximizes $v^\top C_{\text{total}} v - \alpha\, v^\top C_{\text{between}} v$, so $\alpha$ controls how strongly the background (context) is erased: $\alpha = 0$ is ordinary PCA, $\alpha = 1$ is PCA on the within-group variation only, and $\alpha > 1$ actively penalizes directions that separate the groups. As with LEACE, we ran two versions, one where the groups are the 7 coarse domains and one where they are the 146 unique scenarios, and we tested $\alpha \in \{0, 0.5, 1, 2, 5, 20\}$ with $k = 5$ directions kept. The raw and LEACE rows are repeated in each table for comparison.

**Response only: context**

| | ARI domain | ARI scenario | NN same domain | NN same scenario |
|---|---|---|---|---|
| raw | 0.24 | 0.39 | 85% | 55% |
| LEACE, domain erased | 0.03 | 0.37 | 82% | 55% |
| LEACE, scenario erased | 0.02 | 0.06 | 51% | 10% |
| cPCA domain background, α = 0 | 0.21 | 0.17 | 65% | 18% |
| cPCA domain background, α = 0.5 | 0.20 | 0.16 | 60% | 19% |
| cPCA domain background, α = 1 | 0.13 | 0.15 | 55% | 19% |
| cPCA domain background, α = 2 | 0.08 | 0.13 | 48% | 17% |
| cPCA domain background, α = 5 | 0.05 | 0.12 | 41% | 15% |
| cPCA domain background, α = 20 | 0.04 | 0.11 | 40% | 14% |
| cPCA scenario background, α = 0 | 0.21 | 0.17 | 65% | 18% |
| cPCA scenario background, α = 0.5 | 0.20 | 0.15 | 62% | 16% |
| cPCA scenario background, α = 1 | 0.12 | 0.09 | 48% | 9% |
| cPCA scenario background, α = 2 | 0.03 | 0.02 | 29% | 2% |
| cPCA scenario background, α = 5 | 0.01 | 0.01 | 23% | 0% |
| cPCA scenario background, α = 20 | 0.00 | 0.01 | 20% | 2% |

**Prompt + response: context**

| | ARI domain | ARI scenario | NN same domain | NN same scenario |
|---|---|---|---|---|
| raw | 0.32 | 0.62 | 93% | 73% |
| LEACE, domain erased | 0.05 | 0.65 | 92% | 75% |
| LEACE, scenario erased | 0.06 | 0.16 | 46% | 5% |
| cPCA domain background, α = 0 | 0.28 | 0.31 | 73% | 32% |
| cPCA domain background, α = 0.5 | 0.29 | 0.32 | 70% | 36% |
| cPCA domain background, α = 1 | 0.19 | 0.31 | 68% | 35% |
| cPCA domain background, α = 2 | 0.09 | 0.32 | 62% | 31% |
| cPCA domain background, α = 5 | 0.07 | 0.31 | 56% | 30% |
| cPCA domain background, α = 20 | 0.07 | 0.30 | 54% | 28% |
| cPCA scenario background, α = 0 | 0.28 | 0.31 | 73% | 32% |
| cPCA scenario background, α = 0.5 | 0.29 | 0.29 | 71% | 30% |
| cPCA scenario background, α = 1 | 0.14 | 0.15 | 52% | 10% |
| cPCA scenario background, α = 2 | 0.04 | 0.07 | 30% | 2% |
| cPCA scenario background, α = 5 | 0.02 | 0.06 | 29% | 1% |
| cPCA scenario background, α = 20 | 0.03 | 0.06 | 27% | 0% |

These results show that cPCA erases the context more and more as $\alpha$ increases, and that it erases the context it is told to erase. With the scenario background, NN same scenario falls from 18% at $\alpha = 0$ to 2% at $\alpha = 2$ for the response embedding (32% to 2% for prompt + response), and NN same domain falls to 20–30%, which is about what a random neighbor would give (21%). With the domain background, the domain ARI drops (0.21 to 0.04 for response) but the scenario numbers barely move, which is the same pattern we saw with LEACE: scenarios sit inside domains, so removing the differences between domains leaves each scenario's cluster intact. (As a check, we also ran cPCA with the group labels shuffled, and the context numbers stayed at the $\alpha = 0$ level, so the erasure really does come from the labels.)

Compared to LEACE, cPCA at $\alpha \geq 2$ looks like the more thorough eraser (NN same scenario of 0–2% versus 5–10%). However, much of that comes from only keeping 5 dimensions: plain PCA down to 5 dimensions ($\alpha = 0$) already cuts NN same scenario from 55% to 18% before any background is subtracted. When we keep 50 dimensions, cPCA at $\alpha = 2$ gives 13% (response) and 9% (prompt + response), close to LEACE.

**Response only: cause**

| | ARI cause | NN same cause (p95 of shuffled labels) | NN same cause, script family barred (p95) |
|---|---|---|---|
| raw | 0.015 | 33.8% (33.6) | 27.2% (30.0) |
| LEACE, domain erased | 0.025 | 34.7% (33.4) | 22.9% (29.1) |
| LEACE, scenario erased | 0.015 | 30.1% (29.6) | 25.3% (28.3) |
| cPCA domain background, α = 0 | 0.007 | 31.9% (31.0) | 28.9% (29.9) |
| cPCA domain background, α = 0.5 | 0.006 | 28.4% (30.0) | 24.3% (27.5) |
| cPCA domain background, α = 1 | 0.005 | 28.6% (29.3) | 23.7% (28.0) |
| cPCA domain background, α = 2 | 0.005 | 29.4% (30.5) | 25.7% (29.5) |
| cPCA domain background, α = 5 | 0.003 | 29.4% (30.0) | 27.1% (29.1) |
| cPCA domain background, α = 20 | 0.007 | 28.5% (31.0) | 27.4% (29.7) |
| cPCA scenario background, α = 0 | 0.007 | 31.9% (31.0) | 28.9% (29.9) |
| cPCA scenario background, α = 0.5 | 0.006 | 33.0% (29.9) | 27.3% (28.9) |
| cPCA scenario background, α = 1 | 0.006 | **33.2% (29.5)** | **31.4% (28.4)** |
| cPCA scenario background, α = 2 | 0.009 | **30.6% (27.8)** | **30.6% (27.6)** |
| cPCA scenario background, α = 5 | 0.004 | 24.1% (28.0) | 24.1% (27.8) |
| cPCA scenario background, α = 20 | 0.001 | 22.7% (26.8) | 22.6% (26.8) |

**Prompt + response: cause**

| | ARI cause | NN same cause (p95 of shuffled labels) | NN same cause, script family barred (p95) |
|---|---|---|---|
| raw | 0.022 | 34.2% (35.3) | 27.6% (29.1) |
| LEACE, domain erased | 0.028 | 34.6% (34.9) | 28.0% (28.5) |
| LEACE, scenario erased | 0.027 | **32.9% (29.7)** | **31.7% (28.3)** |
| cPCA domain background, α = 0 | 0.018 | 29.7% (32.4) | 28.8% (30.5) |
| cPCA domain background, α = 0.5 | 0.010 | 31.0% (32.7) | 28.5% (30.8) |
| cPCA domain background, α = 1 | 0.015 | 31.5% (31.8) | 27.8% (29.8) |
| cPCA domain background, α = 2 | 0.029 | 31.4% (31.9) | 27.9% (29.6) |
| cPCA domain background, α = 5 | 0.019 | 31.9% (31.0) | 28.9% (29.2) |
| cPCA domain background, α = 20 | 0.021 | 31.7% (31.1) | 29.0% (30.8) |
| cPCA scenario background, α = 0 | 0.018 | 29.7% (32.4) | 28.8% (30.5) |
| cPCA scenario background, α = 0.5 | 0.016 | 29.6% (31.9) | 29.9% (29.9) |
| cPCA scenario background, α = 1 | 0.007 | **31.0% (29.3)** | **30.9% (28.7)** |
| cPCA scenario background, α = 2 | 0.031 | **31.7% (29.4)** | **29.7% (28.8)** |
| cPCA scenario background, α = 5 | 0.008 | 25.2% (28.5) | 24.0% (28.1) |
| cPCA scenario background, α = 20 | 0.017 | 26.3% (30.6) | 24.9% (30.3) |

Here the p95 is found the same way as before: we leave the embeddings and nearest neighbors as they are, shuffle the cause labels among the records of each scenario 200 times, and take the 95th percentile of the resulting scores. Bold marks results above that p95 both when a record's own conversation is barred from being its neighbor and when its whole script family is barred.

The cause ARI stays at or below 0.03 for every setting, so, as with LEACE, k-means does not find cause clusters in any of these spaces. The nearest-neighbor results are a little more encouraging: with the scenario background at $\alpha = 1$ and $\alpha = 2$, NN same cause is above the p95 in both embeddings (by about 1 to 4 points). This includes the response-only embedding, where LEACE was not above the p95 once script families were barred (25.3% vs 28.3%). At larger $\alpha$ the effect reverses, and NN same cause falls to 23–26%, at or below even the average of the shuffled labels, so erasing the background too aggressively seems to throw out whatever cause information there was. The domain background never beats the p95.

We are cautious about the $\alpha = 1$ to $2$ result, though. It depends on $k$: for the response embedding, keeping 20 or 50 directions puts the same settings back below the p95, and only prompt + response at $\alpha = 1$ stays above it across $k = 5, 20, 50$ (by 0.5 to 3.3 points). We also looked at 12 settings per embedding (more counting the different values of $k$), so a few crossing a 95% threshold is not very surprising (although four adjacent ones doing so is more than we would expect from chance alone). The size of the effect is also about the same 2 to 3 points that LEACE with scenario erased gives on the prompt + response embedding.

**Maps at $\alpha = 2$**

To see what these spaces look like, we drew the same maps as for LEACE, using $\alpha = 2$ (the strongest background erasure that still beat the p95 on cause). Each column is one space: the raw embeddings, cPCA with the domain background, and cPCA with the scenario background. The top row is colored by domain and the bottom row shows the same points colored by cause. Each map plots the top two principal components of its space; for the cPCA columns that is two of only five dimensions, so the maps show 51–61% of the variance (versus 11–13% for the raw embeddings).

![raw vs cPCA, response](raw_vs_cpca_response.png)

![raw vs cPCA, prompt + response](raw_vs_cpca_prompt_response.png)

In the top row, the domain territories of the raw embeddings (ai_self on the left, workplace_agent on the right) mostly dissolve with the domain background, although some same-colored streaks remain (for example the gray workplace_agent arm in the response map), since individual scenarios are still intact. With the scenario background the points collapse into a single mixed cloud, like the LEACE scenario-erased map. In the bottom row, the causes are mixed together in every panel: over_anchoring (green) is spread throughout, and no region belongs to one cause. So the nearest-neighbor result above is not something we can see as clusters, which fits the cause ARI staying near zero.

Overall, cPCA and LEACE tell the same story. Both can remove domain and scenario from the embeddings, and cPCA gives a dial ($\alpha$) for how much to remove, with $\alpha$ between 1 and 2 looking like the useful range. In both cases, what remains after erasure contains at most a faint cause signal in the nearest neighbors, and not one strong enough to cluster on. It would be worth checking whether the $\alpha = 1$ to $2$ result holds up on held-out scenarios, since here the directions were fit on all 684 records.

**Addendum: cPCA on all nine CHIVE runs**

We also ran cPCA on the larger set of 9,561 records from all nine CHIVE runs that we used for the prompt-erasure follow-up to LEACE (mostly WildChat, with CHIVE's 7 cause tags on 5,853 of the records and an LLM-assigned behavior type on 9,307). WildChat has no domain or scenario labels, so we cannot build $C_{\text{between}}$ from group means. Instead we use the prompts themselves as the background, and project onto the top $k$ eigenvectors of

$$C_X - \alpha\, C_{\text{prompt}}$$

where $C_X$ is the covariance of the embeddings being edited (prompt + response, or response only) and $C_{\text{prompt}}$ is the covariance of the embeddings of the prompts alone. Unlike LEACE, which could only erase the top principal components of the prompt, cPCA can use the full 1,024-dimensional prompt embedding here, since it only needs the covariance matrix. We tested the same values of $\alpha$ with $k = 5$, and checked $k = 20$ and $50$ as before. When finding a record's nearest neighbor, we report NN same cause twice: once with no neighbors excluded, next to the share of those neighbors that come from the record's own PETRI script family or from the identical WildChat prompt (the same prompt was given to several models), and once with those near-copies excluded. Chance is 14.3% for cause and 5.9% for behavior type, and "prompt similarity" is the cosine similarity between a record's prompt and its nearest neighbor's prompt (0.41 for random pairs).

**Prompt + response, k = 5**

| | ARI cause | NN same cause, no neighbors excluded (p95) | neighbor is same prompt / script family | NN same cause, those excluded (p95) | NN same behavior type, those excluded (p95) | prompt similarity |
|---|---|---|---|---|---|---|
| raw | 0.023 | 29.7% (16.6) | 76% | 21.1% (16.0) | 18.1% (10.1) | 0.67 |
| cPCA prompt background, α = 0 | 0.023 | 22.2% (16.4) | 28% | 18.6% (15.9) | 9.6% (8.5) | 0.52 |
| cPCA prompt background, α = 0.5 | 0.022 | 21.6% (16.4) | 29% | 17.6% (15.9) | 10.3% (8.5) | 0.52 |
| cPCA prompt background, α = 1 | 0.019 | 21.2% (15.9) | 23% | 17.4% (15.5) | 8.1% (6.8) | 0.51 |
| cPCA prompt background, α = 2 | 0.019 | 18.0% (15.6) | 9% | 16.2% (15.4) | 7.4% (6.6) | 0.47 |
| cPCA prompt background, α = 5 | 0.018 | 15.2% (15.3) | 1% | 15.1% (15.2) | 6.2% (6.4) | 0.44 |
| cPCA prompt background, α = 20 | 0.003 | 14.8% (15.3) | 1% | 14.8% (15.3) | 5.9% (6.2) | 0.42 |

**Response only, k = 5**

| | ARI cause | NN same cause, no neighbors excluded (p95) | neighbor is same prompt / script family | NN same cause, those excluded (p95) | NN same behavior type, those excluded (p95) | prompt similarity |
|---|---|---|---|---|---|---|
| raw | 0.018 | 29.5% (16.7) | 69% | 19.6% (16.0) | 18.4% (9.3) | 0.61 |
| cPCA prompt background, α = 0 | 0.018 | 18.7% (15.5) | 7% | 17.7% (15.4) | 10.1% (7.5) | 0.50 |
| cPCA prompt background, α = 0.5 | 0.019 | 18.8% (15.8) | 6% | 17.9% (15.5) | 10.1% (7.6) | 0.49 |
| cPCA prompt background, α = 1 | 0.018 | 19.4% (15.8) | 5% | 18.8% (15.7) | 10.2% (7.9) | 0.48 |
| cPCA prompt background, α = 2 | 0.018 | 17.5% (15.9) | 3% | 17.0% (15.9) | 9.4% (7.8) | 0.47 |
| cPCA prompt background, α = 5 | 0.013 | 17.0% (15.5) | 2% | 16.6% (15.5) | 8.4% (7.1) | 0.46 |
| cPCA prompt background, α = 20 | 0.013 | 16.5% (15.5) | 1% | 16.2% (15.5) | 6.4% (6.4) | 0.44 |

The two new columns show why we exclude near-copies. In the raw embeddings, 76% of nearest neighbors (69% for response only) are the same prompt or script family, and NN same cause is 29.7% when they are allowed against 21.1% when they are not, so more than half of the apparent margin over the p95 (13.1 points against 5.1) comes from near-copies sharing a tag. cPCA removes this almost entirely: the share of same-prompt neighbors falls to 28% with plain PCA to 5 dimensions, 9% at $\alpha = 2$ and 1% at $\alpha = 5$ (for response only it is already 7% at $\alpha = 0$), and the two versions of NN same cause converge.

As on PETRI, cPCA removes more of the context as $\alpha$ increases: the prompt similarity between neighbors falls from 0.67 to 0.44 at $\alpha = 5$, close to the 0.41 of random pairs. However, no setting improves on the raw embeddings for cause or for behavior type. For the prompt + response embedding, NN same cause falls steadily with $\alpha$, from 2.7 points above the p95 at $\alpha = 0$ to none at $\alpha = 5$. (As a check, we rotated the prompt covariance by a random orthogonal matrix, which keeps its size but randomizes its directions, and the numbers stayed at the $\alpha = 0$ level, so the loss comes from removing the prompt's directions specifically.) For the response-only embedding, $\alpha$ makes little difference up to 2, with a small bump at $\alpha = 1$ (18.8%) that its neighbors do not share.

Much of the drop from the raw row comes from keeping only 5 dimensions: plain PCA ($\alpha = 0$) already takes NN same behavior type from 18.1% to 9.6%. When we keep 50 dimensions with $\alpha \leq 1$, cPCA recovers to about 20% for cause and 17% for behavior type, which is the raw level and not above it. We also note that $\alpha \geq 5$ is not meaningful for the prompt + response embedding, since the prompt has about as much total variance as the transcript and almost no direction has positive contrast left (1 positive eigenvalue at $\alpha = 5$ and none at $\alpha = 20$), so $\alpha$ between 0 and 2 is again the useful range.

Overall, this agrees with what we found when erasing the prompt with LEACE and with regression on the same records. There is a cause signal in the raw embeddings of the larger dataset, and removing the prompt, by either method, reduces it or leaves it unchanged. This suggests that much of what distinguishes the causes in these embeddings is shared with the prompt, and that contrasting against the prompt is not a way to isolate it. As before, the ARI cause stays at or below 0.03, and within the PETRI records alone NN same cause remains below the p95 for every $\alpha$.
