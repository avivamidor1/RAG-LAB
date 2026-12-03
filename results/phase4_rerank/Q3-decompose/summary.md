# phase4_rerank — Q3-decompose

Index: `/Users/avivamidor/Desktop/projects/rag-lab/data/indexes/phase3_chunking/hdr-rb_sections-larc_rows-rd_windows-wk_windows-t400` (80,341 chunks, corpus `e0ca796ae73b`) · questions: `questions_v2.jsonl` (92) · git `819d19a+dirty`

## Retrieval (88 questions with locatable evidence; 4 excluded: q08, q30, n30, n45)

| metric | @1 | @3 | @5 | @10 | @20 |
|---|---|---|---|---|---|
| evidence hit rate | 47% | 59% | 72% | 76% | 83% |
| evidence recall | 42% | 57% | 68% | 74% | 82% |
| doc hit rate | 69% | 78% | 89% | 91% | 92% |
| doc recall | 51% | 62% | 78% | 84% | 88% |

- MRR@10 (evidence): **0.56**
- Reddit share of top-5 chunks: **29%**
- Tokens the generator reads in the top 5 (mean per question): **1512**
- Retrieval latency per question (warm, this machine): p50 **991 ms**, p95 1544 ms; query transform (LLM) p50 952 ms; query transforms $0.011
- Front-page chunks (rulebook/LARC cover, preamble) in the top 5: **12** of 460 slots
- Multi-document questions, evidence recall@5: q03 100%, q11 100%, q12 0%, q28 33%, n06 50%, n10 100%, n17 0%, n18 100%, n21 0%, n25 0%, n42 33%, n62 0%

### Evidence hit rate by question type

| type | n | @1 | @5 | @20 | first evidence rank per question |
|---|---|---|---|---|---|
| community_advice | 10 | 50% | 90% | 90% | q19:2, q20:1, q21:1, q22:4, n48:>20, n51:1, n54:1, n55:2, n57:1, n59:3 |
| community_fact | 8 | 12% | 75% | 88% | q23:2, q24:1, n46:>20, n50:5, n52:4, n53:2, n56:11, n58:4 |
| community_opinion | 2 | 0% | 0% | 50% | q09:12, n49:>20 |
| equipment_table | 6 | 50% | 67% | 100% | q04:1, q05:1, n19:9, n24:2, n27:17, n28:1 |
| false_premise | 4 | 25% | 25% | 50% | q29:>20, n16:6, n38:1, n61:>20 |
| larc_temporal | 3 | 100% | 100% | 100% | q16:1, q17:1, q18:1 |
| multi_document | 3 | 33% | 67% | 67% | q28:5, n42:1, n62:>20 |
| paraphrase | 8 | 38% | 62% | 75% | q13:>20, n01:18, n08:1, n09:>20, n14:3, n22:3, n34:1, n60:1 |
| partial_answer | 5 | 40% | 60% | 60% | q10:>20, n15:2, n29:1, n41:1, n47:>20 |
| player_fact | 5 | 100% | 100% | 100% | q06:1, q25:1, q26:1, q27:1, n33:1 |
| rule_lookup | 12 | 58% | 83% | 100% | q01:1, q02:1, q14:1, q15:1, n02:14, n03:4, n04:1, n05:1, n07:1, n11:4, n12:8, n13:2 |
| rules | 1 | 0% | 100% | 100% | n32:2 |
| sport_variant | 1 | 100% | 100% | 100% | n39:1 |
| supplier_level | 3 | 0% | 33% | 67% | n20:11, n23:>20, n26:4 |
| tournament_format | 1 | 100% | 100% | 100% | n44:1 |
| tournament_history | 7 | 57% | 86% | 86% | q07:1, n31:1, n35:1, n36:4, n37:1, n40:5, n43:>20 |
| version_comparison | 1 | 100% | 100% | 100% | q03:1 |
| version_diff | 8 | 38% | 50% | 62% | q11:1, q12:9, n06:5, n10:1, n17:>20, n18:1, n21:>20, n25:>20 |
