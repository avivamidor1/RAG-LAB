# phase2_hybrid — test-P2

Index: `/Users/avivamidor/Desktop/projects/rag-lab/data/indexes/phase2_hybrid` (71,222 chunks, corpus `e0ca796ae73b`) · questions: `questions_test.jsonl` (42) · git `ba6ca48+dirty`

## Retrieval (40 questions with locatable evidence; 2 excluded: t17, t29)

| metric | @1 | @3 | @5 | @10 | @20 |
|---|---|---|---|---|---|
| evidence hit rate | 48% | 57% | 72% | 80% | 90% |
| evidence recall | 44% | 57% | 69% | 78% | 86% |
| doc hit rate | 68% | 80% | 85% | 88% | 92% |
| doc recall | 46% | 69% | 78% | 85% | 92% |

- MRR@10 (evidence): **0.57**
- Reddit share of top-5 chunks: **40%**
- Tokens the generator reads in the top 5 (mean per question): **2128**
- Front-page chunks (rulebook/LARC cover, preamble) in the top 5: **17** of 210 slots
- Multi-document questions, evidence recall@5: t02 100%, t10 0%, t13 0%, t27 100%

### Evidence hit rate by question type

| type | n | @1 | @5 | @20 | first evidence rank per question |
|---|---|---|---|---|---|
| community_advice | 7 | 57% | 71% | 86% | t30:1, t32:>20, t36:4, t39:1, t40:1, t41:1, t42:18 |
| community_fact | 3 | 33% | 67% | 100% | t31:1, t34:6, t35:2 |
| equipment_table | 4 | 50% | 75% | 100% | t11:1, t12:1, t14:6, t16:2 |
| false_premise | 2 | 100% | 100% | 100% | t28:1, t37:1 |
| history | 1 | 100% | 100% | 100% | t19:1 |
| multi_document | 2 | 50% | 50% | 100% | t10:14, t27:1 |
| paraphrase | 2 | 0% | 50% | 50% | t03:5, t15:>20 |
| partial_answer | 3 | 67% | 67% | 67% | t26:1, t33:>20, t38:1 |
| player_fact | 1 | 100% | 100% | 100% | t18:1 |
| rule_lookup | 7 | 43% | 86% | 100% | t01:1, t04:4, t05:2, t06:1, t07:1, t08:4, t09:10 |
| tournament_fact | 1 | 100% | 100% | 100% | t25:1 |
| tournament_history | 5 | 20% | 60% | 80% | t20:2, t21:5, t22:>20, t23:16, t24:1 |
| version_diff | 2 | 0% | 50% | 100% | t02:4, t13:15 |

## Generation (1 run(s) x 42 questions)

- Answer score (correct=1, partial=0.5): **75%** (per run: 75%)
- Grounded answer score (points only for answers the judge found fully faithful to the sources; right-from-memory counts 0): **74%**
- correctness: correct 67%, wrong 17%, partial 17%
- faithfulness: faithful 98%, partially_faithful 2%
- citations: accurate 86%, none 14%
- Rule overrides of the LLM judge: 5 (t08, t15, t22, t23, t34)
- Cost: $0.353 total (generation + judge). Generation latency p50 1.3s, max 6.8s

### Answer score by question type

| type | answers | score |
|---|---|---|
| community_advice | 7 | 71% |
| community_fact | 3 | 50% |
| equipment_table | 4 | 88% |
| false_premise | 2 | 100% |
| history | 1 | 100% |
| multi_document | 2 | 75% |
| paraphrase | 2 | 50% |
| partial_answer | 3 | 83% |
| player_fact | 1 | 100% |
| rule_lookup | 7 | 86% |
| tournament_fact | 1 | 100% |
| tournament_history | 5 | 50% |
| unanswerable | 2 | 100% |
| version_diff | 2 | 50% |

### Retrieval vs generation (answers to questions with evidence, all runs)

| | answer correct | answer not correct |
|---|---|---|
| evidence in top-5 | 25 | 4 (generation problem) |
| evidence not in top-5 | 1 (correct anyway: check faithfulness) | 10 (retrieval problem) |

### Per question (correctness in each run)

| id | type | run 1 |
|---|---|---|
| t01 | rule_lookup | correct |
| t02 | version_diff | correct |
| t03 | paraphrase | correct |
| t04 | rule_lookup | correct |
| t05 | rule_lookup | correct |
| t06 | rule_lookup | correct |
| t07 | rule_lookup | correct |
| t08 | rule_lookup | wrong |
| t09 | rule_lookup | correct |
| t10 | multi_document | partial |
| t11 | equipment_table | correct |
| t12 | equipment_table | correct |
| t13 | version_diff | wrong |
| t14 | equipment_table | partial |
| t15 | paraphrase | wrong |
| t16 | equipment_table | correct |
| t17 | unanswerable | correct |
| t18 | player_fact | correct |
| t19 | history | correct |
| t20 | tournament_history | partial |
| t21 | tournament_history | correct |
| t22 | tournament_history | wrong |
| t23 | tournament_history | wrong |
| t24 | tournament_history | correct |
| t25 | tournament_fact | correct |
| t26 | partial_answer | correct |
| t27 | multi_document | correct |
| t28 | false_premise | correct |
| t29 | unanswerable | correct |
| t30 | community_advice | correct |
| t31 | community_fact | correct |
| t32 | community_advice | partial |
| t33 | partial_answer | partial |
| t34 | community_fact | wrong |
| t35 | community_fact | partial |
| t36 | community_advice | correct |
| t37 | false_premise | correct |
| t38 | partial_answer | correct |
| t39 | community_advice | correct |
| t40 | community_advice | partial |
| t41 | community_advice | correct |
| t42 | community_advice | wrong |
