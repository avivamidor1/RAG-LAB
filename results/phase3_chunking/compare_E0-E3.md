# Retrieval comparison (reference: `E0-phase2-rrf-simple`, 28 questions with evidence, k=5)

| run | hit@1 | hit@5 | hit@20 | MRR@10 | better / worse rank | entered / left top-5 | tokens in top 5 | front-page slots |
|---|---|---|---|---|---|---|---|---|
| E0-phase2-rrf-simple | 46% | 64% | 71% | 0.53 | 0 / 0 | 0 / 0 | 2028 | 31 |
| E1-windows-headers | 43% | 71% | 86% | 0.51 | 9 / 5 | 4 / 2 | 2111 | 23 |
| E2a-sections-rows | 61% | 79% | 86% | 0.67 | 10 / 3 | 4 / 0 | 1493 | 9 |
| E2b-sections-suppliers | 54% | 75% | 86% | 0.61 | 10 / 3 | 3 / 0 | 1657 | 9 |
| E3a-wiki-clean | 57% | 75% | 86% | 0.65 | 10 / 4 | 4 / 1 | 1365 | 9 |
| E3-wiki-clean-reddit-comments | 61% | 71% | 86% | 0.67 | 9 / 4 | 4 / 2 | 1142 | 9 |

### First evidence rank per question (^ entered top-5, v left top-5, vs reference)

| id | type | E0-phase2-rrf-simple | E1-windows-headers | E2a-sections-rows | E2b-sections-suppliers | E3a-wiki-clean | E3-wiki-clean-reddit-comments |
|---|---|---|---|---|---|---|---|
| q01 | rule_lookup | 2 | **10 v** | 1 | 1 | 1 | 1 |
| q02 | rule_lookup | 1 | **12 v** | 1 | 1 | 1 | 2 |
| q03 | version_comparison | 1 | 1 | 1 | 1 | 1 | 1 |
| q04 | equipment_table | 4 | 1 | 1 | 1 | 1 | 1 |
| q05 | equipment_table | 1 | 1 | 1 | 1 | 1 | 1 |
| q06 | player_fact | 1 | 1 | 1 | 1 | 1 | 1 |
| q07 | tournament_history | 1 | 1 | 1 | 1 | 1 | 1 |
| q09 | community_opinion | >20 | >20 | >20 | >20 | >20 | >20 |
| q10 | partial_answer | >20 | >20 | >20 | >20 | >20 | >20 |
| q11 | version_diff | >20 | **1 ^** | 6 | 7 | 6 | 6 |
| q12 | version_diff | >20 | 9 | 8 | 9 | 8 | 8 |
| q13 | paraphrase | >20 | >20 | >20 | >20 | >20 | >20 |
| q14 | rule_lookup | 18 | **5 ^** | **4 ^** | **3 ^** | **3 ^** | **3 ^** |
| q15 | rule_lookup | >20 | **5 ^** | **1 ^** | **1 ^** | **1 ^** | **1 ^** |
| q16 | larc_temporal | >20 | 13 | **1 ^** | **4 ^** | **1 ^** | **1 ^** |
| q17 | larc_temporal | 15 | **4 ^** | **1 ^** | 12 | **2 ^** | **1 ^** |
| q18 | larc_temporal | 4 | 3 | 1 | 1 | 1 | 1 |
| q19 | community_advice | 1 | 5 | 5 | 5 | 5 | 1 |
| q20 | community_advice | 1 | 1 | 1 | 1 | 1 | 1 |
| q21 | community_advice | 2 | 1 | 1 | 1 | 1 | **17 v** |
| q22 | community_advice | 1 | 4 | 4 | 4 | 4 | 1 |
| q23 | community_fact | 1 | 2 | 2 | 2 | 2 | 2 |
| q24 | community_fact | 1 | 1 | 1 | 1 | 1 | 1 |
| q25 | player_fact | 1 | 1 | 1 | 1 | 1 | 1 |
| q26 | player_fact | 1 | 1 | 1 | 1 | 1 | 1 |
| q27 | player_fact | 1 | 1 | 1 | 1 | 1 | 1 |
| q28 | multi_document | 4 | 4 | 4 | 4 | **7 v** | **7 v** |
| q29 | false_premise | >20 | >20 | >20 | >20 | >20 | >20 |
