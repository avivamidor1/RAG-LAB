"""Phase 0 corpus exploration: look at the data before chunking anything.

Run:  uv run python -m rag_lab.explore
"""

import json
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path

DOCS = Path(__file__).resolve().parents[2] / "data" / "processed" / "documents.jsonl"


def approx_tokens(text: str) -> int:
    return len(text) // 4  # rough English average; good enough for sizing


def pct(values: list[int], p: float) -> int:
    values = sorted(values)
    return values[min(len(values) - 1, int(p * len(values)))]


def shingles(text: str, n: int = 8) -> set[str]:
    """Overlapping n-word windows. Unlike lines, these ignore where the PDF wrapped."""
    words = re.findall(r"\w+", text.lower())
    return {" ".join(words[i : i + n]) for i in range(len(words) - n + 1)}


def main() -> None:
    docs = [json.loads(l) for l in open(DOCS)]
    by_src = defaultdict(list)
    for d in docs:
        by_src[d["source"]].append(d)

    print("== Size per source (tokens are approximate: chars / 4)")
    print(f"{'source':10} {'docs':>6} {'tokens':>10} {'median':>8} {'p90':>8} {'max':>9}")
    for src, ds in by_src.items():
        toks = [approx_tokens(d["text"]) for d in ds]
        print(f"{src:10} {len(ds):>6} {sum(toks):>10,} {int(statistics.median(toks)):>8,} "
              f"{pct(toks, .9):>8,} {max(toks):>9,}")
    total = sum(approx_tokens(d["text"]) for d in docs)
    print(f"{'TOTAL':10} {len(docs):>6} {total:>10,}")

    print("\n== Rulebook editions: how much text carries over year to year?")
    print("   (share of 8-word passages in the newer edition that also appear in the older one)")
    books = sorted(by_src["rulebook"], key=lambda d: d["metadata"]["year"])
    for old, new in zip(books, books[1:]):
        a, b = shingles(old["text"]), shingles(new["text"])
        print(f"   {old['metadata']['edition']} -> {new['metadata']['edition']}: "
              f"{len(a & b) / len(b):.0%} unchanged")

    if by_src["wikipedia"]:
        wiki = by_src["wikipedia"]
        print("\n== Wikipedia")
        types = Counter(d["metadata"]["infobox"].get("type", "(none)").lower() for d in wiki)
        print("   infobox types:", ", ".join(f"{t} {n}" for t, n in types.most_common(8)))
        cats = Counter(c for d in wiki for c in d["metadata"]["categories"])
        print("   top categories:", ", ".join(f"{c} ({n})" for c, n in cats.most_common(8)))
        off = [d["title"] for d in wiki if not any(
            "table tennis" in c.lower() for c in d["metadata"]["categories"])]
        print(f"   articles with no 'table tennis' category of their own: {len(off)} "
              f"(e.g. {', '.join(off[:6])})")

    if by_src["reddit"]:
        rd = by_src["reddit"]
        print("\n== Reddit")
        years = Counter(d["metadata"]["date"][:4] for d in rd)
        print("   threads per year:", ", ".join(f"{y}: {n}" for y, n in sorted(years.items())))
        flair = Counter(d["metadata"]["flair"] or "(none)" for d in rd)
        print("   flairs:", ", ".join(f"{f} {n}" for f, n in flair.most_common(8)))
        with_c = sum(1 for d in rd if d["metadata"]["num_comments_included"])
        print(f"   threads with comments included: {with_c}/{len(rd)}")

    print("\n== Exact duplicate texts:",
          sum(n - 1 for n in Counter(d["text"] for d in docs).values() if n > 1))


if __name__ == "__main__":
    main()
