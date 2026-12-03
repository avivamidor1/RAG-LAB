# phase4_rerank — Q2-multi

Index: `/Users/avivamidor/Desktop/projects/rag-lab/data/indexes/phase3_chunking/hdr-rb_sections-larc_rows-rd_windows-wk_windows-t400` (80,341 chunks, corpus `e0ca796ae73b`) · questions: `questions_v2.jsonl` (92) · git `819d19a+dirty`

## Retrieval (88 questions with locatable evidence; 4 excluded: q08, q30, n30, n45)

| metric | @1 | @3 | @5 | @10 | @20 |
|---|---|---|---|---|---|
| evidence hit rate | 45% | 64% | 74% | 83% | 89% |
| evidence recall | 42% | 60% | 70% | 79% | 85% |
| doc hit rate | 67% | 79% | 87% | 92% | 94% |
| doc recall | 48% | 65% | 76% | 87% | 91% |

- MRR@10 (evidence): **0.57**
- Reddit share of top-5 chunks: **29%**
- Tokens the generator reads in the top 5 (mean per question): **1513**
- Retrieval latency per question (warm, this machine): p50 **1651 ms**, p95 2462 ms; query transform (LLM) p50 1556 ms; query transforms $0.015
- Front-page chunks (rulebook/LARC cover, preamble) in the top 5: **14** of 460 slots
- Multi-document questions, evidence recall@5: q03 100%, q11 100%, q12 0%, q28 33%, n06 50%, n10 100%, n17 0%, n18 100%, n21 0%, n25 0%, n42 0%, n62 0%

### Evidence hit rate by question type

| type | n | @1 | @5 | @20 | first evidence rank per question |
|---|---|---|---|---|---|
| community_advice | 10 | 30% | 70% | 100% | q19:3, q20:4, q21:1, q22:5, n48:7, n51:1, n54:6, n55:2, n57:1, n59:8 |
| community_fact | 8 | 0% | 62% | 88% | q23:7, q24:3, n46:3, n50:12, n52:3, n53:2, n56:>20, n58:4 |
| community_opinion | 2 | 0% | 0% | 50% | q09:7, n49:>20 |
| equipment_table | 6 | 50% | 83% | 100% | q04:1, q05:1, n19:2, n24:2, n27:19, n28:1 |
| false_premise | 4 | 25% | 50% | 50% | q29:>20, n16:5, n38:1, n61:>20 |
| larc_temporal | 3 | 100% | 100% | 100% | q16:1, q17:1, q18:1 |
| multi_document | 3 | 0% | 33% | 67% | q28:4, n42:8, n62:>20 |
| paraphrase | 8 | 50% | 75% | 88% | q13:>20, n01:12, n08:1, n09:1, n14:4, n22:3, n34:1, n60:1 |
| partial_answer | 5 | 60% | 80% | 80% | q10:>20, n15:1, n29:1, n41:1, n47:3 |
| player_fact | 5 | 100% | 100% | 100% | q06:1, q25:1, q26:1, q27:1, n33:1 |
| rule_lookup | 12 | 58% | 92% | 100% | q01:2, q02:4, q14:1, q15:1, n02:1, n03:1, n04:1, n05:1, n07:1, n11:2, n12:14, n13:2 |
| rules | 1 | 0% | 100% | 100% | n32:2 |
| sport_variant | 1 | 100% | 100% | 100% | n39:1 |
| supplier_level | 3 | 0% | 67% | 67% | n20:3, n23:>20, n26:4 |
| tournament_format | 1 | 100% | 100% | 100% | n44:1 |
| tournament_history | 7 | 71% | 86% | 86% | q07:1, n31:1, n35:1, n36:1, n37:1, n40:3, n43:>20 |
| version_comparison | 1 | 100% | 100% | 100% | q03:1 |
| version_diff | 8 | 38% | 50% | 88% | q11:1, q12:9, n06:4, n10:1, n17:10, n18:1, n21:14, n25:>20 |
