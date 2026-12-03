# phase4_rerank — Q1-hyde

Index: `/Users/avivamidor/Desktop/projects/rag-lab/data/indexes/phase3_chunking/hdr-rb_sections-larc_rows-rd_windows-wk_windows-t400` (80,341 chunks, corpus `e0ca796ae73b`) · questions: `questions_v2.jsonl` (92) · git `819d19a+dirty`

## Retrieval (88 questions with locatable evidence; 4 excluded: q08, q30, n30, n45)

| metric | @1 | @3 | @5 | @10 | @20 |
|---|---|---|---|---|---|
| evidence hit rate | 47% | 58% | 70% | 78% | 85% |
| evidence recall | 42% | 56% | 66% | 74% | 82% |
| doc hit rate | 70% | 78% | 82% | 87% | 92% |
| doc recall | 50% | 64% | 73% | 82% | 88% |

- MRR@10 (evidence): **0.56**
- Reddit share of top-5 chunks: **31%**
- Tokens the generator reads in the top 5 (mean per question): **1550**
- Retrieval latency per question (warm, this machine): p50 **1699 ms**, p95 2593 ms; query transform (LLM) p50 1586 ms; query transforms $0.015
- Front-page chunks (rulebook/LARC cover, preamble) in the top 5: **10** of 460 slots
- Multi-document questions, evidence recall@5: q03 50%, q11 100%, q12 100%, q28 67%, n06 50%, n10 100%, n17 33%, n18 0%, n21 0%, n25 0%, n42 33%, n62 0%

### Evidence hit rate by question type

| type | n | @1 | @5 | @20 | first evidence rank per question |
|---|---|---|---|---|---|
| community_advice | 10 | 40% | 60% | 90% | q19:1, q20:6, q21:13, q22:4, n48:>20, n51:1, n54:1, n55:2, n57:1, n59:11 |
| community_fact | 8 | 38% | 62% | 88% | q23:3, q24:1, n46:1, n50:7, n52:>20, n53:1, n56:8, n58:4 |
| community_opinion | 2 | 0% | 0% | 0% | q09:>20, n49:>20 |
| equipment_table | 6 | 33% | 67% | 83% | q04:20, q05:1, n19:5, n24:2, n27:>20, n28:1 |
| false_premise | 4 | 25% | 50% | 50% | q29:>20, n16:3, n38:1, n61:>20 |
| larc_temporal | 3 | 100% | 100% | 100% | q16:1, q17:1, q18:1 |
| multi_document | 3 | 33% | 67% | 67% | q28:1, n42:4, n62:>20 |
| paraphrase | 8 | 50% | 62% | 75% | q13:17, n01:5, n08:1, n09:>20, n14:1, n22:>20, n34:1, n60:1 |
| partial_answer | 5 | 80% | 80% | 80% | q10:>20, n15:1, n29:1, n41:1, n47:1 |
| player_fact | 5 | 100% | 100% | 100% | q06:1, q25:1, q26:1, q27:1, n33:1 |
| rule_lookup | 12 | 25% | 92% | 100% | q01:2, q02:3, q14:2, q15:2, n02:4, n03:5, n04:1, n05:8, n07:1, n11:1, n12:2, n13:2 |
| rules | 1 | 100% | 100% | 100% | n32:1 |
| sport_variant | 1 | 100% | 100% | 100% | n39:1 |
| supplier_level | 3 | 0% | 33% | 100% | n20:8, n23:8, n26:5 |
| tournament_format | 1 | 100% | 100% | 100% | n44:1 |
| tournament_history | 7 | 57% | 71% | 86% | q07:1, n31:1, n35:1, n36:7, n37:1, n40:4, n43:>20 |
| version_comparison | 1 | 0% | 100% | 100% | q03:5 |
| version_diff | 8 | 50% | 62% | 88% | q11:1, q12:1, n06:5, n10:1, n17:1, n18:13, n21:11, n25:>20 |
