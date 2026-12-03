# phase2_hybrid — test-P2-union

Index: `/Users/avivamidor/Desktop/projects/rag-lab/data/indexes/phase2_hybrid` (71,222 chunks, corpus `e0ca796ae73b`) · questions: `questions_test.jsonl` (42) · git `ccd7f9e+dirty`

## Retrieval (40 questions with locatable evidence; 2 excluded: t17, t29)

| metric | @1 | @3 | @5 | @10 | @20 |
|---|---|---|---|---|---|
| evidence hit rate | 48% | 57% | 72% | 80% | 90% |
| evidence recall | 44% | 57% | 69% | 78% | 86% |
| doc hit rate | 68% | 80% | 85% | 88% | 92% |
| doc recall | 46% | 69% | 78% | 85% | 92% |

- MRR@10 (evidence): **0.57**
- Reddit share of top-5 chunks: **40%**
- Tokens the generator reads in the top 5 (mean per question): **2128**
- Front-page chunks (rulebook/LARC cover, preamble) in the top 5: **17** of 210 slots
- Multi-document questions, evidence recall@5: t02 100%, t10 0%, t13 0%, t27 100%

### Evidence hit rate by question type

| type | n | @1 | @5 | @20 | first evidence rank per question |
|---|---|---|---|---|---|
| community_advice | 7 | 57% | 71% | 86% | t30:1, t32:>20, t36:4, t39:1, t40:1, t41:1, t42:18 |
| community_fact | 3 | 33% | 67% | 100% | t31:1, t34:6, t35:2 |
| equipment_table | 4 | 50% | 75% | 100% | t11:1, t12:1, t14:6, t16:2 |
| false_premise | 2 | 100% | 100% | 100% | t28:1, t37:1 |
| history | 1 | 100% | 100% | 100% | t19:1 |
| multi_document | 2 | 50% | 50% | 100% | t10:14, t27:1 |
| paraphrase | 2 | 0% | 50% | 50% | t03:5, t15:>20 |
| partial_answer | 3 | 67% | 67% | 67% | t26:1, t33:>20, t38:1 |
| player_fact | 1 | 100% | 100% | 100% | t18:1 |
| rule_lookup | 7 | 43% | 86% | 100% | t01:1, t04:4, t05:2, t06:1, t07:1, t08:4, t09:10 |
| tournament_fact | 1 | 100% | 100% | 100% | t25:1 |
| tournament_history | 5 | 20% | 60% | 80% | t20:2, t21:5, t22:>20, t23:16, t24:1 |
| version_diff | 2 | 0% | 50% | 100% | t02:4, t13:15 |
