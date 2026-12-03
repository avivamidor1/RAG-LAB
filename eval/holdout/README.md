# Held-out test set — do not tune on it

`questions_test.jsonl`: 42 questions (t01–t42), written 2026-12-03 by a separate agent that
saw only the random corpus sample in `sample/` (drawn by `sample.py`, seed 20261203, with
v1's Reddit/Wikipedia docs excluded) and the corpus itself. It never saw the dev set
(`eval/questions_v1.jsonl`), LAB_NOTES, the code or any result.

- **Frozen:** sha256 `cc67970f341a46b585dd6465f5ecb41d2d8c5211e7298c0820eacbfe368dbc6a`. Every run
  records the file's hash in `config.json` (`questions_sha256`, first 12 chars `cc67970f341a`).
- **Usage rule:** once per phase, to *confirm* the winner chosen on the dev set. Never to choose
  between variants, never to tune a knob, never to design from its failures. Every use is logged
  in LAB_NOTES ("test-set use #N").
- `check_gold` passes 42/42 on corpus `e0ca796ae73b`.
