"""Draw the random corpus sample the held-out test set is written from (seeded, reproducible).

The question writer sees ONLY these excerpts (plus the corpus, to verify facts). It never
sees eval/questions_v1.jsonl, LAB_NOTES, results/ or src/. Reddit and Wikipedia docs used
by the dev set (v1) are excluded so the test set covers new documents; the 8 rulebooks and
4 LARC lists are too few to exclude, so their excerpts are random character windows.

Run:  uv run python eval/holdout/sample.py   -> eval/holdout/sample/*.txt + manifest.json  (the test sample)

The dev-set expansion uses the same generator with another seed, excluding the docs of
BOTH the dev set and the test set, so new dev questions come from documents the test set
doesn't use (rulebooks/LARC excepted; overlap is checked fact by fact afterwards):
  uv run python eval/holdout/sample.py --seed 20261204 --out eval/dev_v2/sample \
      --exclude eval/questions_v1.jsonl eval/holdout/questions_test.jsonl \
      --n rulebook=22 larc=16 wikipedia=24 reddit=28
"""

import argparse

import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "data" / "processed" / "documents.jsonl"
DEV = ROOT / "eval" / "questions_v1.jsonl"
OUT = Path(__file__).parent / "sample"
SEED = 20261203
# Over-sampled: the writer may skip excerpts with no good question in them.
N = {"rulebook": 14, "larc": 10, "wikipedia": 16, "reddit": 22}
WINDOW = {"rulebook": 5000, "larc": 3500}  # random window inside the long PDFs
MAX_CHARS = 7000  # whole doc for wikipedia/reddit, cut at this length


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--exclude", type=Path, nargs="+", default=[DEV], help="question files whose docs to skip")
    ap.add_argument("--n", nargs="+", default=[], metavar="SOURCE=N", help="override excerpt counts")
    args = ap.parse_args()
    n_by_source = N | {k: int(v) for k, v in (x.split("=") for x in args.n)}
    rng = random.Random(args.seed)
    dev_docs = {s for f in args.exclude for q in map(json.loads, open(f)) for s in q["sources"]}
    pools = {s: [] for s in n_by_source}
    for line in open(DOCS):
        d = json.loads(line)
        src, text = d["source"], d["text"]
        if src in ("wikipedia", "reddit"):
            if d["doc_id"] in dev_docs or len(text) < 1500:
                continue
            if src == "reddit" and not d["metadata"].get("num_comments_included"):
                continue  # threads without comments make thin questions
        pools[src].append({"doc_id": d["doc_id"], "title": d["title"], "text": text})

    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("*.txt"):
        f.unlink()
    manifest = []
    for src, n in n_by_source.items():
        for i in range(n):
            if src in WINDOW:  # several windows from the few long PDFs
                d = rng.choice(pools[src])
                w = WINDOW[src]
                start = rng.randrange(0, max(1, len(d["text"]) - w))
                start = d["text"].rfind("\n", 0, start) + 1  # begin on a line
                body = d["text"][start:start + w]
            else:
                d = pools[src].pop(rng.randrange(len(pools[src])))
                start, body = 0, d["text"][:MAX_CHARS]
            name = f"{src}_{i + 1:02d}.txt"
            (out / name).write_text(f"doc_id: {d['doc_id']}\ntitle: {d['title']}\nchar_start: {start}\n\n{body}\n")
            manifest.append({"file": name, "doc_id": d["doc_id"], "char_start": start, "chars": len(body)})
    (out / "manifest.json").write_text(json.dumps(
        {"seed": args.seed, "excluded": [str(f) for f in args.exclude], "excerpts": manifest}, indent=1))
    print(f"{len(manifest)} excerpts -> {out}")


if __name__ == "__main__":
    main()
