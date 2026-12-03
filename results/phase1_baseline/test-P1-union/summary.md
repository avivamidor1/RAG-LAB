# phase1_baseline — test-P1-union

Index: `/Users/avivamidor/Desktop/projects/rag-lab/data/indexes/phase1_baseline` (71,222 chunks, corpus `e0ca796ae73b`) · questions: `questions_test.jsonl` (42) · git `ccd7f9e+dirty`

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
