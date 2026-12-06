# C6: served default dedupe=auto (route off) vs C1, dev v2, free

- dedupe on for 49/92 questions; skipped (edition/year/version cue) on 43

| arm | hit@5 | MRR | off-source / q |
|---|---|---|---|
| C1 | 86.36% | 0.6946 | 0.41 |
| auto | 87.50% | 0.6984 | 0.50 |

- better / worse vs C1: 2 / 0 (p=0.50)
- hit@5 lost: –; gained: n09
- changed ranks: n01 4→2, n09 6→4
