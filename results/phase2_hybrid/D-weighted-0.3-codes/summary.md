# phase2_hybrid — D-weighted-0.3-codes

Index: `/Users/avivamidor/Desktop/projects/rag-lab/data/indexes/phase2_hybrid` (71,222 chunks, corpus `e0ca796ae73b`) · questions: `questions_v1.jsonl` (30) · git `no-commits+dirty`

## Retrieval (28 questions with locatable evidence; 2 excluded: q08, q30)

| metric | @1 | @3 | @5 | @10 | @20 |
|---|---|---|---|---|---|
| evidence hit rate | 46% | 50% | 57% | 71% | 75% |
| evidence recall | 42% | 46% | 55% | 71% | 75% |
| doc hit rate | 55% | 62% | 72% | 79% | 83% |
| doc recall | 49% | 55% | 68% | 79% | 83% |

- MRR@10 (evidence): **0.51**
- Reddit share of top-5 chunks: **45%**
- Multi-document questions, evidence recall@5: q03 100%, q11 0%, q12 0%, q28 33%

### Evidence hit rate by question type

| type | n | @1 | @5 | @20 | first evidence rank per question |
|---|---|---|---|---|---|
| community_advice | 4 | 100% | 100% | 100% | q19:1, q20:1, q21:1, q22:1 |
| community_fact | 2 | 50% | 50% | 50% | q23:>20, q24:1 |
| community_opinion | 1 | 0% | 0% | 0% | q09:>20 |
| equipment_table | 2 | 50% | 100% | 100% | q04:4, q05:1 |
| false_premise | 1 | 0% | 0% | 0% | q29:>20 |
| larc_temporal | 3 | 0% | 33% | 100% | q16:7, q17:10, q18:4 |
| multi_document | 1 | 100% | 100% | 100% | q28:1 |
| paraphrase | 1 | 0% | 0% | 0% | q13:>20 |
| partial_answer | 1 | 0% | 0% | 0% | q10:>20 |
| player_fact | 4 | 100% | 100% | 100% | q06:1, q25:1, q26:1, q27:1 |
| rule_lookup | 4 | 0% | 25% | 75% | q01:14, q02:3, q14:7, q15:>20 |
| tournament_history | 1 | 100% | 100% | 100% | q07:1 |
| version_comparison | 1 | 100% | 100% | 100% | q03:1 |
| version_diff | 2 | 0% | 0% | 50% | q11:9, q12:>20 |
