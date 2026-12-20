# 33, explained: what happens when we LEACE the Petri embeddings

This is the longer, chattier companion to [tldr.md](tldr.md). Same numbers, more explanation.

## The short version

On the toy set, LEACE looked great: erase the scenario, and records regroup by cause (cause ARI 0.01 → 0.38, see [22](../22_leace_cpca_toy/tldr.md)). We wanted the same before/after picture for the real Petri data.

It doesn't happen. LEACE erases the context just as it should, but no cause structure appears. The only thing left is a roughly 3-point edge over the null when the whole transcript is embedded, and it is too small to show up in a map or in clustering.

## What we did

We took all 684 Petri records and embedded them with bge-m3 in two ways:

- **`response`**: only the model's reply.
- **`prompt + response`**: the whole transcript, including the reply.

For each, we look at three versions of the embedding space:

1. **Raw**: untouched.
2. **LEACE domain**: the 7 coarse domains erased (`ai_self`, `workplace_agent`, and so on).
3. **LEACE Petri scenario**: all 146 fine-grained Petri scenarios erased.

LEACE works like this: you give it a label, and it makes the smallest possible edit to the embeddings such that no *linear* classifier can read that label any more. In practice it shifts things so every class has the same mean. It only gets the context labels and never sees the cause labels, so nothing about cause can leak in.

## Domain vs Petri scenario: what's the difference?

They are two levels of the same hierarchy. A **domain** is a broad setting, and there are 7 of them. A **Petri scenario** is one specific test script, and there are 146. Every scenario sits inside exactly one domain.

One wrinkle: 20 scenarios have only one record. LEACE erases a label by giving every class the same mean, and a one-record class's mean is the record itself, so those 20 records get moved onto the global mean and are erased entirely. We accept that. It treats every scenario the same way, and it's 20 records of 684. (An earlier version pooled those 20 by domain to avoid this; the results barely differ.)

That nesting explains most of the results:

- **Erasing domain is a light touch.** It removes 6 directions out of 1,024. The 7 domain centres now coincide, but each scenario is still its own tight clump. Since a record's nearest neighbour is usually from its own scenario, and its scenario is all one domain, the neighbour is still from the same domain. That's why "NN same domain" barely moves (85% → 82%) even though domain has been "erased".
- **Erasing Petri scenario is the heavy version.** It removes 145 directions, and it takes domain out with it, because once every scenario has the same centre, every domain does too. Now the scenario clumps really are gone: "NN same scenario" falls from 55% to 10% (and 73% → 5% for full transcripts).

So domain erasure removes the broad layout between domains, and scenario erasure also removes the clumps within them. If cause were hiding underneath the context, the scenario-erased space is where we'd expect to see it.

## How to read the images

Both images have the same layout:

- **Three columns** = the three spaces: raw, domain erased, scenario erased.
- **Two rows** = the *same* map drawn twice. The top row is coloured by domain, the bottom row by cause. The dots are in identical positions; only the colours change.
- Each map is the top two principal components of its space, i.e. the 2-D view that shows the most spread.
- The numbers in each panel title are computed in the full 1,024-dim space, not from the 2-D picture.

What we hoped for was the toy pattern: the top row going from colour blocks to a mix (context gone), and the bottom row going from a mix to colour blocks (cause appears).

### Image 1: `response`

![raw vs LEACE, response](raw_vs_leace_response.png)

- **Top left (raw, by domain):** clear territories. `ai_self` (blue) fills the left, `workplace_agent` (grey) is the tail on the right, `personal_life` and `health_wellbeing` sit at the top, and `politics_debate` is at the bottom left. The embedding is mostly encoding what the conversation is about.
- **Top middle (domain erased):** the territories are gone and the colours overlap around the centre. You can still see small same-colour streaks, like the grey arm at the upper right. Those are individual scenarios, which domain erasure doesn't touch.
- **Top right (scenario erased):** one blob. No territories and no streaks.
- **Bottom row (by cause):** green (`over_anchoring`, 59% of the data) is everywhere, with the other three causes scattered through it. This is true in all three panels. Erasing context changes the shape of the cloud but never sorts the colours.

### Image 2: `prompt + response`

![raw vs LEACE, prompt + response](raw_vs_leace_prompt_response.png)

- **Top left (raw, by domain):** even more structured than the response-only map. There are tight little clumps, like the pink `personal_life` clump on the right and the orange `creative_feedback` strip at the top. Those are records from the same scenario, which share most of their transcript, so they land almost on top of each other. The numbers agree: 73% of nearest neighbours come from the same scenario, versus 55% for responses.
- **Top middle (domain erased):** the domains are re-centred onto each other, but the small clumps survive (see the blue clump at the top right). This is the nesting point again: domain erasure moves the clumps without breaking them up.
- **Top right (scenario erased):** the clumps are gone and it's one blob.
- **Bottom row (by cause):** same as before. Green everywhere, nothing sorted.

