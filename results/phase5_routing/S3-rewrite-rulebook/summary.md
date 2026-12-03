# phase5_routing — S3-rewrite-rulebook

Index: `/Users/avivamidor/Desktop/projects/rag-lab/data/indexes/phase3_chunking/hdr-rb_sections-larc_rows-rd_windows-wk_windows-t400` (80,341 chunks, corpus `e0ca796ae73b`) · questions: `questions_v2.jsonl` (92) · git `b9167ba+dirty`

## Retrieval (88 questions with locatable evidence; 4 excluded: q08, q30, n30, n45)

| metric | @1 | @3 | @5 | @10 | @20 |
|---|---|---|---|---|---|
| evidence hit rate | 58% | 77% | 85% | 89% | 91% |
| evidence recall | 52% | 72% | 79% | 85% | 87% |
| doc hit rate | 79% | 90% | 92% | 94% | 94% |
| doc recall | 59% | 74% | 82% | 88% | 90% |

- MRR@10 (evidence): **0.69**
- Reddit share of top-5 chunks: **33%**
- Tokens the generator reads in the top 5 (mean per question): **1614**
- Retrieval latency per question (warm, this machine): p50 **284 ms**, p95 347 ms; rerank p50 262 ms; query transform (LLM) p50 1629 ms; router (LLM) p50 776 ms; graph overhead p50 1 ms; query transforms $0.004; router $0.010
- Front-page chunks (rulebook/LARC cover, preamble) in the top 5: **14** of 460 slots
- Multi-document questions, evidence recall@5: q03 50%, q11 100%, q12 100%, q28 33%, n06 50%, n10 100%, n17 33%, n18 100%, n21 0%, n25 0%, n42 33%, n62 0%

### Evidence hit rate by question type

| type | n | @1 | @5 | @20 | first evidence rank per question |
|---|---|---|---|---|---|
| community_advice | 10 | 70% | 90% | 100% | q19:1, q20:1, q21:1, q22:1, n48:3, n51:1, n54:1, n55:3, n57:1, n59:9 |
| community_fact | 8 | 50% | 88% | 88% | q23:2, q24:1, n46:1, n50:>20, n52:3, n53:1, n56:5, n58:1 |
| community_opinion | 2 | 50% | 50% | 50% | q09:1, n49:>20 |
| equipment_table | 6 | 50% | 83% | 83% | q04:1, q05:1, n19:5, n24:2, n27:>20, n28:1 |
| false_premise | 4 | 25% | 75% | 75% | q29:>20, n16:2, n38:1, n61:4 |
| larc_temporal | 3 | 100% | 100% | 100% | q16:1, q17:1, q18:1 |
| multi_document | 3 | 33% | 67% | 67% | q28:2, n42:1, n62:>20 |
| paraphrase | 8 | 25% | 75% | 88% | q13:>20, n01:4, n08:2, n09:5, n14:8, n22:1, n34:1, n60:2 |
| partial_answer | 5 | 60% | 80% | 80% | q10:>20, n15:3, n29:1, n41:1, n47:1 |
| player_fact | 5 | 100% | 100% | 100% | q06:1, q25:1, q26:1, q27:1, n33:1 |
| rule_lookup | 12 | 83% | 92% | 100% | q01:1, q02:1, q14:1, q15:1, n02:7, n03:1, n04:1, n05:1, n07:1, n11:1, n12:1, n13:2 |
| rules | 1 | 0% | 100% | 100% | n32:2 |
| sport_variant | 1 | 100% | 100% | 100% | n39:1 |
| supplier_level | 3 | 0% | 100% | 100% | n20:3, n23:2, n26:4 |
| tournament_format | 1 | 100% | 100% | 100% | n44:1 |
| tournament_history | 7 | 57% | 86% | 100% | q07:1, n31:2, n35:1, n36:1, n37:1, n40:2, n43:11 |
| version_comparison | 1 | 0% | 100% | 100% | q03:3 |
| version_diff | 8 | 62% | 75% | 88% | q11:1, q12:1, n06:5, n10:1, n17:1, n18:1, n21:13, n25:>20 |
