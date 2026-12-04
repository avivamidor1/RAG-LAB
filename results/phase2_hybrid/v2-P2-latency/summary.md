# phase2_hybrid — v2-P2-latency

Index: `/Users/avivamidor/Desktop/projects/rag-lab/data/indexes/phase2_hybrid` (71,222 chunks, corpus `e0ca796ae73b`) · questions: `questions_v2.jsonl` (92) · git `c2c6c98+dirty`

## Retrieval (88 questions with locatable evidence; 4 excluded: q08, q30, n30, n45)

| metric | @1 | @3 | @5 | @10 | @20 |
|---|---|---|---|---|---|
| evidence hit rate | 42% | 50% | 59% | 69% | 77% |
| evidence recall | 38% | 47% | 56% | 66% | 73% |
| doc hit rate | 62% | 73% | 80% | 85% | 92% |
| doc recall | 46% | 61% | 70% | 79% | 89% |

- MRR@10 (evidence): **0.49**
- Reddit share of top-5 chunks: **44%**
- Tokens the generator reads in the top 5 (mean per question): **2047**
- Retrieval latency per question (warm, this machine): p50 **11 ms**, p95 13 ms
- Front-page chunks (rulebook/LARC cover, preamble) in the top 5: **57** of 460 slots
- Multi-document questions, evidence recall@5: q03 100%, q11 0%, q12 0%, q28 33%, n06 0%, n10 100%, n17 0%, n18 0%, n21 0%, n25 0%, n42 33%, n62 0%

### Evidence hit rate by question type

| type | n | @1 | @5 | @20 | first evidence rank per question |
|---|---|---|---|---|---|
| community_advice | 10 | 60% | 90% | 100% | q19:1, q20:1, q21:2, q22:1, n48:4, n51:1, n54:2, n55:1, n57:1, n59:10 |
| community_fact | 8 | 38% | 62% | 100% | q23:1, q24:1, n46:1, n50:7, n52:2, n53:4, n56:19, n58:11 |
| community_opinion | 2 | 0% | 0% | 0% | q09:>20, n49:>20 |
| equipment_table | 6 | 17% | 50% | 67% | q04:4, q05:1, n19:2, n24:>20, n27:>20, n28:13 |
| false_premise | 4 | 25% | 25% | 50% | q29:>20, n16:10, n38:1, n61:>20 |
| larc_temporal | 3 | 0% | 33% | 67% | q16:>20, q17:15, q18:4 |
| multi_document | 3 | 33% | 67% | 67% | q28:4, n42:1, n62:>20 |
| paraphrase | 8 | 38% | 50% | 75% | q13:>20, n01:14, n08:1, n09:4, n14:>20, n22:8, n34:1, n60:1 |
| partial_answer | 5 | 40% | 60% | 80% | q10:>20, n15:2, n29:8, n41:1, n47:1 |
| player_fact | 5 | 100% | 100% | 100% | q06:1, q25:1, q26:1, q27:1, n33:1 |
| rule_lookup | 12 | 50% | 67% | 83% | q01:2, q02:1, q14:18, q15:>20, n02:8, n03:>20, n04:1, n05:1, n07:1, n11:1, n12:5, n13:1 |
| rules | 1 | 0% | 100% | 100% | n32:3 |
| sport_variant | 1 | 100% | 100% | 100% | n39:1 |
| supplier_level | 3 | 0% | 33% | 67% | n20:7, n23:5, n26:>20 |
| tournament_format | 1 | 100% | 100% | 100% | n44:1 |
| tournament_history | 7 | 71% | 71% | 71% | q07:1, n31:1, n35:1, n36:1, n37:1, n40:>20, n43:>20 |
| version_comparison | 1 | 100% | 100% | 100% | q03:1 |
| version_diff | 8 | 12% | 12% | 50% | q11:>20, q12:>20, n06:19, n10:1, n17:8, n18:>20, n21:10, n25:>20 |
