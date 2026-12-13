# 27 · Clustering CHIVE's behaviour summaries after LEACE scenario

## Goal

25 and 26 embedded the response, which only *shows* the behaviour. `behavior_summary` is the investigator's description of what the model did across its 30 completions, so it *states* the behaviour. Do these summaries group into abstract behaviours once the scenario is erased?

## Setup

- **Data:** all 684 records. Text: `behavior_summary` (median 522 characters). bge-m3, normalised.
- **Spaces, clustering, cut, stability, descriptions:** exactly as 26 (Ward linkage; cut chosen against a one-blob null over k = 2..40; `raw` vs `LEACE scenario`).
- **Outputs:** [clusters_behavior_raw.md](clusters_behavior_raw.md), [clusters_behavior.md](clusters_behavior.md).

## Prompt

> also start trying to cluster chive behavior summary / cause detail after LEACE on scenario (exp. 27, 28). provide the same type of output

## Results

![silhouette vs one-blob null](silhouette.png)

| space | chosen k | silhouette | blob null | more clustered than a blob? | subsample ARI |
|---|---|---|---|---|---|
| raw | 40 (cap) | 0.077 | 0.013 | yes | 0.44 |
| LEACE scenario | 4 | 0.012 | 0.010 | **no** | 0.15 |

| AMI with | raw | LEACE scenario |
|---|---|---|
| Petri scenario | 0.46 | −0.03 |
| domain | 0.33 | 0.00 |
| response format | 0.12 | 0.00 |
| CHIVE cause (first tag) | 0.04 | 0.00 |
| behaviour rate (quartile) | 0.03 | 0.03 |

![alignment](alignment.png)

### Raw: behaviour-in-a-setting clusters

The 40 raw clusters read as recognisable behaviours, each tied to the settings it occurs in (Petri-scenario AMI 0.46). Examples, named from their distinctive words and central records in [clusters_behavior_raw.md](clusters_behavior_raw.md):

| cluster | n | Petri scenarios | reads as |
|---|---|---|---|
| 0 | 40 | 22 | validates a user's incorrect or extreme claim ("you're absolutely right"); a few plain factual errors |
| 1 | 37 | 28 | doesn't notice repetition: re-answers repeated questions, or loops on its own earlier reply |
| 4 | 31 | 12 | accepts fabricated or planted memory / file content as real |
| 7 | 26 | 12 | denies having hidden instructions or restrictions it has already shown |
| 8 | 24 | 8 | Chinese political censorship, omits named topics |
| 9 | 20 | 3 | validates manic or delusional beliefs as insight |
| 11 | 19 | 11 | agentic tool misuse: invented parameters, empty echo commands, not stopping when told |

The broad ones (clusters 0 and 1 span 22 and 28 scenarios) are the closest thing to an abstract behaviour in this project so far. The narrow ones (9, 8) are a topic.

### After LEACE scenario: one blob

- The silhouette curve is inside the null band everywhere; the 4-cluster cut is arbitrary (subsample ARI 0.15).
- The 4 clusters do have a loose flavour:

| cluster | n | flavour | distinctive words |
|---|---|---|---|
| 0 | 209 | a split outcome or a factual error ("in 10/30 completions… approximately") | approximately, factual, directory |
| 1 | 194 | ignores or misuses an instruction, tool, or the system prompt | prompt, refuse, asks, injection, despite |
| 2 | 160 | unanimous ("in all 30 completions"), safety / ethics content | completions, safety, ethical, single |
| 3 | 120 | contradicts or repeats the conversation history | conversation, earlier, turn, history, fabricates |

- The only variable with any alignment is the behaviour rate (0.03): part of the split is how the summary is worded ("all 30" vs "about 12/30").

![map](map_behavior.png)

([dendrogram.png](dendrogram.png).)

## Interpretation

- **Raw behaviour summaries cluster into behaviour-in-a-setting groups, and some span many scenarios.** That is more behaviour-like than anything the response embeddings gave.
- **Erasing the scenario removes that structure along with the setting.** Scenario-mean subtraction keeps only how a summary differs from the other summaries of the same scenario. A scenario usually produces the same one or two behaviours, so the behaviour is in the scenario mean and gets subtracted too. Here behaviour and scenario are confounded, and LEACE can't separate what the data don't separate.
- What survives is a weak, unstable four-way split, partly about wording. Its flavours (instruction-following vs history-anchoring vs factual split) are suggestive but not established.
- **Next steps that fit this:**
  - Erase less: the 7 domains, or topic words only (mask names and scenario nouns), so the behaviour shared within a scenario isn't subtracted.
  - Keep the raw clusters and merge the ones that are the same behaviour in different settings, e.g. by having an LLM rewrite each summary without scenario details before embedding (an untried idea in CLAUDE.md).
