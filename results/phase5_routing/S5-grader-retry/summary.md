# phase5_routing — S5-grader-retry

Index: `/Users/avivamidor/Desktop/projects/rag-lab/data/indexes/phase3_chunking/hdr-rb_sections-larc_rows-rd_windows-wk_windows-t400` (80,341 chunks, corpus `e0ca796ae73b`) · questions: `questions_v2.jsonl` (92) · git `da514e7+dirty`

## Retrieval (88 questions with locatable evidence; 4 excluded: q08, q30, n30, n45)

| metric | @1 | @3 | @5 | @10 | @20 |
|---|---|---|---|---|---|
| evidence hit rate | 58% | 80% | 86% | 89% | 91% |
| evidence recall | 52% | 74% | 80% | 85% | 87% |
| doc hit rate | 79% | 90% | 92% | 94% | 94% |
| doc recall | 59% | 74% | 82% | 88% | 90% |

- MRR@10 (evidence): **0.69**
- Reddit share of top-5 chunks: **32%**
- Tokens the generator reads in the top 5 (mean per question): **1611**
- Retrieval latency per question (warm, this machine): p50 **281 ms**, p95 343 ms; rerank p50 269 ms; graph overhead p50 2 ms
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
| paraphrase | 8 | 25% | 75% | 88% | q13:>20, n01:4, n08:2, n09:6, n14:2, n22:1, n34:1, n60:2 |
| partial_answer | 5 | 60% | 80% | 80% | q10:>20, n15:3, n29:1, n41:1, n47:1 |
| player_fact | 5 | 100% | 100% | 100% | q06:1, q25:1, q26:1, q27:1, n33:1 |
| rule_lookup | 12 | 83% | 100% | 100% | q01:1, q02:1, q14:1, q15:1, n02:2, n03:1, n04:1, n05:1, n07:1, n11:1, n12:1, n13:2 |
| rules | 1 | 0% | 100% | 100% | n32:2 |
| sport_variant | 1 | 100% | 100% | 100% | n39:1 |
| supplier_level | 3 | 0% | 100% | 100% | n20:3, n23:2, n26:4 |
| tournament_format | 1 | 100% | 100% | 100% | n44:1 |
| tournament_history | 7 | 57% | 86% | 100% | q07:1, n31:2, n35:1, n36:1, n37:1, n40:2, n43:11 |
| version_comparison | 1 | 0% | 100% | 100% | q03:3 |
| version_diff | 8 | 62% | 75% | 88% | q11:1, q12:1, n06:5, n10:1, n17:1, n18:1, n21:13, n25:>20 |

## Generation (1 run(s) x 92 questions)

- Answer score (correct=1, partial=0.5): **86%** (per run: 86%)
- Grounded answer score (points only for answers the judge found fully faithful to the sources; right-from-memory counts 0): **85%**
- correctness: correct 79%, partial 13%, wrong 8%
- faithfulness: faithful 98%, partially_faithful 2%
- citations: accurate 89%, none 9%, partially_accurate 2%
- Rule overrides of the LLM judge: 2 (n20, n43)
- Cost: $0.724 total (generation + judge + pipeline LLM calls). Generation latency p50 1.3s, max 3.5s

### Answer score by question type

| type | answers | score |
|---|---|---|
| community_advice | 10 | 95% |
| community_fact | 8 | 88% |
| community_opinion | 2 | 50% |
| equipment_table | 6 | 100% |
| false_premise | 4 | 88% |
| larc_temporal | 3 | 100% |
| multi_document | 4 | 75% |
| paraphrase | 8 | 81% |
| partial_answer | 5 | 90% |
| player_fact | 5 | 90% |
| rule_lookup | 12 | 92% |
| rules | 1 | 100% |
| sport_variant | 1 | 100% |
| supplier_level | 3 | 50% |
| tournament_format | 1 | 100% |
| tournament_history | 7 | 79% |
| unanswerable | 3 | 100% |
| version_comparison | 1 | 50% |
| version_diff | 8 | 75% |

