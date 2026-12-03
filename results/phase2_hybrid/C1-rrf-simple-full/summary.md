# phase2_hybrid — C1-rrf-simple-full

Index: `/Users/avivamidor/Desktop/projects/rag-lab/data/indexes/phase2_hybrid` (71,222 chunks, corpus `e0ca796ae73b`) · questions: `questions_v1.jsonl` (30) · git `no-commits+dirty`

## Retrieval (28 questions with locatable evidence; 2 excluded: q08, q30)

| metric | @1 | @3 | @5 | @10 | @20 |
|---|---|---|---|---|---|
| evidence hit rate | 46% | 54% | 64% | 64% | 71% |
| evidence recall | 45% | 52% | 62% | 64% | 71% |
| doc hit rate | 55% | 66% | 76% | 76% | 86% |
| doc recall | 52% | 62% | 72% | 74% | 84% |

- MRR@10 (evidence): **0.53**
- Reddit share of top-5 chunks: **44%**
- Multi-document questions, evidence recall@5: q03 100%, q11 0%, q12 0%, q28 33%

### Evidence hit rate by question type

| type | n | @1 | @5 | @20 | first evidence rank per question |
|---|---|---|---|---|---|
| community_advice | 4 | 75% | 100% | 100% | q19:1, q20:1, q21:2, q22:1 |
| community_fact | 2 | 100% | 100% | 100% | q23:1, q24:1 |
| community_opinion | 1 | 0% | 0% | 0% | q09:>20 |
| equipment_table | 2 | 50% | 100% | 100% | q04:4, q05:1 |
| false_premise | 1 | 0% | 0% | 0% | q29:>20 |
| larc_temporal | 3 | 0% | 33% | 67% | q16:>20, q17:15, q18:4 |
| multi_document | 1 | 0% | 100% | 100% | q28:4 |
| paraphrase | 1 | 0% | 0% | 0% | q13:>20 |
| partial_answer | 1 | 0% | 0% | 0% | q10:>20 |
| player_fact | 4 | 100% | 100% | 100% | q06:1, q25:1, q26:1, q27:1 |
| rule_lookup | 4 | 25% | 50% | 75% | q01:2, q02:1, q14:18, q15:>20 |
| tournament_history | 1 | 100% | 100% | 100% | q07:1 |
| version_comparison | 1 | 100% | 100% | 100% | q03:1 |
| version_diff | 2 | 0% | 0% | 0% | q11:>20, q12:>20 |

## Generation (1 run(s) x 30 questions)

- Answer score (correct=1, partial=0.5): **68%** (per run: 68%)
- correctness: correct 57%, partial 23%, wrong 20%
- faithfulness: faithful 93%, partially_faithful 3%, unfaithful 3%
- citations: accurate 73%, none 20%, partially_accurate 3%, inaccurate 3%
- Rule overrides of the LLM judge: 3 (q09, q11, q12)
- Cost: $0.231 total (generation + judge). Generation latency p50 1.7s, max 4.1s

### Answer score by question type

| type | answers | score |
|---|---|---|
| community_advice | 4 | 88% |
| community_fact | 2 | 100% |
| community_opinion | 1 | 0% |
| equipment_table | 2 | 50% |
| false_premise | 1 | 50% |
| larc_temporal | 3 | 33% |
| multi_document | 2 | 100% |
| paraphrase | 1 | 100% |
| partial_answer | 1 | 50% |
| player_fact | 4 | 88% |
| rule_lookup | 4 | 88% |
| tournament_history | 1 | 100% |
| unanswerable | 1 | 0% |
| version_comparison | 1 | 100% |
| version_diff | 2 | 0% |

### Retrieval vs generation (answers to questions with evidence, all runs)

| | answer correct | answer not correct |
|---|---|---|
| evidence in top-5 | 13 | 5 (generation problem) |
| evidence not in top-5 | 3 (correct anyway: check faithfulness) | 7 (retrieval problem) |

### Per question (correctness in each run)

| id | type | run 1 |
|---|---|---|
| q01 | rule_lookup | partial |
| q02 | rule_lookup | correct |
| q03 | version_comparison | correct |
| q04 | equipment_table | partial |
| q05 | equipment_table | partial |
| q06 | player_fact | correct |
| q07 | tournament_history | correct |
| q08 | multi_document | correct |
| q09 | community_opinion | wrong |
| q10 | partial_answer | partial |
| q11 | version_diff | wrong |
| q12 | version_diff | wrong |
| q13 | paraphrase | correct |
| q14 | rule_lookup | correct |
| q15 | rule_lookup | correct |
| q16 | larc_temporal | wrong |
| q17 | larc_temporal | wrong |
| q18 | larc_temporal | correct |
| q19 | community_advice | correct |
| q20 | community_advice | correct |
| q21 | community_advice | correct |
| q22 | community_advice | partial |
| q23 | community_fact | correct |
| q24 | community_fact | correct |
| q25 | player_fact | correct |
| q26 | player_fact | correct |
| q27 | player_fact | partial |
| q28 | multi_document | correct |
| q29 | false_premise | partial |
| q30 | unanswerable | wrong |
