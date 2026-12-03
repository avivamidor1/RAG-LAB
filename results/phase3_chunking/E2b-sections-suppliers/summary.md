# phase3_chunking — E2b-sections-suppliers

Index: `/Users/avivamidor/Desktop/projects/rag-lab/data/indexes/phase3_chunking/hdr-rb_sections-larc_suppliers-rd_windows-wk_windows-t400` (76,214 chunks, corpus `e0ca796ae73b`) · questions: `questions_v1.jsonl` (30) · git `no-commits+dirty`

## Retrieval (28 questions with locatable evidence; 2 excluded: q08, q30)

| metric | @1 | @3 | @5 | @10 | @20 |
|---|---|---|---|---|---|
| evidence hit rate | 54% | 61% | 75% | 82% | 86% |
| evidence recall | 52% | 59% | 73% | 81% | 86% |
| doc hit rate | 66% | 72% | 86% | 86% | 86% |
| doc recall | 62% | 69% | 80% | 83% | 84% |

- MRR@10 (evidence): **0.61**
- Reddit share of top-5 chunks: **32%**
- Tokens the generator reads in the top 5 (mean per question): **1657**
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
| larc_temporal | 3 | 33% | 67% | 100% | q16:4, q17:12, q18:1 |
| multi_document | 1 | 0% | 100% | 100% | q28:4 |
| paraphrase | 1 | 0% | 0% | 0% | q13:>20 |
| partial_answer | 1 | 0% | 0% | 0% | q10:>20 |
| player_fact | 4 | 100% | 100% | 100% | q06:1, q25:1, q26:1, q27:1 |
| rule_lookup | 4 | 75% | 100% | 100% | q01:1, q02:1, q14:3, q15:1 |
| tournament_history | 1 | 100% | 100% | 100% | q07:1 |
| version_comparison | 1 | 100% | 100% | 100% | q03:1 |
| version_diff | 2 | 0% | 0% | 100% | q11:7, q12:9 |
