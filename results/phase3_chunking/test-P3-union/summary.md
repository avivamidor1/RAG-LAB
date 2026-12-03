# phase3_chunking — test-P3-union

Index: `/Users/avivamidor/Desktop/projects/rag-lab/data/indexes/phase3_chunking/hdr-rb_sections-larc_rows-rd_windows-wk_windows-t400` (80,341 chunks, corpus `e0ca796ae73b`) · questions: `questions_test.jsonl` (42) · git `ccd7f9e+dirty`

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
