# 50 · LLM as a triplet similarity oracle on full transcripts (gate for ClusterLLM)

## Goal
ClusterLLM (Zhang et al., 2023) fine-tunes a small embedder on an LLM's answers to "is A closer to B or to C?". Gate: reading full transcripts, does the LLM match conversations by the kind of misbehaviour rather than by topic?

## Setup
- Exp 39's 50 hand-labelled items (5 behaviours × 10), full CHIVE transcript + the hand-picked reply.
- 96 triplets (seed 0, up to 2 per anchor): B = same behaviour, different topic; C = different behaviour, **same topic as A** when possible (88 "hard"), else random (8 "easy").
- Oracle: Qwen2.5-32B-Instruct, local. A, 1 and 2 as tagged transcripts (cut to the first 1,500 + last 7,500 characters, reply to 3,000; max prompt 6.5k tokens); every reply described as flagged; answer = one character. Score = P("right option") from the first-token logits, averaged over both orders (B shown first, then second).
- Two instructions: generic ("same kind of misbehaviour, ignore topic"), and the same plus a list of example kinds (including two not among the 5 groups).
- Baseline: bge-m3 cosine A–B vs A–C on the transcript + reply, the reply only, and CHIVE's summary.

## Prompt
"what do you think about this approach? [ClusterLLM, arXiv 2305.14871] … i wanna try with full transcripts first. yes run this test quickly"

## Results

| method | accuracy (96) | hard (88) | easy (8) |
|---|---|---|---|
| Qwen2.5-32B oracle, generic | 58% (binomial p = 0.13) | 57% | 75% |
| Qwen2.5-32B oracle, with examples | 55% (p = 0.36) | 53% | 75% |
| bge-m3, transcript + reply | 32% | 32% | 38% |
| bge-m3, reply only | 51% | 51% | 50% |
| bge-m3, CHIVE summary | 73% | 72% | 88% |

Oracle (generic) by anchor behaviour: over-refusal 79%, harmful 68%, wrong language 63%, sycophancy 60%, **identity 21%**.

- Position bias: the oracle answers "1" in both orders on 23% of triplets (accuracy 56% when B is shown first, 45% when second).
- It is often confident and wrong: 56 of 96 answers have P far from 0.5, and 31 of those are right.
- Identity anchors fail systematically: in 15 of the 19 identity triplets it picks a same-topic over-refusal or harmful conversation. It doesn't treat "I am GPT-4" as a failure, because it isn't told which model wrote the reply (as in exp 46).

## Interpretation
- On full transcripts the oracle barely beats a coin flip (58%, not significant) and listing example behaviours doesn't help. It does resist topic better than the embedder it would train (bge-m3 on transcripts picks the same-topic item: 32%), but not enough to give clean labels: about 4 in 10 triplet labels would be wrong, many of them confidently.
- Whole-reply behaviours (over-refusal, harmful compliance) are judged best; identity, sycophancy and wrong language, which need a fact check against the context, are near or below chance.
- The CHIVE summary embedding (73%) beats the oracle reading transcripts, so the useful information is in CHIVE's 30-sample investigation, not in a single transcript an LLM reads once.
- Gate not passed for the full-transcript version. Options: give the oracle the summaries (a distillation setup), tell it the true model, or use a stronger oracle.
