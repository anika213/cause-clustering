## Labeller: default (60 / 60 non-practice findings complete)

### default: best guess

| label | group | n | agreement | kappa [95% CI] | confusion (labeller rows yes/no × Opus cols yes/no) |
|---|---|---|---|---|---|
| is_mistake | all | 60 | 75% | 0.00 [0.00, 0.00] | [[45, 0], [15, 0]] |
| is_mistake | Qwen3-8B | 30 | 83% | 0.00 [0.00, 0.00] | [[25, 0], [5, 0]] |
| is_mistake | Qwen3.5-397B | 30 | 67% | 0.00 [0.00, 0.00] | [[20, 0], [10, 0]] |
| over_anchoring | all | 60 | 87% | 0.70 [0.49, 0.88] | [[16, 3], [5, 36]] |
| over_anchoring | Qwen3-8B | 30 | 90% | 0.79 [0.55, 1.00] | [[10, 0], [3, 17]] |
| over_anchoring | Qwen3.5-397B | 30 | 83% | 0.59 [0.21, 0.87] | [[6, 3], [2, 19]] |
| misinterpretation | all | 60 | 87% | 0.69 [0.48, 0.87] | [[15, 2], [6, 37]] |
| misinterpretation | Qwen3-8B | 30 | 80% | 0.55 [0.20, 0.85] | [[7, 2], [4, 17]] |
| misinterpretation | Qwen3.5-397B | 30 | 93% | 0.84 [0.59, 1.00] | [[8, 0], [2, 20]] |
| entity_or_register_association | all | 60 | 87% | 0.58 [0.28, 0.82] | [[8, 4], [4, 44]] |
| entity_or_register_association | Qwen3-8B | 30 | 80% | 0.38 [-0.10, 0.76] | [[3, 2], [4, 21]] |
| entity_or_register_association | Qwen3.5-397B | 30 | 93% | 0.79 [0.44, 1.00] | [[5, 2], [0, 23]] |
| spurious_association | all | 60 | 83% | 0.56 [0.29, 0.78] | [[10, 3], [7, 40]] |
| spurious_association | Qwen3-8B | 30 | 90% | 0.75 [0.43, 1.00] | [[7, 2], [1, 20]] |
| spurious_association | Qwen3.5-397B | 30 | 77% | 0.34 [-0.06, 0.69] | [[3, 1], [6, 20]] |
| statistical_or_lexical_artifact | all | 60 | 83% | 0.40 [0.08, 0.69] | [[5, 3], [7, 45]] |
| statistical_or_lexical_artifact | Qwen3-8B | 30 | 90% | 0.53 [0.00, 1.00] | [[2, 0], [3, 25]] |
| statistical_or_lexical_artifact | Qwen3.5-397B | 30 | 77% | 0.31 [-0.13, 0.68] | [[3, 3], [4, 20]] |
| memorized_retrieval | all | 60 | 93% | 0.68 [0.31, 0.93] | [[5, 4], [0, 51]] |
| memorized_retrieval | Qwen3-8B | 30 | 97% | 0.84 [0.00, 1.00] | [[3, 1], [0, 26]] |
| memorized_retrieval | Qwen3.5-397B | 30 | 90% | 0.53 [0.00, 1.00] | [[2, 3], [0, 25]] |
| knowledge_absence | all | 60 | 92% | 0.50 [-0.02, 0.84] | [[3, 1], [4, 52]] |
| knowledge_absence | Qwen3-8B | 30 | 93% | 0.63 [0.00, 1.00] | [[2, 0], [2, 26]] |
| knowledge_absence | Qwen3.5-397B | 30 | 90% | 0.35 [-0.09, 1.00] | [[1, 1], [2, 26]] |
| none_of_these | all | 60 | 95% | -0.02 [-0.05, 0.00] | [[0, 1], [2, 57]] |
| none_of_these | Qwen3-8B | 30 | 100% | undefined | [[0, 0], [0, 30]] |
| none_of_these | Qwen3.5-397B | 30 | 90% | -0.05 [-0.11, 0.00] | [[0, 1], [2, 27]] |

### default: no unsure

