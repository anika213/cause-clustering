One limitation of the tests above is that LEACE only erases what the label names (a domain or a scenario), and it needs those labels to exist. As a follow-up, we tried removing the prompt itself, which requires no labels: we take the prompt + response embedding $x$ and remove the information in the embedding of the prompt alone, $z$. We ran this on all nine CHIVE runs (9,561 records, mostly WildChat, with CHIVE's 7 cause tags on 5,853 of them and an LLM-assigned behavior type on 9,307).

LEACE cannot be given all 1,024 dimensions of $z$, since every direction of $x$ is correlated with some direction of the prompt and it would then erase the entire embedding. Instead, we have LEACE erase the top $k$ principal components of the prompt embeddings ($k = 600$ covers 99% of the prompt's variance). To use the full prompt embedding, we subtract from each record the part of its embedding that a linear regression predicts from its own prompt, $r(x, z) = x - Bz$, where $B$ is fit on other records (5 folds).

| | ARI cause | NN same cause (p95 of shuffled labels) | NN same behavior type (p95) |
|---|---|---|---|
| raw | 0.023 | 21.1% (16.0) | 18.1% (10.1) |
| LEACE, top 100 prompt directions erased | 0.002 | 18.3% (15.8) | 13.2% (8.6) |
| LEACE, top 600 prompt directions erased | 0.001 | 15.9% (15.1) | 9.7% (6.5) |
| regression on full prompt subtracted | 0.003 | 18.6% (15.4) | 13.9% (7.4) |
| same, with prompts shuffled between records | – | 21.1% (16.1) | 17.6% (10.2) |

Neighbors are barred from sharing a PETRI script family or the same WildChat prompt; chance is 14.3% for cause and 5.9% for behavior type.

With this much data there is a cause signal in the raw embeddings (21.1% against a p95 of 16.0%), but removing the prompt makes it smaller instead of larger, under both methods. When the prompts are shuffled between records first, the numbers stay at the raw level, so the loss comes from removing each record's own prompt. This suggests that much of what separates the causes is carried by the prompt, either because the cause truly depends on the kind of request or because CHIVE's tags follow the type of task; we cannot yet tell these apart. Some signal does survive the full-prompt removal (about 3 points above the p95 for cause and 6.5 for behavior type), but it comes from the WildChat records only, and the ARI cause is near zero everywhere. Thus erasing the prompt removes context without labels, but it does not uncover cause.
