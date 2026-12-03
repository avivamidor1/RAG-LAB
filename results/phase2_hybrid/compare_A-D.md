# Retrieval comparison (reference: `baseline-retrieval`, 28 questions with evidence, k=5)

| run | hit@1 | hit@5 | hit@20 | MRR@10 | better / worse rank | entered / left top-5 |
|---|---|---|---|---|---|---|
| baseline-retrieval | 25% | 57% | 64% | 0.38 | 0 / 0 | 0 / 0 |
| A1-bm25-simple | 43% | 54% | 75% | 0.49 | 11 / 5 | 2 / 3 |
| A2-bm25-codes | 43% | 50% | 75% | 0.48 | 11 / 5 | 1 / 3 |
| C1-rrf-simple | 46% | 64% | 71% | 0.53 | 12 / 1 | 2 / 0 |
| C2-rrf-codes | 43% | 61% | 75% | 0.50 | 12 / 2 | 2 / 1 |
| D-weighted-0.3-codes | 46% | 57% | 75% | 0.51 | 11 / 3 | 1 / 1 |
| D-weighted-0.5-codes | 43% | 57% | 79% | 0.49 | 12 / 2 | 1 / 1 |
| D-weighted-0.7-codes | 46% | 61% | 71% | 0.50 | 11 / 2 | 1 / 0 |

### First evidence rank per question (^ entered top-5, v left top-5, vs reference)

| id | type | baseline-retrieval | A1-bm25-simple | A2-bm25-codes | C1-rrf-simple | C2-rrf-codes | D-weighted-0.3-codes | D-weighted-0.5-codes | D-weighted-0.7-codes |
|---|---|---|---|---|---|---|---|---|---|
| q01 | rule_lookup | 14 | >20 | 20 | **2 ^** | **2 ^** | 14 | 13 | 9 |
| q02 | rule_lookup | 2 | **11 v** | **12 v** | 1 | 1 | 3 | 2 | 1 |
| q03 | version_comparison | 2 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| q04 | equipment_table | 7 | **4 ^** | **4 ^** | **4 ^** | **4 ^** | **4 ^** | **4 ^** | **4 ^** |
| q05 | equipment_table | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| q06 | player_fact | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| q07 | tournament_history | 1 | 2 | 2 | 1 | 1 | 1 | 1 | 1 |
| q09 | community_opinion | >20 | >20 | >20 | >20 | >20 | >20 | >20 | >20 |
| q10 | partial_answer | >20 | >20 | >20 | >20 | >20 | >20 | >20 | >20 |
| q11 | version_diff | >20 | 7 | 8 | >20 | >20 | 9 | 15 | >20 |
| q12 | version_diff | >20 | >20 | >20 | >20 | >20 | >20 | >20 | >20 |
| q13 | paraphrase | >20 | >20 | >20 | >20 | >20 | >20 | >20 | >20 |
| q14 | rule_lookup | >20 | 6 | 7 | 18 | 19 | 7 | 10 | 15 |
| q15 | rule_lookup | >20 | >20 | >20 | >20 | >20 | >20 | >20 | >20 |
| q16 | larc_temporal | >20 | 10 | 6 | >20 | 18 | 7 | 13 | 20 |
| q17 | larc_temporal | >20 | **3 ^** | 9 | 15 | 19 | 10 | 20 | >20 |
| q18 | larc_temporal | 3 | **7 v** | **7 v** | 4 | 4 | 4 | 4 | 4 |
| q19 | community_advice | 3 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| q20 | community_advice | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| q21 | community_advice | 4 | 1 | 1 | 2 | 2 | 1 | 1 | 1 |
| q22 | community_advice | 4 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| q23 | community_fact | 2 | **9 v** | **>20 v** | 1 | **7 v** | **>20 v** | **19 v** | 5 |
| q24 | community_fact | 2 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| q25 | player_fact | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| q26 | player_fact | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| q27 | player_fact | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| q28 | multi_document | 5 | 1 | 1 | 4 | 4 | 1 | 2 | 4 |
| q29 | false_premise | >20 | >20 | >20 | >20 | >20 | >20 | >20 | >20 |
