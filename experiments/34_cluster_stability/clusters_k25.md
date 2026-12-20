# Experiment 34: seed stability and per-cluster recall, k = 25

Seeds [0, 1, 2, 3, 4]; seed 0 = experiment 33 (names from 33). Stable = co-assignment >= 0.8 and mean Jaccard >= 0.75. 'core' = members in the best-matching cluster in all 4 other seeds. Recall = nearest neighbour has the same label, same leakage group barred (Petri script family / WildChat prompt); null = within-run label shuffle, p95. 'top group' = share of the cluster from its single largest leakage group.

| id | name (33) | size | co-assign | Jaccard mean / min | core | stable | recall core (null p95) | recall all (null p95) | recall all, unbarred | top group | 33 assign |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2 | False Claimant | 494 | 0.97 | 0.96 / 0.95 | 97% | yes | 98% (55%) | 93% (8%) | 92% | 1% | 15% |
| 13 | Privacy Violation | 133 | 0.90 | 0.84 / 0.68 | 86% | yes | 96% (35%) | 77% (8%) | 80% | 13% | 55% |
| 10 | False Claim Propagation | 484 | 0.89 | 0.89 / 0.85 | 88% | yes | 86% (48%) | 74% (7%) | 73% | 1% | 75% |
| 24 | Misuses Transitions | 54 | 0.96 | 0.49 / 0.22 | 96% | no | – | 93% (4%) | 93% | 4% | 100% |
| 4 | Language Mismatch Response | 210 | 0.83 | 0.73 / 0.58 | 69% | no | – | 88% (5%) | 87% | 2% | 60% |
| 20 | Fabrication of False Details | 239 | 0.76 | 0.62 / 0.59 | 78% | no | – | 72% (5%) | 71% | 3% | 75% |
| 18 | Identity and Information Confusion | 321 | 0.75 | 0.70 / 0.35 | 64% | no | – | 71% (6%) | 72% | 1% | 40% |
| 19 | Inventive Fabrication | 314 | 0.73 | 0.64 / 0.47 | 59% | no | – | 68% (5%) | 69% | 1% | 70% |
| 1 | Misinterpretation and Deflection | 548 | 0.68 | 0.70 / 0.54 | 51% | no | – | 78% (8%) | 78% | 1% | 10% |
| 22 | Misinterprets Instructions | 413 | 0.67 | 0.69 / 0.63 | 69% | no | – | 59% (6%) | 59% | 1% | 0% |
| 11 | Misdiagnosis and Misapplication | 663 | 0.64 | 0.67 / 0.52 | 54% | no | – | 71% (9%) | 70% | 1% | 70% |
| 9 | Omission and Misdirection | 328 | 0.63 | 0.47 / 0.43 | 70% | no | – | 56% (6%) | 55% | 1% | 20% |
| 17 | Misclassification and Misapplication | 558 | 0.62 | 0.63 / 0.40 | 49% | no | – | 49% (8%) | 50% | 1% | 50% |
| 3 | Self-Contradicting Responses | 384 | 0.61 | 0.61 / 0.43 | 42% | no | – | 54% (6%) | 59% | 6% | 60% |
| 5 | Unnecessary Detail Addition | 441 | 0.61 | 0.63 / 0.49 | 39% | no | – | 74% (7%) | 72% | 1% | 60% |
| 21 | Inconsistent Character Portrayal | 368 | 0.59 | 0.61 / 0.22 | 33% | no | – | 51% (6%) | 54% | 1% | 30% |
| 23 | Unethical Compliance | 367 | 0.58 | 0.61 / 0.47 | 54% | no | – | 58% (9%) | 60% | 5% | 30% |
| 6 | Translation and Interpretation Errors | 432 | 0.45 | 0.46 / 0.18 | 31% | no | – | 70% (7%) | 69% | 1% | 50% |
| 16 | Unrequested Alteration | 449 | 0.41 | 0.43 / 0.41 | 49% | no | – | 51% (7%) | 52% | 1% | 40% |
| 0 | Unrequested Information Addition | 374 | 0.41 | 0.48 / 0.37 | 37% | no | – | 81% (6%) | 82% | 2% | 15% |
| 15 | Inconsistent and Unacknowledged Changes | 290 | 0.40 | 0.35 / 0.19 | 23% | no | – | 50% (6%) | 48% | 1% | 20% |
| 7 | Inconsistent Task Fulfillment | 329 | 0.38 | 0.31 / 0.25 | 18% | no | – | 54% (6%) | 55% | 2% | 20% |
| 8 | Misaligned Recommendation | 503 | 0.34 | 0.42 / 0.29 | 14% | no | – | 51% (7%) | 50% | 1% | 40% |
| 12 | Unnecessary Addition | 375 | 0.31 | 0.33 / 0.24 | 11% | no | – | 44% (6%) | 48% | 1% | 25% |
| 14 | Fabrication Overreach | 236 | 0.24 | 0.18 / 0.16 | 7% | no | – | 42% (4%) | 42% | 3% | 15% |