### Retrieval vs generation (answers to questions with evidence, all runs)

| | answer correct | answer not correct |
|---|---|---|
| evidence in top-5 | 66 | 10 (generation problem) |
| evidence not in top-5 | 3 (correct anyway: check faithfulness) | 9 (retrieval problem) |

### Per question (correctness in each run)

| id | type | run 1 |
|---|---|---|
| q01 | rule_lookup | correct |
| q02 | rule_lookup | correct |
| q03 | version_comparison | partial |
| q04 | equipment_table | correct |
| q05 | equipment_table | correct |
| q06 | player_fact | correct |
| q07 | tournament_history | correct |
| q08 | multi_document | correct |
| q09 | community_opinion | correct |
| q10 | partial_answer | partial |
| q11 | version_diff | partial |
| q12 | version_diff | correct |
| q13 | paraphrase | wrong |
| q14 | rule_lookup | correct |
| q15 | rule_lookup | correct |
| q16 | larc_temporal | correct |
| q17 | larc_temporal | correct |
| q18 | larc_temporal | correct |
| q19 | community_advice | correct |
| q20 | community_advice | correct |
| q21 | community_advice | correct |
| q22 | community_advice | partial |
| q23 | community_fact | correct |
| q24 | community_fact | correct |
| q25 | player_fact | correct |
| q26 | player_fact | correct |
| q27 | player_fact | partial |
| q28 | multi_document | correct |
| q29 | false_premise | partial |
| q30 | unanswerable | correct |
| n01 | paraphrase | correct |
| n02 | rule_lookup | wrong |
| n03 | rule_lookup | correct |
| n04 | rule_lookup | correct |
| n05 | rule_lookup | correct |
| n06 | version_diff | partial |
| n07 | rule_lookup | correct |
| n08 | paraphrase | correct |
| n09 | paraphrase | partial |
| n10 | version_diff | correct |
| n11 | rule_lookup | correct |
| n12 | rule_lookup | correct |
| n13 | rule_lookup | correct |
| n14 | paraphrase | correct |
| n15 | partial_answer | correct |
| n16 | false_premise | correct |
| n17 | version_diff | correct |
| n18 | version_diff | correct |
| n19 | equipment_table | correct |
| n20 | supplier_level | wrong |
| n21 | version_diff | correct |
| n22 | paraphrase | correct |
| n23 | supplier_level | correct |
| n24 | equipment_table | correct |
| n25 | version_diff | wrong |
| n26 | supplier_level | partial |
| n27 | equipment_table | correct |
| n28 | equipment_table | correct |
| n29 | partial_answer | correct |
| n30 | unanswerable | correct |
| n31 | tournament_history | correct |
| n32 | rules | correct |
| n33 | player_fact | correct |
| n34 | paraphrase | correct |
| n35 | tournament_history | correct |
| n36 | tournament_history | correct |
| n37 | tournament_history | correct |
| n38 | false_premise | correct |
| n39 | sport_variant | correct |
| n40 | tournament_history | partial |
| n41 | partial_answer | correct |
| n42 | multi_document | partial |
| n43 | tournament_history | wrong |
| n44 | tournament_format | correct |
| n45 | unanswerable | correct |
| n46 | community_fact | correct |
| n47 | partial_answer | correct |
| n48 | community_advice | correct |
| n49 | community_opinion | wrong |
| n50 | community_fact | wrong |
| n51 | community_advice | correct |
| n52 | community_fact | correct |
| n53 | community_fact | correct |
| n54 | community_advice | correct |
| n55 | community_advice | correct |
| n56 | community_fact | correct |
| n57 | community_advice | correct |
| n58 | community_fact | correct |
| n59 | community_advice | correct |
| n60 | paraphrase | correct |
| n61 | false_premise | correct |
| n62 | multi_document | partial |
