# Blind set v3: the one-shot H9 gate (v1.3 routing)

`questions.jsonl`: 52 questions (b01–b52), written 2026-12-06 by two separate agents that saw only the
seeded sample in `sample/` (`eval/holdout/sample.py --seed 20261206`, excluding every document of dev v2
and the test set) and the corpus. Writer A: rulebook + LARC (b01–b26). Writer B: Wikipedia + Reddit (b27–b52).
They never saw LAB_NOTES, results, code, dev or test. Built by `build.py`.

- **Frozen:** sha256 `da59027e9ac9303d4adf0ae5f88bd969359c453715fefe102bb6fff7da7635bb`, committed before the gate run.
- **Checks:** `check_gold` 52/52.
- **Overlap** (`eval/dev_v2/check_overlap.py`, plus the same check against dev v2):
  - The first draft shared evidence text with test (b12, b23), v1/dev (b21) and dev v2 (b08, b19,
    b20, b25), and nearly duplicated a dev question (b30).
  - The writers replaced all 8, given only the ids, never the other sets' text.
  - The final file shares no evidence with test, v1 or dev v2.
  - Left as is:
    - b21 ~ t14 is flagged as a near-duplicate question (same template, different evidence).
    - b09 ~ b10 and b48 ~ b51 share evidence within this set.
- **Usage:** the H9 gate runs on it once
  (`c5_h9_gate --run-name C5-h9-gate --sha256 da59027e9ac9303d4adf0ae5f88bd969359c453715fefe102bb6fff7da7635bb`). It is never used for tuning.
