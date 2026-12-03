# phase3_chunking — E2a-full

Index: `/Users/avivamidor/Desktop/projects/rag-lab/data/indexes/phase3_chunking/hdr-rb_sections-larc_rows-rd_windows-wk_windows-t400` (80,341 chunks, corpus `e0ca796ae73b`) · questions: `questions_v1.jsonl` (30) · git `no-commits+dirty`

## Retrieval (28 questions with locatable evidence; 2 excluded: q08, q30)

| metric | @1 | @3 | @5 | @10 | @20 |
|---|---|---|---|---|---|
| evidence hit rate | 61% | 64% | 79% | 86% | 86% |
| evidence recall | 59% | 62% | 76% | 85% | 86% |
| doc hit rate | 66% | 69% | 86% | 86% | 86% |
| doc recall | 62% | 64% | 80% | 83% | 84% |

- MRR@10 (evidence): **0.67**
- Reddit share of top-5 chunks: **29%**
- Tokens the generator reads in the top 5 (mean per question): **1493**
- Front-page chunks (rulebook/LARC cover, preamble) in the top 5: **9** of 150 slots
- Multi-document questions, evidence recall@5: q03 100%, q11 0%, q12 0%, q28 33%

### Evidence hit rate by question type

| type | n | @1 | @5 | @20 | first evidence rank per question |
|---|---|---|---|---|---|
| community_advice | 4 | 50% | 100% | 100% | q19:5, q20:1, q21:1, q22:4 |
| community_fact | 2 | 50% | 100% | 100% | q23:2, q24:1 |
| community_opinion | 1 | 0% | 0% | 0% | q09:>20 |
| equipment_table | 2 | 100% | 100% | 100% | q04:1, q05:1 |
| false_premise | 1 | 0% | 0% | 0% | q29:>20 |
| larc_temporal | 3 | 100% | 100% | 100% | q16:1, q17:1, q18:1 |
| multi_document | 1 | 0% | 100% | 100% | q28:4 |
| paraphrase | 1 | 0% | 0% | 0% | q13:>20 |
| partial_answer | 1 | 0% | 0% | 0% | q10:>20 |
| player_fact | 4 | 100% | 100% | 100% | q06:1, q25:1, q26:1, q27:1 |
| rule_lookup | 4 | 75% | 100% | 100% | q01:1, q02:1, q14:4, q15:1 |
| tournament_history | 1 | 100% | 100% | 100% | q07:1 |
| version_comparison | 1 | 100% | 100% | 100% | q03:1 |
| version_diff | 2 | 0% | 0% | 100% | q11:6, q12:8 |

## Generation (1 run(s) x 30 questions)

- Answer score (correct=1, partial=0.5): **82%** (per run: 82%)
- correctness: correct 73%, partial 17%, wrong 10%
- faithfulness: faithful 90%, partially_faithful 7%, unfaithful 3%
- citations: accurate 73%, none 17%, partially_accurate 7%, inaccurate 3%
- Rule overrides of the LLM judge: 2 (q09, q12)
- Cost: $0.192 total (generation + judge). Generation latency p50 1.4s, max 3.4s

### Answer score by question type

| type | answers | score |
|---|---|---|
| community_advice | 4 | 88% |
| community_fact | 2 | 100% |
| community_opinion | 1 | 0% |
| equipment_table | 2 | 100% |
| false_premise | 1 | 50% |
| larc_temporal | 3 | 100% |
| multi_document | 2 | 100% |
| paraphrase | 1 | 50% |
| partial_answer | 1 | 50% |
| player_fact | 4 | 88% |
| rule_lookup | 4 | 100% |
| tournament_history | 1 | 100% |
| unanswerable | 1 | 100% |
| version_comparison | 1 | 100% |
| version_diff | 2 | 0% |

### Retrieval vs generation (answers to questions with evidence, all runs)

| | answer correct | answer not correct |
|---|---|---|
| evidence in top-5 | 20 | 2 (generation problem) |
| evidence not in top-5 | 0 (correct anyway: check faithfulness) | 6 (retrieval problem) |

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
| q08 | multi_document | correct |
| q09 | community_opinion | wrong |
| q10 | partial_answer | partial |
| q11 | version_diff | wrong |
| q12 | version_diff | wrong |
| q13 | paraphrase | partial |
| q14 | rule_lookup | correct |
| q15 | rule_lookup | correct |
| q16 | larc_temporal | correct |
| q17 | larc_temporal | correct |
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
| q30 | unanswerable | correct |
