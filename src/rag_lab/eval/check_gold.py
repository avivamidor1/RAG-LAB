"""Check that every eval question's evidence still exists in the corpus.

Gold answers rot: a change to the cleaning code, a re-download, or a new edition
can remove or reword the passage a question depends on. Run this after every
change to ingestion, before trusting any eval score.

Evidence matching ignores whitespace differences (PDF line breaks), and searches
both the text and the metadata, since some answers live only in metadata.

Run:  uv run python -m rag_lab.eval.check_gold [eval/questions_v1.jsonl]
"""

import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DOCS = ROOT / "data" / "processed" / "documents.jsonl"


def squash(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def main() -> None:
    qpath = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "eval" / "questions_v1.jsonl"
    questions = [json.loads(l) for l in open(qpath)]
    needed = {s for q in questions for s in q["sources"]}

    docs = {}
    for line in open(DOCS):
        d = json.loads(line)
        if d["doc_id"] in needed:
            docs[d["doc_id"]] = {
                "text": squash(d["text"]),
                "meta": squash(json.dumps(d["metadata"], ensure_ascii=False)),
            }

    print(f"corpus {DOCS.name} sha256:{hashlib.sha256(DOCS.read_bytes()).hexdigest()[:12]}")
    failures = 0
    for q in questions:
        problems = [f"missing doc {s}" for s in q["sources"] if s not in docs]
        for snippet in q["evidence"]:
            needle = squash(snippet)
            where = [s for s in q["sources"] if s in docs and needle in docs[s]["text"]]
            where_meta = [s for s in q["sources"] if s in docs and needle in docs[s]["meta"]]
            if not where and not where_meta:
                problems.append(f"evidence not found: {snippet[:60]!r}")
            elif not where:
                problems.append(f"evidence only in metadata: {snippet[:60]!r}")
        for word in q.get("absent", []):  # unanswerable: prove the sources lack it
            found = [s for s in q["sources"] if s in docs and squash(word) in docs[s]["text"]]
            if found:
                problems.append(f"{word!r} unexpectedly present in {found}")
        hard = [p for p in problems if "only in metadata" not in p]
        status = "FAIL" if hard else ("WARN" if problems else "ok")
        failures += bool(hard)
        print(f"{status:4} {q['id']} [{q['type']}] " + ("; ".join(problems) if problems else ""))
    print(f"\n{len(questions) - failures}/{len(questions)} questions have their evidence in the corpus")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
