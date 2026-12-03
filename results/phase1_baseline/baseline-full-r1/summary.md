# phase1_baseline — baseline-full-r1

Index: `/Users/avivamidor/Desktop/projects/rag-lab/data/indexes/phase1_baseline` (71,222 chunks, corpus `e0ca796ae73b`) · questions: `questions_v1.jsonl` (30) · git `no-commits+dirty`

## Retrieval (28 questions with locatable evidence; 2 excluded: q08, q30)

| metric | @1 | @3 | @5 | @10 | @20 |
|---|---|---|---|---|---|
| evidence hit rate | 25% | 46% | 57% | 61% | 64% |
| evidence recall | 25% | 45% | 55% | 58% | 62% |
| doc hit rate | 31% | 59% | 69% | 76% | 79% |
| doc recall | 31% | 53% | 65% | 72% | 77% |

- MRR@10 (evidence): **0.38**
- Reddit share of top-5 chunks: **45%**
- Multi-document questions, evidence recall@5: q03 100%, q11 0%, q12 0%, q28 33%

### Evidence hit rate by question type

| type | n | @1 | @5 | @20 | first evidence rank per question |
|---|---|---|---|---|---|
| community_advice | 4 | 25% | 100% | 100% | q19:3, q20:1, q21:4, q22:4 |
| community_fact | 2 | 0% | 100% | 100% | q23:2, q24:2 |
| community_opinion | 1 | 0% | 0% | 0% | q09:>20 |
| equipment_table | 2 | 50% | 50% | 100% | q04:7, q05:1 |
| false_premise | 1 | 0% | 0% | 0% | q29:>20 |
| larc_temporal | 3 | 0% | 33% | 33% | q16:>20, q17:>20, q18:3 |
| multi_document | 1 | 0% | 100% | 100% | q28:5 |
| paraphrase | 1 | 0% | 0% | 0% | q13:>20 |
| partial_answer | 1 | 0% | 0% | 0% | q10:>20 |
| player_fact | 4 | 100% | 100% | 100% | q06:1, q25:1, q26:1, q27:1 |
| rule_lookup | 4 | 0% | 25% | 50% | q01:14, q02:2, q14:>20, q15:>20 |
| tournament_history | 1 | 100% | 100% | 100% | q07:1 |
| version_comparison | 1 | 0% | 100% | 100% | q03:2 |
| version_diff | 2 | 0% | 0% | 0% | q11:>20, q12:>20 |

## Generation (1 run(s) x 30 questions)

- Answer score (correct=1, partial=0.5): **93%** (per run: 93%)
- correctness: correct 90%, partial 7%, wrong 3%
- faithfulness: faithful 97%, unfaithful 3%
- citations: accurate 90%, none 7%, inaccurate 3%
- Cost: $0.068 total (generation + judge). Generation latency p50 1.5s, max 3.9s

### Answer score by question type

| type | answers | score |
|---|---|---|
| community_advice | 4 | 100% |
| community_fact | 2 | 100% |
| community_opinion | 1 | 100% |
| equipment_table | 2 | 100% |
| false_premise | 1 | 100% |
| larc_temporal | 3 | 100% |
| multi_document | 2 | 50% |
| paraphrase | 1 | 100% |
| partial_answer | 1 | 100% |
| player_fact | 4 | 100% |
| rule_lookup | 4 | 100% |
| tournament_history | 1 | 100% |
| unanswerable | 1 | 0% |
| version_comparison | 1 | 100% |
| version_diff | 2 | 100% |

### Retrieval vs generation (answers to questions with evidence, all runs)

| | answer correct | answer not correct |
|---|---|---|
| evidence in top-5 | 15 | 1 (generation problem) |
| evidence not in top-5 | 12 (correct anyway: check faithfulness) | 0 (retrieval problem) |

### Per question (correctness in each run)

| id | type | run 1 |
|---|---|---|
| q01 | rule_lookup | correct |
| q02 | rule_lookup | correct |
| q03 | version_comparison | correct |
| q04 | equipment_table | correct |
| q05 | equipment_table | correct |
| q06 | player_fact | correct |
| q07 | tournament_history | correct |
| q08 | multi_document | partial |
| q09 | community_opinion | correct |
| q10 | partial_answer | correct |
| q11 | version_diff | correct |
| q12 | version_diff | correct |
| q13 | paraphrase | correct |
| q14 | rule_lookup | correct |
| q15 | rule_lookup | correct |
| q16 | larc_temporal | correct |
| q17 | larc_temporal | correct |
| q18 | larc_temporal | correct |
| q19 | community_advice | correct |
| q20 | community_advice | correct |
| q21 | community_advice | correct |
| q22 | community_advice | correct |
| q23 | community_fact | correct |
| q24 | community_fact | correct |
| q25 | player_fact | correct |
| q26 | player_fact | correct |
| q27 | player_fact | correct |
| q28 | multi_document | partial |
| q29 | false_premise | correct |
| q30 | unanswerable | wrong |
