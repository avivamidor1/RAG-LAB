# phase1_baseline — v2-P1-latency

Index: `/Users/avivamidor/Desktop/projects/rag-lab/data/indexes/phase1_baseline` (71,222 chunks, corpus `e0ca796ae73b`) · questions: `questions_v2.jsonl` (92) · git `c2c6c98+dirty`

## Retrieval (88 questions with locatable evidence; 4 excluded: q08, q30, n30, n45)

| metric | @1 | @3 | @5 | @10 | @20 |
|---|---|---|---|---|---|
| evidence hit rate | 31% | 43% | 51% | 55% | 58% |
| evidence recall | 28% | 40% | 48% | 51% | 55% |
| doc hit rate | 46% | 63% | 72% | 79% | 83% |
| doc recall | 33% | 51% | 61% | 71% | 79% |

- MRR@10 (evidence): **0.38**
- Reddit share of top-5 chunks: **46%**
- Tokens the generator reads in the top 5 (mean per question): **1874**
- Retrieval latency per question (warm, this machine): p50 **10 ms**, p95 14 ms
- Front-page chunks (rulebook/LARC cover, preamble) in the top 5: **53** of 460 slots
- Multi-document questions, evidence recall@5: q03 100%, q11 0%, q12 0%, q28 33%, n06 0%, n10 100%, n17 0%, n18 0%, n21 0%, n25 0%, n42 33%, n62 0%

### Evidence hit rate by question type

| type | n | @1 | @5 | @20 | first evidence rank per question |
|---|---|---|---|---|---|
| community_advice | 10 | 30% | 70% | 70% | q19:3, q20:1, q21:4, q22:4, n48:>20, n51:1, n54:>20, n55:3, n57:1, n59:>20 |
| community_fact | 8 | 12% | 50% | 50% | q23:2, q24:2, n46:1, n50:>20, n52:4, n53:>20, n56:>20, n58:>20 |
| community_opinion | 2 | 0% | 0% | 0% | q09:>20, n49:>20 |
| equipment_table | 6 | 17% | 17% | 50% | q04:7, q05:1, n19:6, n24:>20, n27:>20, n28:>20 |
| false_premise | 4 | 25% | 25% | 25% | q29:>20, n16:>20, n38:1, n61:>20 |
| larc_temporal | 3 | 0% | 33% | 33% | q16:>20, q17:>20, q18:3 |
| multi_document | 3 | 33% | 67% | 67% | q28:5, n42:1, n62:>20 |
| paraphrase | 8 | 25% | 50% | 62% | q13:>20, n01:>20, n08:2, n09:19, n14:>20, n22:1, n34:2, n60:1 |
| partial_answer | 5 | 20% | 60% | 80% | q10:>20, n15:4, n29:4, n41:1, n47:8 |
| player_fact | 5 | 100% | 100% | 100% | q06:1, q25:1, q26:1, q27:1, n33:1 |
| rule_lookup | 12 | 33% | 58% | 75% | q01:14, q02:2, q14:>20, q15:>20, n02:>20, n03:20, n04:1, n05:1, n07:1, n11:4, n12:1, n13:3 |
| rules | 1 | 0% | 100% | 100% | n32:3 |
| sport_variant | 1 | 100% | 100% | 100% | n39:1 |
| supplier_level | 3 | 0% | 0% | 0% | n20:>20, n23:>20, n26:>20 |
| tournament_format | 1 | 100% | 100% | 100% | n44:1 |
| tournament_history | 7 | 71% | 71% | 71% | q07:1, n31:1, n35:1, n36:1, n37:1, n40:>20, n43:>20 |
| version_comparison | 1 | 0% | 100% | 100% | q03:2 |
| version_diff | 8 | 12% | 12% | 12% | q11:>20, q12:>20, n06:>20, n10:1, n17:>20, n18:>20, n21:>20, n25:>20 |
