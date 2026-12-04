"""Turn every raw source into one common document format.

One document = one logical unit a person would cite:
  rulebook / larc -> one edition (PDF), with page offsets for citations
  wikipedia       -> one article, sections kept as "## Heading" lines, infobox as metadata
  reddit          -> one thread (post + its comments)

No chunking happens here. Chunking is Phase 3, and it needs whole documents with
their structure intact so we can compare strategies on the same input.

Run:  uv run python -m rag_lab.ingestion.sources.normalize
Output: data/processed/documents.jsonl
"""

import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import mwparserfromhell
import pymupdf

from rag_lab.core.paths import ROOT

RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed" / "documents.jsonl"


# ---------------------------------------------------------------- PDFs

def _norm_line(line: str) -> str:
    return re.sub(r"\d+", "#", line.strip().lower())


def pdf_document(rec: dict) -> dict:
    """Extract text page by page and drop running headers/footers.

    A line that repeats on more than 30% of pages (after replacing digits, so
    "Page 12" == "Page 13") is a header or footer, not content.
    """
    doc = pymupdf.open(ROOT / rec["path"])
    pages = [p.get_text("text").splitlines() for p in doc]
    counts = Counter(n for lines in pages for n in {_norm_line(l) for l in lines if l.strip()})
    boilerplate = {n for n, c in counts.items() if c > 0.3 * len(pages) and len(pages) > 5}

    text, page_starts = "", []
    for lines in pages:
        page_starts.append(len(text))
        kept = [l.rstrip() for l in lines if l.strip() and _norm_line(l) not in boilerplate]
        text += "\n".join(kept) + "\n\n"

    title = {"rulebook": "ITTF Handbook / Statutes", "larc": "ITTF List of Authorised Racket Coverings"}
    return {
        "doc_id": f"{rec['source']}:{rec['edition']}",
        "source": rec["source"],
        "title": f"{title[rec['source']]} {rec['edition']}",
        "url": rec["url"],
        "text": text.strip(),
        "metadata": {
            "edition": rec["edition"], "year": rec["year"], "publisher": rec["publisher"],
            "n_pages": len(pages), "page_starts": page_starts,
            "removed_boilerplate_lines": len(boilerplate),
        },
    }


# ---------------------------------------------------------------- Wikipedia

DROP_SECTIONS = {"references", "external links", "see also", "notes", "further reading",
                 "bibliography", "sources", "citations", "footnotes"}


def _flag_text(tpl) -> str | None:
    """{{flagicon|CHN}} -> "CHN", {{flagathlete|Ma Long|CHN}} -> "Ma Long (CHN)".

    strip_code() deletes every template, which silently erases who won what
    ("Men: (Fan Zhendong, ...)" loses "China"). Flags carry meaning, so keep them.
    """
    raw_name = str(tpl.name).strip()
    if re.fullmatch(r"[A-Z]{3}", raw_name) and not tpl.params:  # {{CHN}}
        return raw_name
    name = raw_name.lower()
    if not (name.startswith(("flag", "#invoke:flag")) or name in {"ttf", "tta", "fb", "country"}):
        return None
    args = [p.value.strip_code().strip() for p in tpl.params if not p.showkey]
    args = [a for a in args if a]
    if not args:
        return ""
    if name.startswith("flagathlete") and len(args) >= 2:
        return f"{args[0]} ({args[1]})"
    return args[0]


