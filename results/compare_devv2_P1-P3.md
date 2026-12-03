# Retrieval comparison (reference: `v2-P1`, 88 questions with evidence, k=5)

| run | hit@1 | hit@5 | hit@20 | MRR@10 | better / worse rank | p | entered / left top-5 | tokens in top 5 | front-page slots |
|---|---|---|---|---|---|---|---|---|---|
| v2-P1 | 31% | 51% | 58% | 0.38 | 0 / 0 | p=1.00 | 0 / 0 | 1874 | 53 |
| v2-P2 | 42% | 59% | 77% | 0.49 | 38 / 5 | p<0.001 | 9 / 2 | 2047 | 57 |
| v2-P3 | 49% | 73% | 86% | 0.58 | 45 / 5 | p<0.001 | 20 / 1 | 1516 | 14 |

### First evidence rank per question (^ entered top-5, v left top-5, vs reference)

| id | type | v2-P1 | v2-P2 | v2-P3 |
|---|---|---|---|---|
| q01 | rule_lookup | 14 | **2 ^** | **1 ^** |
| q02 | rule_lookup | 2 | 1 | 1 |
| q03 | version_comparison | 2 | 1 | 1 |
| q04 | equipment_table | 7 | **4 ^** | **1 ^** |
| q05 | equipment_table | 1 | 1 | 1 |
| q06 | player_fact | 1 | 1 | 1 |
| q07 | tournament_history | 1 | 1 | 1 |
| q09 | community_opinion | >20 | >20 | >20 |
| q10 | partial_answer | >20 | >20 | >20 |
| q11 | version_diff | >20 | >20 | 6 |
| q12 | version_diff | >20 | >20 | 8 |
| q13 | paraphrase | >20 | >20 | >20 |
| q14 | rule_lookup | >20 | 18 | **4 ^** |
| q15 | rule_lookup | >20 | >20 | **1 ^** |
| q16 | larc_temporal | >20 | >20 | **1 ^** |
| q17 | larc_temporal | >20 | 15 | **1 ^** |
| q18 | larc_temporal | 3 | 4 | 1 |
| q19 | community_advice | 3 | 1 | 5 |
| q20 | community_advice | 1 | 1 | 1 |
| q21 | community_advice | 4 | 2 | 1 |
| q22 | community_advice | 4 | 1 | 4 |
| q23 | community_fact | 2 | 1 | 2 |
| q24 | community_fact | 2 | 1 | 1 |
| q25 | player_fact | 1 | 1 | 1 |
| q26 | player_fact | 1 | 1 | 1 |
| q27 | player_fact | 1 | 1 | 1 |
| q28 | multi_document | 5 | 4 | 4 |
| q29 | false_premise | >20 | >20 | >20 |
| n01 | paraphrase | >20 | 14 | 18 |
| n02 | rule_lookup | >20 | 8 | 14 |
| n03 | rule_lookup | 20 | >20 | 6 |
| n04 | rule_lookup | 1 | 1 | 1 |
| n05 | rule_lookup | 1 | 1 | 1 |
| n06 | version_diff | >20 | 19 | **4 ^** |
| n07 | rule_lookup | 1 | 1 | 1 |
| n08 | paraphrase | 2 | 1 | 1 |
| n09 | paraphrase | 19 | **4 ^** | >20 |
| n10 | version_diff | 1 | 1 | 1 |
| n11 | rule_lookup | 4 | 1 | 2 |
| n12 | rule_lookup | 1 | 5 | **8 v** |
| n13 | rule_lookup | 3 | 1 | 1 |
| n14 | paraphrase | >20 | >20 | **3 ^** |
| n15 | partial_answer | 4 | 2 | 1 |
| n16 | false_premise | >20 | 10 | 6 |
| n17 | version_diff | >20 | 8 | >20 |
| n18 | version_diff | >20 | >20 | **1 ^** |
| n19 | equipment_table | 6 | **2 ^** | **2 ^** |
| n20 | supplier_level | >20 | 7 | **4 ^** |
| n21 | version_diff | >20 | 10 | 13 |
| n22 | paraphrase | 1 | **8 v** | 3 |
| n23 | supplier_level | >20 | **5 ^** | >20 |
| n24 | equipment_table | >20 | >20 | **2 ^** |
| n25 | version_diff | >20 | >20 | >20 |
| n26 | supplier_level | >20 | >20 | **4 ^** |
| n27 | equipment_table | >20 | >20 | 17 |
| n28 | equipment_table | >20 | 13 | **1 ^** |
| n29 | partial_answer | 4 | **8 v** | 1 |
| n31 | tournament_history | 1 | 1 | 1 |
| n32 | rules | 3 | 3 | 2 |
| n33 | player_fact | 1 | 1 | 1 |
| n34 | paraphrase | 2 | 1 | 1 |
| n35 | tournament_history | 1 | 1 | 1 |
| n36 | tournament_history | 1 | 1 | 4 |
| n37 | tournament_history | 1 | 1 | 1 |
| n38 | false_premise | 1 | 1 | 1 |
| n39 | sport_variant | 1 | 1 | 1 |
| n40 | tournament_history | >20 | >20 | 8 |
| n41 | partial_answer | 1 | 1 | 1 |
| n42 | multi_document | 1 | 1 | 1 |
| n43 | tournament_history | >20 | >20 | >20 |
| n44 | tournament_format | 1 | 1 | 1 |
| n46 | community_fact | 1 | 1 | 1 |
| n47 | partial_answer | 8 | **1 ^** | **1 ^** |
| n48 | community_advice | >20 | **4 ^** | **3 ^** |
| n49 | community_opinion | >20 | >20 | >20 |
| n50 | community_fact | >20 | 7 | **5 ^** |
| n51 | community_advice | 1 | 1 | 1 |
| n52 | community_fact | 4 | 2 | 4 |
| n53 | community_fact | >20 | **4 ^** | **2 ^** |
| n54 | community_advice | >20 | **2 ^** | **1 ^** |
| n55 | community_advice | 3 | 1 | 2 |
| n56 | community_fact | >20 | 19 | 11 |
| n57 | community_advice | 1 | 1 | 1 |
| n58 | community_fact | >20 | 11 | **4 ^** |
| n59 | community_advice | >20 | 10 | 9 |
| n60 | paraphrase | 1 | 1 | 1 |
| n61 | false_premise | >20 | >20 | >20 |
| n62 | multi_document | >20 | >20 | >20 |
