"""Phase 3 chunkers: split each source along its own structure, and give every chunk a header.

Two rules hold for every chunker here:
1. A chunk is a character span [char_start, char_end) of the UNCHANGED document text.
   Cleanup skips ranges; it never rewrites text. Gold evidence spans stay valid.
2. Context lives in metadata, never in the span:
     header   "ITTF Statutes 2026 › The Laws of Table Tennis › 2.4 THE RACKET"
     display  optional readable rendering of the span (LARC 2026 has one table cell per
              line, so its raw text "Andro\\nForce 6\\n03-066\\nIn..." is rendered as a row)
   `embed_text()` = header + (display or text) is what gets embedded, indexed by BM25 and
   shown to the generator.

Sources and their structure (see LAB_NOTES "Phase 3 plan"):
  rulebook   ALL-CAPS section titles; rule numbers mostly lost in extraction
  larc       old (2016B-2018B): "03) ANDRO" supplier blocks + "041 Rasanter R47 In" rows;
             2026: one table cell per line, 8 cells per row, one row per colour
  reddit     "# title", post, then "[comment, score N] ..." blocks
  wikipedia  paragraphs, then a References / External links / Category tail
"""

import re
from bisect import bisect_left
from dataclasses import dataclass, field

from rag_lab.core.types import Chunk
from rag_lab.experiments.phases.phase3_chunking.windows import KEEP_METADATA, chunk_document, page_of, snap_to_words, token_windows

SEP = " › "
PIMPLES = {"In": "In (inverted)", "Out": "Out (pips-out)", "Long": "Long (long pips)", "Anti": "Anti (anti-spin)"}


# ------------------------------------------------------------------ shared helpers

def count_tokens(tokenizer, text: str) -> int:
    return len(tokenizer(text, add_special_tokens=False)["input_ids"]) if text else 0


class TokenMap:
    """Token offsets of one document, to count tokens in any character range without re-tokenizing."""

    def __init__(self, text: str, tokenizer):
        self.offsets = tokenizer(text, add_special_tokens=False, return_offsets_mapping=True)["offset_mapping"]
        self.starts = [s for s, _ in self.offsets]

    def span(self, a: int, b: int) -> tuple[int, int]:
        """Token index range [i, j) of tokens that start inside [a, b)."""
        return bisect_left(self.starts, a), bisect_left(self.starts, b)

    def count(self, a: int, b: int) -> int:
        i, j = self.span(a, b)
        return j - i


def lines_of(text: str, a: int = 0, b: int | None = None) -> list[tuple[int, int]]:
    """(start, end) of each line in text[a:b], newline excluded."""
    b = len(text) if b is None else b
    out, pos = [], a
    while pos < b:
        nl = text.find("\n", pos, b)
        end = b if nl == -1 else nl
        out.append((pos, end))
        pos = end + 1
    return out


def strip_span(text: str, a: int, b: int) -> tuple[int, int]:
    while a < b and text[a].isspace():
        a += 1
    while b > a and text[b - 1].isspace():
        b -= 1
    return a, b


def windows_in(a: int, b: int, tm: TokenMap, budget: int, overlap: int) -> list[tuple[int, int]]:
    """Cut one over-long range into token windows (Phase 1's method, inside the range)."""
    i0, i1 = tm.span(a, b)
    out = []
    for s, e in token_windows(i1 - i0, budget, min(overlap, budget - 1)):
        s, e = snap_to_words(i0 + s, i0 + e, tm.offsets)
        out.append((tm.offsets[s][0], tm.offsets[e - 1][1]))
    return out