def _plain(wikicode) -> str:
    for tpl in wikicode.filter_templates(recursive=True):
        text = _flag_text(tpl)
        if text is not None:
            try:
                # Pad with spaces: flags often sit right against a name in the
                # wikitext ("{{flagicon|CHN}}Wang Hao"), which glued "CHNWang".
                wikicode.replace(tpl, f" {text} " if text else "")
            except ValueError:
                pass
    for tag in wikicode.filter_tags(recursive=True):
        if str(tag.tag).lower() in ("ref", "gallery"):
            try:
                wikicode.remove(tag)
            except ValueError:
                pass
    text = wikicode.strip_code(normalize=True, collapse=True)
    text = re.sub(r"^(thumb|right|left|upright)\|.*$", "", text, flags=re.M)
    text = re.sub(r"\(\s*[,;–-]?\s*\)", "", text)  # "Adam Hmam ()" left by removed templates
    text = re.sub(r"[ \t]{2,}", " ", text)  # double spaces from the padding above
    text = re.sub(r" +([,.;:)])", r"\1", text)
    text = re.sub(r"\( +", "(", text)
    text = re.sub(r"^ +| +$", "", text, flags=re.M)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def wiki_document(page: dict) -> dict | None:
    code = mwparserfromhell.parse(page["wikitext"])
    if page["wikitext"].lstrip().upper().startswith("#REDIRECT"):
        return None

    infobox = {}
    for tpl in code.filter_templates(recursive=False):
        if str(tpl.name).strip().lower().startswith("infobox"):
            infobox["type"] = str(tpl.name).strip()[len("infobox"):].strip()
            for p in tpl.params:
                val = p.value.strip_code().strip()
                if val:
                    infobox[str(p.name).strip()] = val[:200]
            break

    parts = []
    for section in code.get_sections(flat=True, include_lead=True):
        headings = section.filter_headings(recursive=False)
        heading = headings[0].title.strip_code().strip() if headings else None
        if heading and heading.lower() in DROP_SECTIONS:
            continue
        for h in headings:
            section.remove(h)
        body = _plain(section)
        if body:
            parts.append(f"{'#' * headings[0].level} {heading}\n{body}" if heading else body)

    text = "\n\n".join(parts)
    if len(text) < 200:  # stubs and list pages with nothing left after cleaning
        return None
    return {
        "doc_id": f"wikipedia:{page['pageid']}",
        "source": "wikipedia",
        "title": page["title"],
        "url": page["url"],
        "text": text,
        "metadata": {
            "last_edited": page["last_edited"],
            "categories": re.findall(r"\[\[Category:([^\]|]+)", page["wikitext"]),
            "infobox": infobox,
        },
    }


# ---------------------------------------------------------------- Reddit

GONE = {"[deleted]", "[removed]", ""}


def _date(ts: int) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).date().isoformat()


def reddit_documents(posts_path: Path, comments_path: Path):
    comments = defaultdict(list)
    if comments_path.exists():
        with open(comments_path) as f:
            for line in f:
                c = json.loads(line)
                if (c.get("body") or "").strip() not in GONE:
                    comments[c["link_id"].removeprefix("t3_")].append(c)
        comments_from = min(c["created_utc"] for cs in comments.values() for c in cs)
    else:
        comments_from = None

    with open(posts_path) as f:
        for line in f:
            p = json.loads(line)
            body = (p.get("selftext") or "").strip()
            body = "" if body in GONE else body
            thread = sorted(comments.get(p["id"], []), key=lambda c: -(c.get("score") or 0))
            if not body and not thread:
                continue  # link/image post with no discussion: nothing to retrieve
            lines = [f"# {p['title']}", body] if body else [f"# {p['title']}"]
            for c in thread:
                lines.append(f"\n[comment, score {c.get('score')}] {c['body'].strip()}")
            yield {
                "doc_id": f"reddit:{p['id']}",
                "source": "reddit",
                "title": p["title"],
                "url": f"https://www.reddit.com/r/tabletennis/comments/{p['id']}/",
                "text": "\n".join(lines).strip(),
                "metadata": {
                    "date": _date(p["created_utc"]), "score": p.get("score"),
                    "flair": p.get("link_flair_text"), "num_comments_reported": p.get("num_comments"),
                    "num_comments_included": len(thread),
                    "comments_archived": comments_from is not None and p["created_utc"] >= comments_from,
                },
            }


# ---------------------------------------------------------------- main

def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    stats = Counter()
    with open(OUT, "w") as out:
        def emit(d):
            out.write(json.dumps(d, ensure_ascii=False) + "\n")
            stats[d["source"]] += 1
            stats[d["source"] + "_chars"] += len(d["text"])

        for line in open(RAW / "pdf_manifest.jsonl"):
            emit(pdf_document(json.loads(line)))

        wiki = RAW / "wikipedia" / "articles.jsonl"
        if wiki.exists():
            for line in open(wiki):
                d = wiki_document(json.loads(line))
                if d:
                    emit(d)
                else:
                    stats["wikipedia_dropped"] += 1

        posts = RAW / "reddit" / "posts.jsonl"
        if posts.exists():
            for d in reddit_documents(posts, RAW / "reddit" / "comments.jsonl"):
                emit(d)

    for src in ("rulebook", "larc", "wikipedia", "reddit"):
        print(f"{src:10} {stats[src]:>7} docs  {stats[src + '_chars'] / 1e6:7.1f}M chars")
    print(f"wikipedia dropped (redirects/stubs): {stats['wikipedia_dropped']}")
    print(f"-> {OUT}")


if __name__ == "__main__":
    main()
