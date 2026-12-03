# phase3_chunking — test-P3

Index: `/Users/avivamidor/Desktop/projects/rag-lab/data/indexes/phase3_chunking/hdr-rb_sections-larc_rows-rd_windows-wk_windows-t400` (80,341 chunks, corpus `e0ca796ae73b`) · questions: `questions_test.jsonl` (42) · git `ba6ca48+dirty`

## Retrieval (40 questions with locatable evidence; 2 excluded: t17, t29)

| metric | @1 | @3 | @5 | @10 | @20 |
|---|---|---|---|---|---|
| evidence hit rate | 50% | 60% | 68% | 75% | 82% |
| evidence recall | 45% | 55% | 63% | 70% | 76% |
| doc hit rate | 72% | 80% | 85% | 88% | 95% |
| doc recall | 48% | 68% | 79% | 85% | 94% |

- MRR@10 (evidence): **0.58**
- Reddit share of top-5 chunks: **35%**
- Tokens the generator reads in the top 5 (mean per question): **1583**
- Front-page chunks (rulebook/LARC cover, preamble) in the top 5: **2** of 210 slots
- Multi-document questions, evidence recall@5: t02 100%, t10 0%, t13 0%, t27 100%

### Evidence hit rate by question type

| type | n | @1 | @5 | @20 | first evidence rank per question |
|---|---|---|---|---|---|
| community_advice | 7 | 43% | 71% | 86% | t30:1, t32:>20, t36:2, t39:4, t40:1, t41:1, t42:17 |
| community_fact | 3 | 33% | 67% | 100% | t31:1, t34:14, t35:2 |
| equipment_table | 4 | 50% | 50% | 50% | t11:1, t12:1, t14:>20, t16:>20 |
| false_premise | 2 | 50% | 50% | 100% | t28:1, t37:11 |
| history | 1 | 100% | 100% | 100% | t19:1 |
| multi_document | 2 | 50% | 50% | 50% | t10:>20, t27:1 |
| paraphrase | 2 | 0% | 50% | 100% | t03:2, t15:7 |
| partial_answer | 3 | 67% | 67% | 100% | t26:1, t33:6, t38:1 |
| player_fact | 1 | 100% | 100% | 100% | t18:1 |
| rule_lookup | 7 | 71% | 71% | 86% | t01:1, t04:1, t05:7, t06:1, t07:1, t08:1, t09:>20 |
| tournament_fact | 1 | 100% | 100% | 100% | t25:1 |
| tournament_history | 5 | 20% | 80% | 80% | t20:4, t21:5, t22:>20, t23:2, t24:1 |
| version_diff | 2 | 50% | 50% | 50% | t02:1, t13:>20 |

## Generation (1 run(s) x 42 questions)

- Answer score (correct=1, partial=0.5): **76%** (per run: 76%)
- Grounded answer score (points only for answers the judge found fully faithful to the sources; right-from-memory counts 0): **74%**
- correctness: correct 69%, wrong 17%, partial 14%
- faithfulness: faithful 95%, partially_faithful 5%
- citations: accurate 88%, none 7%, partially_accurate 5%
- Rule overrides of the LLM judge: 3 (t10, t15, t22)
- Cost: $0.285 total (generation + judge). Generation latency p50 1.3s, max 5.3s

### Answer score by question type

| type | answers | score |
|---|---|---|
| community_advice | 7 | 86% |
| community_fact | 3 | 50% |
| equipment_table | 4 | 62% |
| false_premise | 2 | 100% |
| history | 1 | 100% |
| multi_document | 2 | 50% |
| paraphrase | 2 | 50% |
| partial_answer | 3 | 83% |
| player_fact | 1 | 100% |
| rule_lookup | 7 | 86% |
| tournament_fact | 1 | 100% |
| tournament_history | 5 | 70% |
| unanswerable | 2 | 100% |
| version_diff | 2 | 50% |

### Retrieval vs generation (answers to questions with evidence, all runs)

| | answer correct | answer not correct |
|---|---|---|
| evidence in top-5 | 23 | 4 (generation problem) |
| evidence not in top-5 | 4 (correct anyway: check faithfulness) | 9 (retrieval problem) |

### Per question (correctness in each run)

| id | type | run 1 |
|---|---|---|
| t01 | rule_lookup | correct |
| t02 | version_diff | correct |
| t03 | paraphrase | correct |
| t04 | rule_lookup | correct |
| t05 | rule_lookup | wrong |
| t06 | rule_lookup | correct |
| t07 | rule_lookup | correct |
| t08 | rule_lookup | correct |
| t09 | rule_lookup | correct |
| t10 | multi_document | wrong |
| t11 | equipment_table | correct |
| t12 | equipment_table | partial |
| t13 | version_diff | wrong |
| t14 | equipment_table | correct |
| t15 | paraphrase | wrong |
| t16 | equipment_table | wrong |
| t17 | unanswerable | correct |
| t18 | player_fact | correct |
| t19 | history | correct |
| t20 | tournament_history | partial |
| t21 | tournament_history | correct |
| t22 | tournament_history | wrong |
| t23 | tournament_history | correct |
| t24 | tournament_history | correct |
| t25 | tournament_fact | correct |
| t26 | partial_answer | correct |
| t27 | multi_document | correct |
| t28 | false_premise | correct |
| t29 | unanswerable | correct |
| t30 | community_advice | correct |
| t31 | community_fact | correct |
| t32 | community_advice | correct |
| t33 | partial_answer | partial |
| t34 | community_fact | wrong |
| t35 | community_fact | partial |
| t36 | community_advice | correct |
| t37 | false_premise | correct |
| t38 | partial_answer | correct |
| t39 | community_advice | correct |
| t40 | community_advice | partial |
| t41 | community_advice | correct |
| t42 | community_advice | partial |
