# phase1_baseline — test-P1

Index: `/Users/avivamidor/Desktop/projects/rag-lab/data/indexes/phase1_baseline` (71,222 chunks, corpus `e0ca796ae73b`) · questions: `questions_test.jsonl` (42) · git `ba6ca48+dirty`

## Retrieval (40 questions with locatable evidence; 2 excluded: t17, t29)

| metric | @1 | @3 | @5 | @10 | @20 |
|---|---|---|---|---|---|
| evidence hit rate | 55% | 62% | 68% | 78% | 80% |
| evidence recall | 50% | 55% | 61% | 72% | 74% |
| doc hit rate | 62% | 80% | 82% | 90% | 92% |
| doc recall | 45% | 65% | 74% | 87% | 92% |

- MRR@10 (evidence): **0.60**
- Reddit share of top-5 chunks: **44%**
- Tokens the generator reads in the top 5 (mean per question): **2007**
- Front-page chunks (rulebook/LARC cover, preamble) in the top 5: **13** of 210 slots
- Multi-document questions, evidence recall@5: t02 0%, t10 50%, t13 0%, t27 100%

### Evidence hit rate by question type

| type | n | @1 | @5 | @20 | first evidence rank per question |
|---|---|---|---|---|---|
| community_advice | 7 | 57% | 71% | 86% | t30:1, t32:>20, t36:3, t39:1, t40:1, t41:1, t42:9 |
| community_fact | 3 | 0% | 33% | 67% | t31:4, t34:>20, t35:15 |
| equipment_table | 4 | 50% | 50% | 75% | t11:1, t12:1, t14:>20, t16:7 |
| false_premise | 2 | 50% | 50% | 100% | t28:1, t37:6 |
| history | 1 | 100% | 100% | 100% | t19:1 |
| multi_document | 2 | 50% | 100% | 100% | t10:3, t27:1 |
| paraphrase | 2 | 50% | 50% | 50% | t03:1, t15:>20 |
| partial_answer | 3 | 67% | 67% | 67% | t26:1, t33:>20, t38:1 |
| player_fact | 1 | 100% | 100% | 100% | t18:1 |
| rule_lookup | 7 | 57% | 71% | 86% | t01:1, t04:>20, t05:9, t06:1, t07:1, t08:1, t09:4 |
| tournament_fact | 1 | 100% | 100% | 100% | t25:1 |
| tournament_history | 5 | 80% | 100% | 100% | t20:2, t21:1, t22:1, t23:1, t24:1 |
| version_diff | 2 | 0% | 0% | 0% | t02:>20, t13:>20 |

## Generation (1 run(s) x 42 questions)

- Answer score (correct=1, partial=0.5): **68%** (per run: 68%)
- Grounded answer score (points only for answers the judge found fully faithful to the sources; right-from-memory counts 0): **67%**
- correctness: correct 57%, wrong 21%, partial 21%
- faithfulness: faithful 90%, partially_faithful 10%
- citations: accurate 81%, none 12%, partially_accurate 7%
- Rule overrides of the LLM judge: 2 (t02, t16)
- Cost: $0.345 total (generation + judge). Generation latency p50 1.4s, max 5.2s

### Answer score by question type

| type | answers | score |
|---|---|---|
| community_advice | 7 | 79% |
| community_fact | 3 | 33% |
| equipment_table | 4 | 50% |
| false_premise | 2 | 50% |
| history | 1 | 100% |
| multi_document | 2 | 75% |
| paraphrase | 2 | 75% |
| partial_answer | 3 | 50% |
| player_fact | 1 | 100% |
| rule_lookup | 7 | 71% |
| tournament_fact | 1 | 100% |
| tournament_history | 5 | 90% |
| unanswerable | 2 | 100% |
| version_diff | 2 | 0% |

### Retrieval vs generation (answers to questions with evidence, all runs)

| | answer correct | answer not correct |
|---|---|---|
| evidence in top-5 | 22 | 5 (generation problem) |
| evidence not in top-5 | 0 (correct anyway: check faithfulness) | 13 (retrieval problem) |

### Per question (correctness in each run)

| id | type | run 1 |
|---|---|---|
| t01 | rule_lookup | correct |
| t02 | version_diff | wrong |
| t03 | paraphrase | correct |
| t04 | rule_lookup | wrong |
| t05 | rule_lookup | wrong |
| t06 | rule_lookup | correct |
| t07 | rule_lookup | correct |
| t08 | rule_lookup | correct |
| t09 | rule_lookup | correct |
| t10 | multi_document | partial |
| t11 | equipment_table | partial |
| t12 | equipment_table | correct |
| t13 | version_diff | wrong |
| t14 | equipment_table | partial |
| t15 | paraphrase | partial |
| t16 | equipment_table | wrong |
| t17 | unanswerable | correct |
| t18 | player_fact | correct |
| t19 | history | correct |
| t20 | tournament_history | partial |
| t21 | tournament_history | correct |
| t22 | tournament_history | correct |
| t23 | tournament_history | correct |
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
| t35 | community_fact | wrong |
| t36 | community_advice | correct |
| t37 | false_premise | wrong |
| t38 | partial_answer | wrong |
| t39 | community_advice | correct |
| t40 | community_advice | partial |
| t41 | community_advice | correct |
| t42 | community_advice | partial |
