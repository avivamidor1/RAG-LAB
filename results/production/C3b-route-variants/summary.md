# C3b: routing variants on dev v2, replayed from C3's saved Jev answers (free, post-hoc)

| variant | hit@5 | MRR | off-source / q (top 5) | better / worse vs C1 | hit@5 lost | hit@5 gained |
|---|---|---|---|---|---|---|
| C1 | 86.36% | 0.6946 | 0.41 | 0 / 0 (–) | – | – |
| hard | 78.41% | 0.6477 | 0.55 | 6 / 8 (p=0.79) | q23, q24, n14, n32, n39, n44, n56, n58 | q13 |
| edition | 86.36% | 0.6999 | 0.37 | 3 / 0 (p=0.25) | – | – |
| structured | 82.95% | 0.6772 | 0.39 | 5 / 4 (p=1.00) | n14, n32, n39, n44 | q13 |
| union | 85.23% | 0.6890 | 0.40 | 0 / 3 (p=0.25) | n14 | – |
| guard | 85.23% | 0.6954 | 0.28 | 2 / 1 (p=1.00) | n14 | – |

Top-1 rerank score, filtered minus unfiltered (a filter can only lower or keep it):
- right routes (72): median +0.00
- wrong routes (11): median -3.15
