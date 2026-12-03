# Retrieval comparison (reference: `test-P1`, 40 questions with evidence, k=5)

| run | hit@1 | hit@5 | hit@20 | MRR@10 | better / worse rank | p | entered / left top-5 | tokens in top 5 | front-page slots |
|---|---|---|---|---|---|---|---|---|---|
| test-P1 | 55% | 68% | 80% | 0.60 | 0 / 0 | p=1.00 | 0 / 0 | 2007 | 13 |
| test-P2 | 48% | 72% | 90% | 0.57 | 10 / 9 | p=1.00 | 6 / 4 | 2128 | 17 |
| test-P3 | 50% | 68% | 82% | 0.58 | 9 / 11 | p=0.82 | 3 / 3 | 1583 | 2 |

### Answers (judge prompt v2; reference `test-P1`)

| run | graded file | answer score | grounded score | up / down | p | grounded up / down | p |
|---|---|---|---|---|---|---|---|
| test-P1 | answers_run1.jsonl | 68% | 67% | 0 / 0 | p=1.00 | 0 / 0 | p=1.00 |
| test-P2 | answers_run1.jsonl | 75% | 74% | 8 / 5 | p=0.58 | 9 / 6 | p=0.61 |
| test-P3 | answers_run1.jsonl | 76% | 74% | 8 / 4 | p=0.39 | 7 / 4 | p=0.55 |

### First evidence rank per question (^ entered top-5, v left top-5, vs reference)

| id | type | test-P1 | test-P2 | test-P3 |
|---|---|---|---|---|
| t01 | rule_lookup | 1 | 1 | 1 |
| t02 | version_diff | >20 | **4 ^** | **1 ^** |
| t03 | paraphrase | 1 | 5 | 2 |
| t04 | rule_lookup | >20 | **4 ^** | **1 ^** |
| t05 | rule_lookup | 9 | **2 ^** | 7 |
| t06 | rule_lookup | 1 | 1 | 1 |
| t07 | rule_lookup | 1 | 1 | 1 |
| t08 | rule_lookup | 1 | 4 | 1 |
| t09 | rule_lookup | 4 | **10 v** | **>20 v** |
| t10 | multi_document | 3 | **14 v** | **>20 v** |
| t11 | equipment_table | 1 | 1 | 1 |
| t12 | equipment_table | 1 | 1 | 1 |
| t13 | version_diff | >20 | 15 | >20 |
| t14 | equipment_table | >20 | 6 | >20 |
| t15 | paraphrase | >20 | >20 | 7 |
| t16 | equipment_table | 7 | **2 ^** | >20 |
| t18 | player_fact | 1 | 1 | 1 |
| t19 | history | 1 | 1 | 1 |
| t20 | tournament_history | 2 | 2 | 4 |
| t21 | tournament_history | 1 | 5 | 5 |
| t22 | tournament_history | 1 | **>20 v** | **>20 v** |
| t23 | tournament_history | 1 | **16 v** | 2 |
| t24 | tournament_history | 1 | 1 | 1 |
| t25 | tournament_fact | 1 | 1 | 1 |
| t26 | partial_answer | 1 | 1 | 1 |
| t27 | multi_document | 1 | 1 | 1 |
| t28 | false_premise | 1 | 1 | 1 |
| t30 | community_advice | 1 | 1 | 1 |
| t31 | community_fact | 4 | 1 | 1 |
| t32 | community_advice | >20 | >20 | >20 |
| t33 | partial_answer | >20 | >20 | 6 |
| t34 | community_fact | >20 | 6 | 14 |
| t35 | community_fact | 15 | **2 ^** | **2 ^** |
| t36 | community_advice | 3 | 4 | 2 |
| t37 | false_premise | 6 | **1 ^** | 11 |
| t38 | partial_answer | 1 | 1 | 1 |
| t39 | community_advice | 1 | 1 | 4 |
| t40 | community_advice | 1 | 1 | 1 |
| t41 | community_advice | 1 | 1 | 1 |
| t42 | community_advice | 9 | 18 | 17 |