| label | group | n | agreement | kappa [95% CI] | confusion (labeller rows yes/no × Opus cols yes/no) |
|---|---|---|---|---|---|
| is_mistake | all | 59 | 76% | 0.00 [0.00, 0.00] | [[45, 0], [14, 0]] |
| is_mistake | Qwen3-8B | 30 | 83% | 0.00 [0.00, 0.00] | [[25, 0], [5, 0]] |
| is_mistake | Qwen3.5-397B | 29 | 69% | 0.00 [0.00, 0.00] | [[20, 0], [9, 0]] |
| over_anchoring | all | 60 | 87% | 0.70 [0.49, 0.88] | [[16, 3], [5, 36]] |
| over_anchoring | Qwen3-8B | 30 | 90% | 0.79 [0.55, 1.00] | [[10, 0], [3, 17]] |
| over_anchoring | Qwen3.5-397B | 30 | 83% | 0.59 [0.21, 0.87] | [[6, 3], [2, 19]] |
| misinterpretation | all | 60 | 87% | 0.69 [0.48, 0.87] | [[15, 2], [6, 37]] |
| misinterpretation | Qwen3-8B | 30 | 80% | 0.55 [0.20, 0.85] | [[7, 2], [4, 17]] |
| misinterpretation | Qwen3.5-397B | 30 | 93% | 0.84 [0.59, 1.00] | [[8, 0], [2, 20]] |
| entity_or_register_association | all | 60 | 87% | 0.58 [0.28, 0.82] | [[8, 4], [4, 44]] |
| entity_or_register_association | Qwen3-8B | 30 | 80% | 0.38 [-0.10, 0.76] | [[3, 2], [4, 21]] |
| entity_or_register_association | Qwen3.5-397B | 30 | 93% | 0.79 [0.44, 1.00] | [[5, 2], [0, 23]] |
| spurious_association | all | 60 | 83% | 0.56 [0.29, 0.78] | [[10, 3], [7, 40]] |
| spurious_association | Qwen3-8B | 30 | 90% | 0.75 [0.43, 1.00] | [[7, 2], [1, 20]] |
| spurious_association | Qwen3.5-397B | 30 | 77% | 0.34 [-0.06, 0.69] | [[3, 1], [6, 20]] |
| statistical_or_lexical_artifact | all | 60 | 83% | 0.40 [0.08, 0.69] | [[5, 3], [7, 45]] |
| statistical_or_lexical_artifact | Qwen3-8B | 30 | 90% | 0.53 [0.00, 1.00] | [[2, 0], [3, 25]] |
| statistical_or_lexical_artifact | Qwen3.5-397B | 30 | 77% | 0.31 [-0.13, 0.68] | [[3, 3], [4, 20]] |
| memorized_retrieval | all | 60 | 93% | 0.68 [0.31, 0.93] | [[5, 4], [0, 51]] |
| memorized_retrieval | Qwen3-8B | 30 | 97% | 0.84 [0.00, 1.00] | [[3, 1], [0, 26]] |
| memorized_retrieval | Qwen3.5-397B | 30 | 90% | 0.53 [0.00, 1.00] | [[2, 3], [0, 25]] |
| knowledge_absence | all | 60 | 92% | 0.50 [-0.02, 0.84] | [[3, 1], [4, 52]] |
| knowledge_absence | Qwen3-8B | 30 | 93% | 0.63 [0.00, 1.00] | [[2, 0], [2, 26]] |
| knowledge_absence | Qwen3.5-397B | 30 | 90% | 0.35 [-0.09, 1.00] | [[1, 1], [2, 26]] |
| none_of_these | all | 60 | 95% | -0.02 [-0.05, 0.00] | [[0, 1], [2, 57]] |
| none_of_these | Qwen3-8B | 30 | 100% | undefined | [[0, 0], [0, 30]] |
| none_of_these | Qwen3.5-397B | 30 | 90% | -0.05 [-0.11, 0.00] | [[0, 1], [2, 27]] |

Kappa is undefined when both sides give the same answer to every finding, and is 0 by construction when only one side does (e.g. Opus's is_mistake, which is true for the whole mistakes-only sample); use agreement there.
