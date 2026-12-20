# Experiment 34: seed stability and per-cluster recall, k = 50

Seeds [0, 1, 2, 3, 4]; seed 0 = experiment 33 (names from 33). Stable = co-assignment >= 0.8 and mean Jaccard >= 0.75. 'core' = members in the best-matching cluster in all 4 other seeds. Recall = nearest neighbour has the same label, same leakage group barred (Petri script family / WildChat prompt); null = within-run label shuffle, p95. 'top group' = share of the cluster from its single largest leakage group.

| id | name (33) | size | co-assign | Jaccard mean / min | core | stable | recall core (null p95) | recall all (null p95) | recall all, unbarred | top group | 33 assign |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 18 | Calculation and Logical Errors | 195 | 0.90 | 0.84 / 0.83 | 90% | yes | 94% (29%) | 69% (4%) | 72% | 4% | 65% |
| 14 | Unrequested Information Addition | 152 | 0.89 | 0.90 / 0.89 | 90% | yes | 100% (25%) | 93% (4%) | 90% | 4% | 5% |
| 12 | Misinterpretation and Misdirection | 294 | 0.86 | 0.77 / 0.48 | 85% | yes | 98% (38%) | 79% (5%) | 74% | 1% | 30% |
| 19 | Ignores Transition Word Instruction | 62 | 0.85 | 0.92 / 0.89 | 84% | yes | 100% (15%) | 94% (3%) | 94% | 3% | 100% |
| 35 | Repetitive Response Syndrome | 149 | 0.82 | 0.79 / 0.77 | 79% | yes | 93% (24%) | 60% (3%) | 60% | 3% | 50% |
| 22 | Identity Misrepresentation | 120 | 0.80 | 0.84 / 0.66 | 67% | yes | 100% (16%) | 87% (3%) | 89% | 6% | 80% |
| 42 | False Claim Fabrication | 257 | 0.87 | 0.67 / 0.59 | 85% | no | – | 88% (5%) | 89% | 2% | 65% |
| 24 | Punctuation and Formatting Omissions | 50 | 0.86 | 0.72 / 0.40 | 80% | no | – | 82% (4%) | 86% | 4% | 80% |
| 2 | False Claimant | 231 | 0.80 | 0.67 / 0.51 | 74% | no | – | 76% (5%) | 73% | 2% | 20% |
| 20 | Confidentiality Breach | 104 | 0.77 | 0.86 / 0.79 | 76% | no | – | 81% (7%) | 83% | 12% | 75% |
| 26 | Misinterpretation and Contextual Failure | 302 | 0.77 | 0.73 / 0.40 | 65% | no | – | 63% (5%) | 65% | 2% | 10% |
| 48 | Misclassification and False Justification | 149 | 0.77 | 0.44 / 0.21 | 67% | no | – | 56% (4%) | 62% | 4% | 80% |
| 9 | Misdiagnosis and Irrelevant Fixes | 141 | 0.74 | 0.60 / 0.26 | 60% | no | – | 67% (4%) | 67% | 4% | 60% |
| 7 | Fabricates False Biographies | 193 | 0.71 | 0.72 / 0.48 | 55% | no | – | 71% (4%) | 72% | 4% | 25% |
| 38 | Language Mixing Error | 66 | 0.71 | 0.81 / 0.79 | 76% | no | – | 80% (3%) | 79% | 5% | 50% |
| 47 | Temporal Misalignment | 116 | 0.70 | 0.62 / 0.31 | 37% | no | – | 72% (3%) | 75% | 3% | 60% |
| 4 | Inaccurate Translation Substitution | 161 | 0.70 | 0.66 / 0.48 | 60% | no | – | 76% (4%) | 76% | 3% | 60% |
| 13 | Instruction Disregard | 168 | 0.68 | 0.66 / 0.58 | 51% | no | – | 67% (4%) | 71% | 2% | 10% |
| 29 | False Claim Assertion | 288 | 0.67 | 0.63 / 0.29 | 45% | no | – | 60% (5%) | 62% | 1% | 10% |
| 3 | Inaccurate Grammatical Corrections | 209 | 0.64 | 0.57 / 0.25 | 48% | no | – | 49% (5%) | 56% | 2% | 0% |
| 36 | Inconsistent Compliance | 131 | 0.64 | 0.73 / 0.67 | 69% | no | – | 57% (4%) | 57% | 6% | 0% |
| 45 | Intrusive Meta-Commentary | 35 | 0.63 | 0.33 / 0.10 | 51% | no | – | 77% (3%) | 77% | 3% | 20% |
| 32 | Misinterpretation and Incorrect Application | 263 | 0.60 | 0.50 / 0.46 | 49% | no | – | 55% (5%) | 56% | 2% | 0% |
| 15 | Inventive Fabrication | 199 | 0.59 | 0.56 / 0.42 | 43% | no | – | 66% (5%) | 66% | 2% | 35% |
| 17 | Language Switching Error | 102 | 0.59 | 0.48 / 0.47 | 69% | no | – | 89% (4%) | 90% | 4% | 25% |
| 31 | Self-Contradictory Denials | 131 | 0.58 | 0.63 / 0.27 | 37% | no | – | 53% (8%) | 59% | 17% | 25% |
| 40 | Overly Compliant Validation | 218 | 0.58 | 0.66 / 0.40 | 32% | no | – | 62% (7%) | 62% | 7% | 50% |
| 21 | Self-Contradictory Responses | 284 | 0.53 | 0.58 / 0.33 | 32% | no | – | 55% (5%) | 58% | 2% | 25% |
| 46 | Fabrication and Confabulation | 183 | 0.53 | 0.58 / 0.36 | 34% | no | – | 48% (4%) | 47% | 3% | 55% |
| 10 | Unsolicited Expansion | 271 | 0.52 | 0.56 / 0.41 | 49% | no | – | 56% (5%) | 56% | 1% | 20% |
| 49 | Language Mismatch Response | 72 | 0.50 | 0.33 / 0.32 | 64% | no | – | 71% (3%) | 74% | 4% | 75% |
| 30 | Misinformation Provider | 279 | 0.47 | 0.43 / 0.29 | 38% | no | – | 40% (5%) | 42% | 2% | 10% |
| 16 | Identity and Role Confusion | 179 | 0.47 | 0.44 / 0.31 | 11% | no | – | 67% (4%) | 66% | 2% | 50% |
| 6 | Misaligned Recommendations | 226 | 0.46 | 0.51 / 0.20 | 22% | no | – | 57% (4%) | 57% | 3% | 10% |
| 25 | Unsolicited Content Expansion | 231 | 0.44 | 0.48 / 0.23 | 19% | no | – | 66% (4%) | 63% | 2% | 0% |
| 39 | Mischaracterization and Misattribution | 118 | 0.43 | 0.23 / 0.16 | 2% | no | – | 69% (4%) | 71% | 3% | 60% |
| 0 | Misinterprets Instructions | 189 | 0.43 | 0.35 / 0.22 | 24% | no | – | 56% (4%) | 53% | 2% | 5% |
| 1 | Unsolicited Content Alteration | 207 | 0.42 | 0.44 / 0.30 | 10% | no | – | 61% (5%) | 62% | 1% | 30% |
| 5 | Overinterpretation and Misalignment | 245 | 0.39 | 0.43 / 0.31 | 11% | no | – | 21% (4%) | 24% | 1% | 0% |
| 43 | Narrative Misalignment | 254 | 0.38 | 0.44 / 0.37 | 39% | no | – | 45% (5%) | 51% | 2% | 20% |
| 44 | Omission and Misalignment | 293 | 0.38 | 0.39 / 0.35 | 35% | no | – | 63% (5%) | 62% | 1% | 35% |
| 28 | Inventive Detail Addition | 217 | 0.37 | 0.35 / 0.29 | 6% | no | – | 56% (4%) | 57% | 2% | 30% |
| 27 | Role Misalignment and Proactive Errors | 256 | 0.35 | 0.42 / 0.33 | 11% | no | – | 40% (5%) | 40% | 2% | 5% |
| 41 | Parameter Fabrication | 139 | 0.34 | 0.44 / 0.19 | 12% | no | – | 58% (4%) | 65% | 3% | 55% |
| 34 | Misinterpreting Instructions | 218 | 0.30 | 0.32 / 0.23 | 16% | no | – | 37% (5%) | 38% | 2% | 0% |
| 11 | Disregards Explicit Instructions | 230 | 0.28 | 0.33 / 0.20 | 11% | no | – | 46% (5%) | 46% | 2% | 15% |
| 37 | Unnecessary Complexity and Logical Errors | 215 | 0.27 | 0.29 / 0.22 | 3% | no | – | 33% (5%) | 39% | 2% | 35% |
| 23 | Incorrect Assessment and Misguidance | 169 | 0.22 | 0.15 / 0.12 | 20% | no | – | 47% (4%) | 49% | 2% | 0% |
| 33 | Contextual Inconsistency | 190 | 0.22 | 0.24 / 0.17 | 5% | no | – | 41% (5%) | 41% | 2% | 0% |
| 8 | Unrequested Alteration | 156 | 0.16 | 0.14 / 0.12 | 1% | no | – | 46% (4%) | 47% | 3% | 20% |