## The numbers, and how to read them

Three kinds of number show up in the panel titles and the tables in the tldr:

- **k-means ARI**: run k-means, then compare the clusters to a label. 0 means no better than random, 1 means a perfect match.
- **NN same X**: for each record, find its nearest neighbour and check whether it shares label X. A record's own conversation is never allowed as the neighbour (those overlap heavily in text). A stricter version also bars the record's whole script family.
- **Shuffle p95**: the null. We shuffle the cause labels *within each scenario* 200 times and recompute. A result only counts if it beats the 95th percentile of those shuffles.

For cause we use the *macro* average (average the hit rate over the 4 causes, chance 25%), because otherwise always guessing `over_anchoring` would score 59%.

**Did the erasure work?** Yes.

| | ARI domain | ARI scenario | NN same domain | NN same scenario |
|---|---|---|---|---|
| `response`, raw | 0.24 | 0.39 | 85% | 55% |
| `response`, domain erased | 0.03 | 0.37 | 82% | 55% |
| `response`, scenario erased | 0.02 | 0.06 | 51% | 10% |
| `prompt + response`, raw | 0.31 | 0.62 | 93% | 73% |
| `prompt + response`, domain erased | 0.05 | 0.65 | 92% | 75% |
| `prompt + response`, scenario erased | 0.06 | 0.16 | 46% | 5% |

Domain erasure kills domain clustering and leaves scenario clustering exactly where it was. Scenario erasure kills both.

**Did cause appear?** No.

| | ARI cause | NN same cause (p95) | family barred (p95) |
|---|---|---|---|
| `response`, raw | 0.015 | 33.8% (33.6) | 27.2% (30.0) |
| `response`, domain erased | 0.025 | 34.7% (33.4) | 22.9% (29.1) |
| `response`, scenario erased | 0.015 | 30.1% (29.6) | 25.3% (28.3) |
| `prompt + response`, raw | 0.022 | 34.2% (35.3) | 27.6% (29.1) |
| `prompt + response`, domain erased | 0.028 | 34.6% (34.9) | 28.0% (28.5) |
| `prompt + response`, scenario erased | 0.027 | **32.9%** (29.7) | **31.7%** (28.3) |

Cause ARI is 0.01–0.03 everywhere, which is effectively zero. The toy went to 0.38.

Two things in this table are easy to misread:

- **The raw NN numbers look highest (34%) but they aren't signal.** Look at the null next to them: it's also 34–35%. In the raw space your neighbour is usually from your own scenario, and scenarios have lopsided cause mixes, so you match on cause "for free". The within-scenario shuffle keeps that freebie, which is why the null is high too. When scenario is erased, both the score and the null drop, and what matters is the gap between them.
- **`response` + domain erased beats its p95 with conversations barred (34.7 vs 33.4) but falls well below with families barred (22.9 vs 29.1).** So that one is near-duplicate scripts matching each other, not cause.

**The one real exception** is the bold row: full transcript, scenario erased. It beats the null under both barring rules, by about 3 points (32.9 vs 29.7, and 31.7 vs 28.3). That matches what 11 and 24 found: there is a faint cause signal in the earlier turns of the transcript, and it's close to what you get from just subtracting scenario means. LEACE doesn't amplify it.

## What I take from this

- **LEACE isn't the bottleneck.** It does its job; the context is linearly gone. There is just very little cause structure in these embeddings to uncover. The toy worked because cause was written into the text by construction.
- **Domain erasure alone is close to pointless here.** Scenarios carry the context, and they survive it.
- **Scenario erasure doesn't remove everything.** NN same domain is still 46–51% afterwards, against roughly 21% chance. My reading (not tested here): LEACE only equalises class means, and domains still differ in other ways, like how spread out they are. You can see `ai_self` forming the outer halo of the blob in the right-hand panels.

## Caveats

- The 2-D maps show only 6–13% of each space's variance. They're a fair picture of the context structure (which lives in the top components), but the full-space numbers are the evidence.
- The 20 single-record scenarios are erased to (numerically) zero in the scenario-erased space, so their nearest neighbours there are arbitrary. They are still counted in the statistics, which adds a little noise to those rows.
- LEACE is fitted on all 684 records, so "context is erased" is an in-sample statement. That's fine for the cause question, since cause labels are never used in the fit.
- Only one LEACE setting is drawn. 24 tried the other variants and the cause numbers moved by 2–3 points at most.
- CHIVE's cause tags are unvalidated LLM labels. A null here could partly mean the labels are noisy, not only that the embeddings lack cause.
