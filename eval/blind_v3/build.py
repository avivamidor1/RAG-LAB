"""Build eval/blind_v3/questions.jsonl: the one-shot blind set for the H9 gate (v1.3 routing).

Written 2026-12-06 by two separate agents that saw only a seeded random corpus sample
(eval/blind_v3/sample, seed 20261206, excluding every doc of dev v2 and the test set) and the corpus:
writer A rulebook + LARC (b01-b26), writer B Wikipedia + Reddit (b27-b52). Neither saw LAB_NOTES,
results, code, the dev set or the test set. The sha256 is committed before the single gate run.

Run:  uv run python eval/blind_v3/build.py
      uv run python -m rag_lab.eval.check_gold eval/blind_v3/questions.jsonl
      uv run python eval/dev_v2/check_overlap.py eval/blind_v3/questions.jsonl
"""

import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent


def main() -> None:
    out = [json.loads(line) | {"set": "blind-v3"} for f in ("questions_a.jsonl", "questions_b.jsonl")
           for line in open(HERE / f) if line.strip()]
    ids = [q["id"] for q in out]
    if len(set(ids)) != len(ids):
        raise SystemExit(f"duplicate ids: {[i for i, n in Counter(ids).items() if n > 1]}")
    (HERE / "questions.jsonl").write_text("".join(json.dumps(q, ensure_ascii=False) + "\n" for q in out))
    print(f"{len(out)} questions -> eval/blind_v3/questions.jsonl")
    print("by primary source:", dict(Counter(q["sources"][0].split(":")[0] for q in out)))
    print("by answerability:", dict(Counter(q["answerability"] for q in out)))


if __name__ == "__main__":
    main()