def pack(units: list[tuple[int, int]], tm: TokenMap, budget: int, overlap: int) -> list[tuple[int, int]]:
    """Join consecutive units (character ranges) into spans of <= budget tokens, as evenly as possible.

    Greedy packing leaves a tiny last piece (399 + 19 tokens). So: find how many pieces greedy
    needs, then use the smallest budget that still needs no more pieces than that."""
    greedy = _pack(units, tm, budget, overlap)
    if len(greedy) < 2:
        return greedy
    total = sum(tm.count(a, b) for a, b in units)
    for target in range(-(-total // len(greedy)), budget, 4):
        balanced = _pack(units, tm, target, overlap)
        if len(balanced) <= len(greedy):
            return balanced
    return greedy


def _pack(units: list[tuple[int, int]], tm: TokenMap, budget: int, overlap: int) -> list[tuple[int, int]]:
    """Greedy: a unit over budget on its own is cut into token windows; units are never split otherwise."""
    out: list[tuple[int, int]] = []
    cur = None
    for a, b in units:
        if tm.count(a, b) > budget:
            if cur:
                out.append(cur)
                cur = None
            out += windows_in(a, b, tm, budget, overlap)
        elif cur and tm.count(cur[0], b) <= budget:
            cur = (cur[0], b)
        else:
            if cur:
                out.append(cur)
            cur = (a, b)
    if cur:
        out.append(cur)
    return out


@dataclass
class Piece:
    """A planned chunk: a span plus its context. Turned into a Chunk by `finish`."""
    start: int
    end: int
    header: str = ""
    kind: str = "text"
    display: str | None = None
    extra: dict = field(default_factory=dict)


def text_budget(cfg, header_tokens: int) -> int:
    return min(cfg.max_tokens, cfg.window_tokens - header_tokens)


# ------------------------------------------------------------------ rulebooks

CAPS = re.compile(r"^[A-Z0-9][A-Z0-9 ,.'’&()/:\-–]*$")
NUMBER_LINE = re.compile(r"^\d+(\.\d+)*\.?$")


def is_heading(line: str) -> bool:
    s = line.strip()
    letters = sum(c.isalpha() for c in s)
    return (letters >= 4 and len(s.split()) <= 12 and bool(CAPS.match(s))
            and not NUMBER_LINE.match(s) and s == s.upper())


def continues_heading(line: str) -> bool:
    """A wrapped title can put one short word per line ("REGULATIONS" / "FOR" / "WORLD,")."""
    s = line.strip()
    return any(c.isalpha() for c in s) and len(s.split()) <= 12 and bool(CAPS.match(s)) \
        and not NUMBER_LINE.match(s) and s == s.upper()


def norm_title(s: str) -> str:
    return re.sub(r"[^a-z]", "", s.lower())


def book_name(doc: dict) -> str:
    kind = "Statutes" if "Statutes" in doc["text"][:300] else "Handbook"
    return f"ITTF {kind} {doc['metadata'].get('edition', '')}".strip()


def find_headings(text: str) -> list[dict]:
    """ALL-CAPS title lines, joined when a title wraps (max 8 lines), with the rule number if
    it sits alone on the line above ("2.6" / "THE SERVICE")."""
    lines = lines_of(text)
    heads, i = [], 0
    while i < len(lines):
        if not is_heading(text[slice(*lines[i])]):
            i += 1
            continue
        j = i
        while j + 1 < len(lines) and j - i < 7 and continues_heading(text[slice(*lines[j + 1])]):
            j += 1
        title = " ".join(text[slice(*lines[k])].strip() for k in range(i, j + 1))
        start = lines[i][0]
        if i > 0 and NUMBER_LINE.match(text[slice(*lines[i - 1])].strip()):
            title = f"{text[slice(*lines[i - 1])].strip().rstrip('.')} {title}"
            start = lines[i - 1][0]
        title = re.sub(r"\s+", " ", title)
        numbered = bool(re.match(r"\d", title))
        # Unnumbered one-word caps lines are mostly glossary terms ("WADA", "ITTF.") or stray acronyms.
        if numbered or len(title.split()) > 1 or sum(c.isalpha() for c in title) >= 7 and not title.endswith("."):
            heads.append({"title": title, "start": start, "end": lines[j][1]})
        i = j + 1
    return heads


def contents_and_index(text: str, heads: list[dict]) -> tuple[list[tuple[int, int]], list[str]]:
    """Ranges to drop (contents list, back-of-book index) and the chapter names read from the contents.

    Contents: from each "CONTENTS" line near the start (first 3% or 5,000 characters) to the next heading.
    Index: from the first "Index" line in the last 10% to the end.
    """
    drop, chapters = [], []
    for m in re.finditer(r"(?m)^CONTENTS\s*$", text[: max(5000, len(text) * 3 // 100)]):
        nxt = next((h["start"] for h in heads if h["start"] > m.end()), len(text))
        drop.append((m.start(), nxt))
        ls = [text[a:b].strip() for a, b in lines_of(text, m.end(), nxt)]
        ls = [x for x in ls if x]
        for k, line in enumerate(ls[:-1]):  # a chapter entry is followed by its page number
            name = re.sub(r"^[\d.\s]+", "", line).strip()
            if re.fullmatch(r"\d+", ls[k + 1]) and sum(c.isalpha() for c in name) >= 4 \
                    and name.lower() not in ("page", "index") and name not in chapters:
                chapters.append(name)
    tail = int(len(text) * 0.9)
    m = re.compile(r"(?m)^Index\s*$").search(text, tail)
    if m:
        drop.append((m.start(), len(text)))
    return drop, chapters


def plan_rulebook(doc: dict, tm: TokenMap, cfg, tokenizer) -> tuple[list[Piece], dict]:
    text = doc["text"]
    book = book_name(doc)
    heads = find_headings(text)
    drop, chapter_names = contents_and_index(text, heads)
    chapter_keys = [norm_title(c) for c in chapter_names]

    def chapter_of(title: str, current: int) -> int | None:
        """Index of the chapter this heading opens, or None. Chapters come in contents order, so only
        the next two are candidates, and a numbered heading must carry a whole number ("2", not "1.77")."""
        num = re.match(r"^(\d+(?:\.\d+)*)\.?\s", title)
        if num and "." in num.group(1):
            return None
        key = norm_title(title)
        for k in range(current + 1, min(current + 3, len(chapter_keys))):
            if key.startswith(chapter_keys[k]) or len(key) >= 8 and chapter_keys[k].startswith(key):
                return k
        return None

    def dropped(pos: int) -> bool:
        return any(a <= pos < b for a, b in drop)

    heads = [h for h in heads if not dropped(h["start"])]
    # sections: [front page] + one per heading, each up to the next heading or dropped range
    bounds = sorted({0, len(text), *(h["start"] for h in heads), *(x for r in drop for x in r)})
    title_at = {h["start"]: h["title"] for h in heads}
    sections, chapter, current = [], "", -1
    for a, b in zip(bounds, bounds[1:]):
        if dropped(a):
            continue
        title = title_at.get(a)
        if title and (k := chapter_of(title, current)) is not None:
            current, chapter = k, chapter_names[k]
        a, b = strip_span(text, a, b)
        if b > a:
            sections.append({"start": a, "end": b, "title": title or "front page",
                             "chapter": chapter if title else "", "merged": []})

    # tiny sections (a chapter title with no text of its own, a one-line heading) join the next one
    merged = []
    for s in sections:
        if merged and tm.count(merged[-1]["start"], merged[-1]["end"]) < cfg.min_section_tokens \
                and merged[-1]["title"] != "front page":
            prev = merged.pop()
            s = {**s, "start": prev["start"], "merged": prev["merged"] + [prev["title"]]}
        merged.append(s)

    pieces = []
    for s in merged:
        same = norm_title(s["title"]).startswith(norm_title(s["chapter"]))  # the chapter's own opening section
        ch = norm_title(s["chapter"])
        titles = [t for t in s["merged"] if not (ch and norm_title(t).startswith(ch))] + [s["title"]]
        path = [book] + ([s["chapter"]] if s["chapter"] and not same else []) + [" + ".join(titles)]
        header = SEP.join(path) if cfg.headers else ""
        budget = text_budget(cfg, count_tokens(tokenizer, header))
        units = sentence_units(text, s["start"], s["end"])
        for a, b in pack(units, tm, budget, cfg.split_overlap):
            pieces.append(Piece(a, b, header, "front_page" if s["title"] == "front page" else "section",
                                extra={"section": s["title"], "chapter": s["chapter"], "merged": s["merged"]}))
    stats = {"headings": len(heads), "sections": len(sections), "after_merge": len(merged),
             "chapters_from_contents": chapter_names,
             "dropped": [{"start": a, "end": b, "chars": b - a, "starts_with": text[a:a + 30]} for a, b in drop]}
    return pieces, stats


def sentence_units(text: str, a: int, b: int) -> list[tuple[int, int]]:
    """Runs of lines ending where a sentence or clause ends (. ; :), or before a numbered line.
    PDF lines break mid-sentence; these are the natural places to cut a long section."""
    units, start = [], None
    lines = lines_of(text, a, b)
    for k, (s, e) in enumerate(lines):
        if start is None:
            start = s
        line = text[s:e].rstrip()
        nxt = text[slice(*lines[k + 1])].strip() if k + 1 < len(lines) else ""
        if line.endswith((".", ";", ":")) or NUMBER_LINE.match(nxt.split(" ")[0] if nxt else "x") or k + 1 == len(lines):
            u = strip_span(text, start, e)
            if u[1] > u[0]:
                units.append(u)
            start = None
    return units


# ------------------------------------------------------------------ LARC

SUPPLIER = re.compile(r"^(\d{1,3})\)\s*([A-Z0-9][^a-z]*)$")
ROW = re.compile(r"^(?:(\d{3})\s+)?(.+?)\s+(In|Out|Long|Anti)\s*$")
ROW_START = re.compile(r"^\d{3}\s+\S")
ANNEX = re.compile(r"^ANNEX:?\s*(.+)$")
BOILERPLATE = re.compile(r"^(LARC \(LIST|List published by|\s*E-mail:|INTERNATIONAL TABLE TENNIS FEDERATION|Update:"
                         r"|The racket coverings below|After this date|[!—_\- ]+$)")
CODE_2026 = re.compile(r"^\d{1,3}-\d{3}$")


def larc_validity(text: str) -> str:
    m = re.search(r"PERIOD OF VALIDITY:\s*([^|\n]+)", text) or re.search(r"N°\s*\S+\s*\|\s*(.+)", text)
    return m.group(1).strip().rstrip(".") if m else ""


def plan_larc(doc: dict, tm: TokenMap, cfg, tokenizer, mode: str) -> tuple[list[Piece], dict]:
    if "\nAppr. Code\n" in doc["text"]:
        rows, preamble_end, stats = parse_larc_2026(doc["text"])
    else:
        rows, preamble_end, stats = parse_larc_old(doc["text"])
    text, edition = doc["text"], doc["metadata"].get("edition", "")
    validity = larc_validity(text)
    issued = re.search(r"^(\d{2}) - (\w{3}) - (\d{4})$", text[:300], re.M)
    if issued:  # 2026: "08 - Apr - 2026", valid to the end of the year
        title = f"ITTF LARC {edition} (issued {' '.join(issued.groups())}, valid to 31 Dec {issued.group(3)})"
    else:
        title = f"ITTF LARC {edition}" + (f" (valid {validity})" if validity else "")

    pieces = []
    a, b = strip_span(text, 0, preamble_end)
    hdr = SEP.join([title, "preamble and legend"]) if cfg.headers else ""
    for s, e in pack(sentence_units(text, a, b), tm, text_budget(cfg, count_tokens(tokenizer, hdr)), cfg.split_overlap):
        pieces.append(Piece(s, e, hdr, "front_page"))

    if mode == "rows":
        for r in rows:
            hdr = SEP.join([title, r["group"]] + ([r["status"]] if r["status"] else [])) if cfg.headers else ""
            pieces.append(Piece(r["start"], r["end"], hdr, "larc_row", display=r["display"],
                                extra={"group": r["group"], "status": r["status"]}))
    else:  # suppliers: consecutive rows of one supplier (and status), packed to the budget
        groups: list[list[dict]] = []
        for r in rows:
            if groups and (groups[-1][0]["group"], groups[-1][0]["status"]) == (r["group"], r["status"]):
                groups[-1].append(r)
            else:
                groups.append([r])
        for g in groups:
            hdr = SEP.join([title, g[0]["group"]] + ([g[0]["status"]] if g[0]["status"] else [])) if cfg.headers else ""
            budget = text_budget(cfg, count_tokens(tokenizer, hdr))
            batch: list[dict] = []
            for r in g + [None]:
                display = "\n".join(x["display"] for x in batch + ([r] if r else []))
                if batch and (r is None or count_tokens(tokenizer, display) > budget):
                    pieces.append(Piece(batch[0]["start"], batch[-1]["end"], hdr, "larc_supplier",
                                        display="\n".join(x["display"] for x in batch),
                                        extra={"group": g[0]["group"], "status": g[0]["status"], "rows": len(batch)}))
                    batch = []
                if r:
                    batch.append(r)
    stats.update({"rows": len(rows), "validity": validity})
    return pieces, stats


def parse_larc_old(text: str) -> tuple[list[dict], int, dict]:
    """2016B-2018B: supplier lines, then rows; rows may continue after a page header; an ANNEX
    at the end lists coverings that are only valid until a date (withdrawn)."""
    lines = lines_of(text)
    first = next((i for i, (a, b) in enumerate(lines) if SUPPLIER.match(text[a:b].strip())), len(lines))
    preamble_end = lines[first][0] if first < len(lines) else len(text)
    rows, supplier, status, skipped = [], "", "", 0
    attachable = False  # may a stray line continue the previous row? (no boilerplate in between)
    after_supplier = None  # (number, name) right after a supplier line: its name may wrap
    for a, b in lines[first:]:
        raw = text[a:b]
        s = raw.strip()
        if not s:
            continue
        if after_supplier and s == s.upper() and not ROW.match(s) and not ROW_START.match(s):
            no, name = after_supplier  # "118) DER-" / "MATERIALSPEZIALIST"
            name = name + s if name.endswith("-") else f"{name} {s}"
            supplier, after_supplier = f"{name} (supplier {no})", (no, name)
            continue
        after_supplier = None
        if rows and rows[-1]["pimple"] is None and attachable and raw[:1].isspace() and (m := ROW.match(s)) \
                and not m.group(1):
            rows[-1].update(end=b, product=f"{rows[-1]['product']} {m.group(2).strip()}", pimple=m.group(3))
            continue  # wrapped row: "046 Hexer Powergrip" / "       SFX      In"
        if m := SUPPLIER.match(s):
            supplier, attachable = f"{m.group(2).strip()} (supplier {m.group(1)})", False
            after_supplier = (m.group(1), m.group(2).strip())
        elif m := ANNEX.match(s):
            status, attachable = f"withdrawn: {m.group(1).strip().lower()}", False
        elif BOILERPLATE.match(s):
            attachable = False
        elif (m := ROW.match(s)) or ROW_START.match(s):
            code, product, pimple = (m.group(1), m.group(2), m.group(3)) if m else (s[:3], s[4:].strip(), None)
            rows.append({"start": a, "end": b, "code": code, "product": product.strip(), "pimple": pimple,
                         "group": supplier, "status": status})
            attachable = True
        elif attachable and rows:
            rows[-1]["end"] = b  # wrapped row or footnote under it
            if rows[-1]["pimple"] is None and (m := re.search(r"\b(In|Out|Long|Anti)\s*$", s)):
                rows[-1]["pimple"] = m.group(1)
        else:
            skipped += 1
    for r in rows:
        parts = ([f"code {r['code']}"] if r["code"] else []) + [r["product"]]
        parts.append(f"pimple type {PIMPLES.get(r['pimple'], r['pimple'] or 'not given')}")
        r["display"] = " | ".join(parts)
    return rows, preamble_end, {"format": "old", "skipped_lines": skipped}


def parse_larc_2026(text: str) -> tuple[list[dict], int, dict]:
    """2026: after a header row, 8 cells per row, one per line:
    brand, product, code, pimple type, top-sheet colour, sponge colour, expires on, OX version.
    Rows that differ only by colour are merged into one."""
    lines = lines_of(text)
    cell = [text[a:b].strip() for a, b in lines]
    hdr = next((i for i in range(len(cell) - 1) if cell[i] == "Brand" and cell[i + 1] == "Product"), None)
    preamble_end = lines[hdr][0] if hdr is not None else 0
    raw = []
    i = (hdr or 0) + 2
    while i + 5 < len(cell):
        if CODE_2026.match(cell[i]) and cell[i + 1] in PIMPLES and i >= 2:
            raw.append({"start": lines[i - 2][0], "end": lines[i + 5][1], "brand": cell[i - 2], "product": cell[i - 1],
                        "code": cell[i], "pimple": cell[i + 1], "top": [cell[i + 2]], "sponge": [cell[i + 3]],
                        "expires": cell[i + 4], "ox": cell[i + 5]})
            i += 6
        else:
            i += 1
    rows: list[dict] = []
    for r in raw:
        p = rows[-1] if rows else None
        if p and (p["brand"], p["product"], p["code"]) == (r["brand"], r["product"], r["code"]):
            p["end"] = r["end"]
            p["top"] += [c for c in r["top"] if c not in p["top"]]
            p["sponge"] += [c for c in r["sponge"] if c not in p["sponge"]]
        else:
            rows.append(r)
    for r in rows:
        r["group"], r["status"] = r["brand"], ""
        r["display"] = " | ".join([r["brand"], r["product"], f"code {r['code']}", f"pimple type {PIMPLES[r['pimple']]}",
                                   f"top sheet {', '.join(r['top'])}", f"sponge {', '.join(r['sponge'])}",
                                   f"OX version {r['ox']}"] + ([f"expires {r['expires']}"] if r["expires"] not in ("-", "") else []))
    return rows, preamble_end, {"format": "2026", "raw_rows": len(raw)}


# ------------------------------------------------------------------ reddit, wikipedia

COMMENT = re.compile(r"\n\s*\n(?=\[comment, score)")
WIKI_TAIL = re.compile(r"\n(References|External links|See also|Notes|Further reading|Bibliography)\s*\n|\nCategory:")


def plan_reddit(doc: dict, tm: TokenMap, cfg, tokenizer) -> list[Piece]:
    text, m = doc["text"], doc["metadata"]
    hdr = ""
    if cfg.headers:
        hdr = SEP.join(["Reddit r/tabletennis", f'thread "{doc["title"]}"', m.get("date") or "undated"]
                       + ([f"flair {m['flair']}"] if m.get("flair") else []))
    cuts = [0] + [x.end() for x in COMMENT.finditer(text)] + [len(text)]
    units = [u for a, b in zip(cuts, cuts[1:]) if (u := strip_span(text, a, b))[1] > u[0]]
    budget = text_budget(cfg, count_tokens(tokenizer, hdr))
    return [Piece(a, b, hdr, "reddit") for a, b in pack(units, tm, budget, cfg.split_overlap)]


def plan_wikipedia(doc: dict, tm: TokenMap, cfg, tokenizer) -> tuple[list[Piece], dict]:
    text = doc["text"]
    m = WIKI_TAIL.search(text)
    end = m.start() if m else len(text)
    hdr = SEP.join(["Wikipedia", doc["title"]]) if cfg.headers else ""
    cuts = [0] + [x.end() for x in re.finditer(r"\n\s*\n", text[:end])] + [end]
    units = [u for a, b in zip(cuts, cuts[1:]) if (u := strip_span(text, a, b))[1] > u[0]]
    budget = text_budget(cfg, count_tokens(tokenizer, hdr))
    pieces = [Piece(a, b, hdr, "wikipedia") for a, b in pack(units, tm, budget, cfg.split_overlap)]
    return pieces, {"tail_chars_dropped": len(text) - end}


def default_header(doc: dict) -> str:
    """Header for sources chunked as plain windows."""
    m, src = doc["metadata"], doc["source"]
    if src == "rulebook":
        return book_name(doc)
    if src == "larc":
        return f"ITTF LARC {m.get('edition', '')}"
    if src == "reddit":
        return SEP.join(["Reddit r/tabletennis", f'thread "{doc["title"]}"', m.get("date") or "undated"]
                        + ([f"flair {m['flair']}"] if m.get("flair") else []))
    return SEP.join(["Wikipedia", doc["title"]])


# ------------------------------------------------------------------ entry point

def chunk_doc(doc: dict, cfg, tokenizer) -> tuple[list[Chunk], dict]:
    """Chunk one document with the chunker the config picks for its source. Returns (chunks, stats)."""
    src = doc["source"]
    mode = getattr(cfg, src, "windows")
    if mode == "windows":
        hdr = default_header(doc) if cfg.headers else ""
        h = count_tokens(tokenizer, hdr)
        chunks = chunk_document(doc, tokenizer, cfg.window_tokens - h, cfg.window_overlap)
        for c in chunks:
            if hdr:
                c.metadata.update({"header": hdr, "header_tokens": h})
            c.metadata["kind"] = "window"
        return chunks, {}

    tm = TokenMap(doc["text"], tokenizer)
    stats = {}
    if src == "rulebook":
        pieces, stats = plan_rulebook(doc, tm, cfg, tokenizer)
    elif src == "larc":
        pieces, stats = plan_larc(doc, tm, cfg, tokenizer, mode)
    elif src == "reddit":
        pieces = plan_reddit(doc, tm, cfg, tokenizer)
    else:
        pieces, stats = plan_wikipedia(doc, tm, cfg, tokenizer)
    return finish(doc, pieces, tm, tokenizer), stats


def finish(doc: dict, pieces: list[Piece], tm: TokenMap, tokenizer) -> list[Chunk]:
    meta = {k: v for k, v in doc.get("metadata", {}).items() if k in KEEP_METADATA}
    page_starts = doc.get("metadata", {}).get("page_starts")
    header_tokens: dict[str, int] = {}
    chunks = []
    for i, p in enumerate(pieces):
        m = dict(meta, kind=p.kind, **p.extra)
        if p.header:
            if p.header not in header_tokens:
                header_tokens[p.header] = count_tokens(tokenizer, p.header)
            m.update(header=p.header, header_tokens=header_tokens[p.header])
        if p.display is not None:
            m["display"] = p.display
        if page_starts:
            m["page_start"] = page_of(p.start, page_starts)
            m["page_end"] = page_of(max(p.start, p.end - 1), page_starts)
        n = count_tokens(tokenizer, p.display) if p.display is not None else tm.count(p.start, p.end)
        chunks.append(Chunk(chunk_id=f"{doc['doc_id']}#c{i}", doc_id=doc["doc_id"], source=doc["source"],
                            title=doc["title"], text=doc["text"][p.start:p.end], char_start=p.start,
                            char_end=p.end, n_tokens=n, metadata=m))
    return chunks


def body_text(chunk: Chunk) -> str:
    return chunk.metadata.get("display") or chunk.text


def embed_text(chunk: Chunk) -> str:
    """What is embedded, indexed by BM25 and shown to the generator."""
    h = chunk.metadata.get("header")
    return f"{h}\n\n{body_text(chunk)}" if h else body_text(chunk)
