"""Build eval/questions_v2.jsonl = the dev set: v1 (q01-q30) + blind additions (n01-n62).

The additions were written 2026-12-03 by two separate agents that saw only a seeded random
corpus sample (eval/dev_v2/sample, seed 20261204, excluding every doc the dev and test sets
use) and the corpus itself: writer A rulebook + LARC (n01-n30), writer B Wikipedia + Reddit
(n31-n62). Four of writer A's LARC questions tested the same facts as test or v1 questions
(check_overlap.py) and were replaced; the originals are in dropped_overlap.jsonl.

Each question gets a `set` field: "v1" or "v2-blind", so results can be split by origin
(v1 was written by the system builder after seeing the data; the additions were not).

Run:  uv run python eval/dev_v2/build_v2.py
      uv run python -m rag_lab.eval.check_gold eval/questions_v2.jsonl
      uv run python eval/dev_v2/check_overlap.py eval/dev_v2/questions_new_a.jsonl eval/dev_v2/questions_new_b.jsonl
"""

import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
EVAL = HERE.parent
PARTS = [(EVAL / "questions_v1.jsonl", "v1"),
         (HERE / "questions_new_a.jsonl", "v2-blind"),
         (HERE / "questions_new_b.jsonl", "v2-blind")]


def primary_source(q: dict) -> str:
    return q["sources"][0].split(":")[0] if q["sources"] else "none"


def main() -> None:
    out = []
    for path, tag in PARTS:
        out += [json.loads(line) | {"set": tag} for line in open(path)]
    ids = [q["id"] for q in out]
    dupes = [i for i, n in Counter(ids).items() if n > 1]
    if dupes:
        raise SystemExit(f"duplicate ids: {dupes}")
    (EVAL / "questions_v2.jsonl").write_text("".join(json.dumps(q, ensure_ascii=False) + "\n" for q in out))
    print(f"{len(out)} questions -> eval/questions_v2.jsonl")
    print("by set:", dict(Counter(q["set"] for q in out)))
    print("by primary source:", dict(Counter(primary_source(q) for q in out)))
    print("by answerability:", dict(Counter(q["answerability"] for q in out)))


if __name__ == "__main__":
    main()
