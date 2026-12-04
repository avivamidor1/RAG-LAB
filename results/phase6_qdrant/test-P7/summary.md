# phase6_qdrant — test-P7

Index: `/Users/avivamidor/Desktop/projects/rag-lab/data/indexes/phase3_chunking/hdr-rb_sections-larc_rows-rd_windows-wk_windows-t400` (80,341 chunks, corpus `e0ca796ae73b`) · questions: `questions_test.jsonl` (42) · git `c2c6c98+dirty`

## Retrieval (40 questions with locatable evidence; 2 excluded: t17, t29)

| metric | @1 | @3 | @5 | @10 | @20 |
|---|---|---|---|---|---|
| evidence hit rate | 50% | 70% | 75% | 82% | 88% |
| evidence recall | 45% | 61% | 68% | 74% | 82% |
| doc hit rate | 72% | 90% | 92% | 95% | 98% |
| doc recall | 54% | 76% | 86% | 93% | 97% |

- MRR@10 (evidence): **0.60**
- Reddit share of top-5 chunks: **38%**
- Tokens the generator reads in the top 5 (mean per question): **1771**
- Retrieval latency per question (warm, this machine): p50 **288 ms**, p95 327 ms; rerank p50 267 ms; graph overhead p50 2 ms
- Front-page chunks (rulebook/LARC cover, preamble) in the top 5: **4** of 210 slots
- Multi-document questions, evidence recall@5: t02 100%, t10 0%, t13 0%, t27 50%

### Evidence hit rate by question type

| type | n | @1 | @5 | @20 | first evidence rank per question |
|---|---|---|---|---|---|
| community_advice | 7 | 43% | 86% | 86% | t30:1, t32:>20, t36:3, t39:1, t40:1, t41:3, t42:3 |
| community_fact | 3 | 33% | 67% | 100% | t31:9, t34:1, t35:3 |
| equipment_table | 4 | 50% | 50% | 50% | t11:1, t12:1, t14:>20, t16:>20 |
| false_premise | 2 | 50% | 100% | 100% | t28:2, t37:1 |
| history | 1 | 100% | 100% | 100% | t19:1 |
| multi_document | 2 | 50% | 50% | 100% | t10:10, t27:1 |
| paraphrase | 2 | 50% | 50% | 100% | t03:1, t15:11 |
| partial_answer | 3 | 67% | 100% | 100% | t26:1, t33:2, t38:1 |
| player_fact | 1 | 100% | 100% | 100% | t18:1 |
| rule_lookup | 7 | 29% | 57% | 86% | t01:1, t04:1, t05:16, t06:2, t07:7, t08:4, t09:>20 |
| tournament_fact | 1 | 100% | 100% | 100% | t25:1 |
| tournament_history | 5 | 60% | 100% | 100% | t20:5, t21:2, t22:1, t23:1, t24:1 |
| version_diff | 2 | 50% | 50% | 50% | t02:1, t13:>20 |

## Generation (1 run(s) x 42 questions)

- Answer score (correct=1, partial=0.5): **82%** (per run: 82%)
- Grounded answer score (points only for answers the judge found fully faithful to the sources; right-from-memory counts 0): **82%**
- correctness: correct 76%, wrong 12%, partial 12%
- faithfulness: faithful 98%, partially_faithful 2%
- citations: accurate 93%, none 7%
- Rule overrides of the LLM judge: 1 (t15)
- Cost: $0.307 total (generation + judge + pipeline LLM calls). Generation latency p50 1.7s, max 5.1s

### Answer score by question type

| type | answers | score |
|---|---|---|
| community_advice | 7 | 86% |
| community_fact | 3 | 100% |
| equipment_table | 4 | 62% |
| false_premise | 2 | 100% |
| history | 1 | 100% |
| multi_document | 2 | 75% |
| paraphrase | 2 | 50% |
| partial_answer | 3 | 67% |
| player_fact | 1 | 100% |
| rule_lookup | 7 | 71% |
| tournament_fact | 1 | 100% |
| tournament_history | 5 | 90% |
| unanswerable | 2 | 100% |
| version_diff | 2 | 100% |

### Retrieval vs generation (answers to questions with evidence, all runs)

| | answer correct | answer not correct |
|---|---|---|
| evidence in top-5 | 25 | 5 (generation problem) |
| evidence not in top-5 | 5 (correct anyway: check faithfulness) | 5 (retrieval problem) |

### Per question (correctness in each run)

| id | type | run 1 |
|---|---|---|
| t01 | rule_lookup | correct |
| t02 | version_diff | correct |
| t03 | paraphrase | correct |
| t04 | rule_lookup | correct |
| t05 | rule_lookup | wrong |
| t06 | rule_lookup | correct |
| t07 | rule_lookup | wrong |
| t08 | rule_lookup | correct |
| t09 | rule_lookup | correct |
| t10 | multi_document | correct |
| t11 | equipment_table | correct |
| t12 | equipment_table | partial |
| t13 | version_diff | correct |
| t14 | equipment_table | correct |
| t15 | paraphrase | wrong |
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
| t27 | multi_document | partial |
| t28 | false_premise | correct |
| t29 | unanswerable | correct |
| t30 | community_advice | correct |
| t31 | community_fact | correct |
| t32 | community_advice | partial |
| t33 | partial_answer | wrong |
| t34 | community_fact | correct |
| t35 | community_fact | correct |
| t36 | community_advice | correct |
| t37 | false_premise | correct |
| t38 | partial_answer | correct |
| t39 | community_advice | correct |
| t40 | community_advice | correct |
| t41 | community_advice | correct |
| t42 | community_advice | partial |
