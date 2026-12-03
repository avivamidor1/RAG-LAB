# phase4_rerank — R2-bge-base

Index: `/Users/avivamidor/Desktop/projects/rag-lab/data/indexes/phase3_chunking/hdr-rb_sections-larc_rows-rd_windows-wk_windows-t400` (80,341 chunks, corpus `e0ca796ae73b`) · questions: `questions_v2.jsonl` (92) · git `819d19a+dirty`

## Retrieval (88 questions with locatable evidence; 4 excluded: q08, q30, n30, n45)

| metric | @1 | @3 | @5 | @10 | @20 |
|---|---|---|---|---|---|
| evidence hit rate | 64% | 78% | 84% | 88% | 92% |
| evidence recall | 57% | 74% | 79% | 83% | 89% |
| doc hit rate | 84% | 92% | 93% | 94% | 96% |
| doc recall | 63% | 74% | 79% | 87% | 89% |

- MRR@10 (evidence): **0.72**
- Reddit share of top-5 chunks: **36%**
- Tokens the generator reads in the top 5 (mean per question): **1776**
- Retrieval latency per question (warm, this machine): p50 **1705 ms**, p95 2009 ms; rerank p50 1691 ms
- Front-page chunks (rulebook/LARC cover, preamble) in the top 5: **14** of 460 slots
- Multi-document questions, evidence recall@5: q03 100%, q11 100%, q12 100%, q28 33%, n06 50%, n10 100%, n17 33%, n18 0%, n21 0%, n25 0%, n42 33%, n62 0%

### Evidence hit rate by question type

| type | n | @1 | @5 | @20 | first evidence rank per question |
|---|---|---|---|---|---|
| community_advice | 10 | 80% | 100% | 100% | q19:1, q20:1, q21:1, q22:1, n48:1, n51:1, n54:1, n55:2, n57:1, n59:2 |
| community_fact | 8 | 62% | 88% | 100% | q23:2, q24:1, n46:1, n50:1, n52:3, n53:1, n56:14, n58:1 |
| community_opinion | 2 | 50% | 50% | 50% | q09:1, n49:>20 |
| equipment_table | 6 | 67% | 83% | 100% | q04:1, q05:1, n19:1, n24:2, n27:19, n28:1 |
| false_premise | 4 | 25% | 50% | 75% | q29:>20, n16:3, n38:1, n61:19 |
| larc_temporal | 3 | 67% | 100% | 100% | q16:1, q17:3, q18:1 |
| multi_document | 3 | 33% | 67% | 67% | q28:4, n42:1, n62:>20 |
| paraphrase | 8 | 62% | 75% | 75% | q13:>20, n01:1, n08:1, n09:>20, n14:3, n22:1, n34:1, n60:1 |
| partial_answer | 5 | 60% | 80% | 80% | q10:>20, n15:3, n29:1, n41:1, n47:1 |
| player_fact | 5 | 100% | 100% | 100% | q06:1, q25:1, q26:1, q27:1, n33:1 |
| rule_lookup | 12 | 58% | 92% | 100% | q01:1, q02:2, q14:2, q15:1, n02:4, n03:1, n04:1, n05:9, n07:1, n11:1, n12:5, n13:1 |
| rules | 1 | 0% | 100% | 100% | n32:2 |
| sport_variant | 1 | 100% | 100% | 100% | n39:1 |
| supplier_level | 3 | 0% | 67% | 100% | n20:8, n23:2, n26:4 |
| tournament_format | 1 | 100% | 100% | 100% | n44:1 |
| tournament_history | 7 | 86% | 100% | 100% | q07:1, n31:1, n35:1, n36:1, n37:1, n40:1, n43:4 |
| version_comparison | 1 | 100% | 100% | 100% | q03:1 |
| version_diff | 8 | 62% | 62% | 88% | q11:1, q12:1, n06:1, n10:1, n17:1, n18:7, n21:13, n25:>20 |
