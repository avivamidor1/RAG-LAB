"""Check that new dev questions don't test the same facts as the held-out test set (or v1).

If a dev question and a test question rest on the same evidence, tuning on dev leaks into the
test score. Rulebooks repeat most rules across 8 editions, so matching is by text, not doc id:
two questions overlap if any of their evidence snippets share an 8-word run (whitespace and
case ignored): that fails the check. Near-duplicate questions (word Jaccard >= 0.5) are only
flagged for review: v1 vs test shows they are usually one template about different facts
(q05 ~ t11: two different April 2026 LARC products; q07 ~ t22: two different Wikipedia events).

Prints only question ids, never test-set text, so the person building the system stays blind.

  uv run python eval/dev_v2/check_overlap.py eval/dev_v2/questions_new_a.jsonl eval/dev_v2/questions_new_b.jsonl
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REFERENCE = {"test": ROOT / "eval" / "holdout" / "questions_test.jsonl", "v1": ROOT / "eval" / "questions_v1.jsonl"}
SHINGLE = 8


def words(s: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", s.lower())


def shingles(snippets: list[str]) -> set[tuple[str, ...]]:
    out = set()
    for s in snippets:
        w = words(s)
        out |= {tuple(w[i:i + SHINGLE]) for i in range(max(1, len(w) - SHINGLE + 1))}
    return out


def jaccard(a: str, b: str) -> float:
    x, y = set(words(a)), set(words(b))
    return len(x & y) / len(x | y) if x | y else 0.0


def overlaps(new: list[dict], ref: list[dict]) -> list[tuple[str, str, str]]:
    found = []
    ref_sh = [(r["id"], shingles(r["evidence"] + [r["answer"]]), r["question"]) for r in ref]
    for q in new:
        sh = shingles(q["evidence"])
        for rid, rsh, rq in ref_sh:
            if sh & rsh:
                found.append((q["id"], rid, "shared evidence text"))
            elif jaccard(q["question"], rq) >= 0.5:
                found.append((q["id"], rid, "near-duplicate question"))
    return found


def main() -> None:
    new = [json.loads(line) for f in sys.argv[1:] for line in open(f)]
    within = overlaps(new, new)
    within = [(a, b, why) for a, b, why in within if a < b]
    bad = 0
    for name, path in REFERENCE.items():
        hits = overlaps(new, [json.loads(line) for line in open(path)])
        bad += sum(why == "shared evidence text" for _, _, why in hits) if name == "test" else 0
        print(f"vs {name}: {len(hits)} overlap(s)" + "".join(f"\n  {a} ~ {b} ({why})" for a, b, why in hits))
    print(f"within new: {len(within)} overlap(s)" + "".join(f"\n  {a} ~ {b} ({why})" for a, b, why in within))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
