# phase5_routing — S2-llm-hard

Index: `/Users/avivamidor/Desktop/projects/rag-lab/data/indexes/phase3_chunking/hdr-rb_sections-larc_rows-rd_windows-wk_windows-t400` (80,341 chunks, corpus `e0ca796ae73b`) · questions: `questions_v2.jsonl` (92) · git `b9167ba+dirty`

## Retrieval (88 questions with locatable evidence; 4 excluded: q08, q30, n30, n45)

| metric | @1 | @3 | @5 | @10 | @20 |
|---|---|---|---|---|---|
| evidence hit rate | 53% | 73% | 78% | 81% | 82% |
| evidence recall | 48% | 67% | 74% | 77% | 79% |
| doc hit rate | 76% | 83% | 83% | 84% | 84% |
| doc recall | 55% | 63% | 65% | 67% | 67% |

- MRR@10 (evidence): **0.64**
- Reddit share of top-5 chunks: **18%**
- Tokens the generator reads in the top 5 (mean per question): **1523**
- Retrieval latency per question (warm, this machine): p50 **271 ms**, p95 334 ms; rerank p50 260 ms; router (LLM) p50 776 ms; graph overhead p50 1 ms; router $0.010
- Front-page chunks (rulebook/LARC cover, preamble) in the top 5: **15** of 460 slots
- Multi-document questions, evidence recall@5: q03 100%, q11 100%, q12 100%, q28 33%, n06 100%, n10 100%, n17 33%, n18 100%, n21 0%, n25 0%, n42 33%, n62 0%

### Evidence hit rate by question type

| type | n | @1 | @5 | @20 | first evidence rank per question |
|---|---|---|---|---|---|
| community_advice | 10 | 60% | 80% | 90% | q19:1, q20:>20, q21:1, q22:1, n48:3, n51:1, n54:1, n55:3, n57:1, n59:9 |
| community_fact | 8 | 12% | 25% | 25% | q23:>20, q24:>20, n46:>20, n50:>20, n52:3, n53:1, n56:>20, n58:>20 |
| community_opinion | 2 | 50% | 50% | 50% | q09:1, n49:>20 |
| equipment_table | 6 | 50% | 83% | 83% | q04:1, q05:1, n19:2, n24:2, n27:>20, n28:1 |
| false_premise | 4 | 25% | 50% | 50% | q29:>20, n16:>20, n38:1, n61:4 |
| larc_temporal | 3 | 100% | 100% | 100% | q16:1, q17:1, q18:1 |
| multi_document | 3 | 33% | 67% | 67% | q28:2, n42:1, n62:>20 |
| paraphrase | 8 | 50% | 100% | 100% | q13:1, n01:4, n08:1, n09:5, n14:2, n22:1, n34:1, n60:2 |
| partial_answer | 5 | 60% | 80% | 80% | q10:>20, n15:2, n29:1, n41:1, n47:1 |
| player_fact | 5 | 100% | 100% | 100% | q06:1, q25:1, q26:1, q27:1, n33:1 |
| rule_lookup | 12 | 67% | 100% | 100% | q01:1, q02:1, q14:1, q15:1, n02:2, n03:1, n04:1, n05:3, n07:1, n11:1, n12:5, n13:2 |
| rules | 1 | 0% | 0% | 0% | n32:>20 |
| sport_variant | 1 | 100% | 100% | 100% | n39:1 |
| supplier_level | 3 | 0% | 100% | 100% | n20:3, n23:2, n26:4 |
| tournament_format | 1 | 0% | 0% | 0% | n44:>20 |
| tournament_history | 7 | 57% | 86% | 100% | q07:1, n31:2, n35:1, n36:1, n37:1, n40:2, n43:10 |
| version_comparison | 1 | 0% | 100% | 100% | q03:2 |
| version_diff | 8 | 75% | 75% | 88% | q11:1, q12:1, n06:1, n10:1, n17:1, n18:1, n21:12, n25:>20 |
