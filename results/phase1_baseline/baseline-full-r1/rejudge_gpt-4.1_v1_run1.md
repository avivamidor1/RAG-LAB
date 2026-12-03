# Re-judge: baseline-full-r1 run 1 with gpt-4.1

Cost: $0.183. Rule overrides: q01, q04, q09, q11, q12, q16, q17

Agreement with hand grades (`hand_grades.jsonl`, hand score 63%):

| judge | score | agrees | more lenient than hand | stricter than hand |
|---|---|---|---|---|
| gpt-4.1-mini-2025-04-14 (original) | 93% | 19/30 | q01, q02, q04, q09, q10, q11, q12, q16, q17, q22, q29 | – |
| gpt-4.1-mini-2025-04-14 + rules | 70% | 26/30 | q02, q10, q22, q29 | – |
| gpt-4.1 | 85% | 22/30 | q01, q04, q09, q11, q12, q16, q17 | q27 |
| gpt-4.1 + rules | 62% | 29/30 | – | q27 |

### Where gpt-4.1 + rules disagrees with the hand grade

- **q27** hand=correct, judge=partial: The answer correctly states that Jenny Hung became the first player from Oceania to win an ITTF Junior Circuit Singles title at the 2009 Australian Junior Open, which is a key fact from the gold answer. However, it omits that she was also the first New Zealander to achieve this, which is another key fact. The claim is fully supported by [S1], and the citation is accurate.

gpt-4.1 faithfulness: faithful 28, partially_faithful 1, unfaithful 1

gpt-4.1 citations: accurate 25, none 3, partially_accurate 1, inaccurate 1
