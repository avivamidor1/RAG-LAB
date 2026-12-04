# Retrieval comparison (reference: `test-P4`, 40 questions with evidence, k=5)

| run | hit@1 | hit@5 | hit@20 | MRR@10 | better / worse rank | p | entered / left top-5 | tokens in top 5 | front-page slots |
|---|---|---|---|---|---|---|---|---|---|
| test-P4 | 50% | 75% | 88% | 0.60 | 0 / 0 | p=1.00 | 0 / 0 | 1771 | 4 |
| test-P7 | 50% | 75% | 88% | 0.60 | 0 / 0 | p=1.00 | 0 / 0 | 1771 | 4 |

### Answers (judge prompt v2; reference `test-P4`)

| run | graded file | answer score | grounded score | up / down | p | grounded up / down | p |
|---|---|---|---|---|---|---|---|
| test-P4 | answers_run1.jsonl | 82% | 82% | 0 / 0 | p=1.00 | 0 / 0 | p=1.00 |
| test-P7 | answers_run1.jsonl | 82% | 82% | 1 / 1 | p=1.00 | 1 / 1 | p=1.00 |

### First evidence rank per question (^ entered top-5, v left top-5, vs reference)

| id | type | test-P4 | test-P7 |
|---|---|---|---|
| t01 | rule_lookup | 1 | 1 |
| t02 | version_diff | 1 | 1 |
| t03 | paraphrase | 1 | 1 |
| t04 | rule_lookup | 1 | 1 |
| t05 | rule_lookup | 16 | 16 |
| t06 | rule_lookup | 2 | 2 |
| t07 | rule_lookup | 7 | 7 |
| t08 | rule_lookup | 4 | 4 |
| t09 | rule_lookup | >20 | >20 |
| t10 | multi_document | 10 | 10 |
| t11 | equipment_table | 1 | 1 |
| t12 | equipment_table | 1 | 1 |
| t13 | version_diff | >20 | >20 |
| t14 | equipment_table | >20 | >20 |
| t15 | paraphrase | 11 | 11 |
| t16 | equipment_table | >20 | >20 |
| t18 | player_fact | 1 | 1 |
| t19 | history | 1 | 1 |
| t20 | tournament_history | 5 | 5 |
| t21 | tournament_history | 2 | 2 |
| t22 | tournament_history | 1 | 1 |
| t23 | tournament_history | 1 | 1 |
| t24 | tournament_history | 1 | 1 |
| t25 | tournament_fact | 1 | 1 |
| t26 | partial_answer | 1 | 1 |
| t27 | multi_document | 1 | 1 |
| t28 | false_premise | 2 | 2 |
| t30 | community_advice | 1 | 1 |
| t31 | community_fact | 9 | 9 |
| t32 | community_advice | >20 | >20 |
| t33 | partial_answer | 2 | 2 |
| t34 | community_fact | 1 | 1 |
| t35 | community_fact | 3 | 3 |
| t36 | community_advice | 3 | 3 |
| t37 | false_premise | 1 | 1 |
| t38 | partial_answer | 1 | 1 |
| t39 | community_advice | 1 | 1 |
| t40 | community_advice | 1 | 1 |
| t41 | community_advice | 3 | 3 |
| t42 | community_advice | 3 | 3 |
