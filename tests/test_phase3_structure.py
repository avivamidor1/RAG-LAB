import pytest

from rag_lab.core.types import Chunk, RetrievedChunk
from rag_lab.eval.metrics import context_tokens, is_front_page
from rag_lab.experiments.phases.phase1_baseline.chunking import chunk_document as phase1_chunk_document
from rag_lab.experiments.phases.phase3_chunking.config import Phase3Config
from rag_lab.experiments.phases.phase3_chunking.generation import build_messages
from rag_lab.experiments.phases.phase3_chunking.structure import (
    TokenMap, chunk_doc, contents_and_index, embed_text, find_headings, pack, parse_larc_2026, parse_larc_old,
)
from tests.conftest import make_doc


def sentences(word: str, n: int) -> str:
    """n lines of 'word word word word.' (5 tokens each with the word tokenizer)."""
    return "".join(f"{word} {word} {word} {word}.\n" for _ in range(n))


BOOK = (
    "The International Table Tennis Federation\nStatutes\n2026\nWith 227 member Associations.\n\n"
    "CONTENTS\nPage\n1\nConstitution\n9\n2\nThe Laws of Table Tennis\n39\n"
    "This is the clean version.\n\n"
    "1\nCONSTITUTION\n1.1\nCITATION\n" + sentences("cite", 12)
    + "1.25\nROLE\n" + sentences("role", 12)
    + "WADA\nthe World Anti-Doping Agency.\n"
    + "2\nTHE LAWS\nOF TABLE TENNIS\n2.1\nTHE TABLE\n" + sentences("table", 12)
    + "2.12\nA MATCH\nbest of games.\n"
    + "2.13\nTHE ORDER OF SERVING\n" + sentences("serve", 12)
    + "2.4\nTHE RACKET\n" + sentences("racket", 40)
)
BOOK += "\n" * (len(BOOK) // 8) + "Index\nA\nAccounts\n1.98\n"  # the back-of-book index, in the last 10%


def book_doc():
    return make_doc(BOOK, doc_id="rulebook:2026", source="rulebook", edition="2026", year=2026)


def cfg(**kw):
    return Phase3Config(**{"max_tokens": 60, "window_tokens": 120, "min_section_tokens": 10, **kw})


def check_spans(doc, chunks):
    for c in chunks:
        assert doc["text"][c.char_start:c.char_end] == c.text  # rule 1: a chunk is a span of the unchanged doc
        assert c.text == c.text.strip()
        if c.metadata.get("header"):
            assert embed_text(c).startswith(c.metadata["header"] + "\n\n")


# ------------------------------------------------------------------ rulebook

def test_headings_join_wrapped_titles_take_the_number_and_skip_glossary_terms():
    titles = [h["title"] for h in find_headings(BOOK)]
    assert "2 THE LAWS OF TABLE TENNIS" in titles  # number line + title wrapped over two lines
    assert "1.25 ROLE" in titles  # short, but numbered
    assert "WADA" not in titles  # unnumbered one-word caps line = glossary term
    assert "2.4 THE RACKET" in titles


def test_contents_and_index_are_dropped_and_chapters_read_from_contents():
    drop, chapters = contents_and_index(BOOK, find_headings(BOOK))
    assert chapters == ["Constitution", "The Laws of Table Tennis"]  # not "This is the clean version."
    starts = [BOOK[a:a + 8] for a, _ in drop]
    assert starts == ["CONTENTS", "Index\nA\n"]
    assert drop[-1][1] == len(BOOK)


def test_rulebook_sections_headers_and_merges(tok):
    doc = book_doc()
    chunks, stats = chunk_doc(doc, cfg(), tok)
    check_spans(doc, chunks)
    headers = [c.metadata["header"] for c in chunks]
    assert chunks[0].metadata["kind"] == "front_page" and "227 member" in chunks[0].text
    assert "ITTF Statutes 2026 › Constitution › 1.1 CITATION" in headers
    assert "ITTF Statutes 2026 › The Laws of Table Tennis › 2.12 A MATCH + 2.13 THE ORDER OF SERVING" in headers
    assert not any("CONTENTS" in c.text or "Accounts" in c.text for c in chunks)
    racket = [c for c in chunks if c.metadata["section"] == "2.4 THE RACKET"]
    assert len(racket) == 4  # 200 tokens, budget 60: split, every part keeps the section header
    assert all(c.n_tokens <= 60 for c in chunks)
    sizes = [c.n_tokens for c in racket]
    assert max(sizes) - min(sizes) <= 20  # balanced, not 60/60/60/25


def test_headers_off_gives_the_same_spans_without_headers(tok):
    doc = book_doc()
    with_h, _ = chunk_doc(doc, cfg(), tok)
    without, _ = chunk_doc(doc, cfg(headers=False), tok)
    assert all("header" not in c.metadata for c in without)
    assert embed_text(without[1]) == without[1].text
    assert {c.metadata["section"] for c in with_h} == {c.metadata["section"] for c in without}


# ------------------------------------------------------------------ packing

def test_pack_respects_budget_balances_and_windows_long_units(tok):
    text = "a b c d e.\n" * 9 + ("x " * 30).strip()  # 9 units of 6 tokens, then one 30-token unit
    tm = TokenMap(text, tok)
    units = [(i * 11, i * 11 + 10) for i in range(9)] + [(99, len(text))]
    out = pack(units[:9], tm, budget=20, overlap=2)
    sizes = [tm.count(a, b) for a, b in out]
    assert len(out) == 3 and max(sizes) - min(sizes) <= 6  # 54 tokens: 18/18/18, not 18/18/18 with a tail
    long = pack(units[9:], tm, budget=12, overlap=2)
    assert len(long) == 3 and all(tm.count(a, b) <= 12 for a, b in long)


# ------------------------------------------------------------------ LARC

LARC_OLD = (
    "PERIOD OF VALIDITY: 1 October 2018 - 30 June 2019\nLEGEND\n“In”, “Out” is the pimple type.\n"
    "01) Supplier number, may appear in the rubber mould.\n"
    "03) ANDRO\n028 Hexer Pips 44         Out\n041 Rasanter R47         In\n046 Hexer Powergrip\n"
    "       SFX                      In\nClassic                       Out\n"
    "LARC (LIST OF AUTHORISED RACKET COVERINGS) N° 2018B  |  1 OCT 2018 - 30 JUN 2019\n"
    "047 Rasant Turbo         In\n118) DER-\nMATERIALSPEZIALIST\n001 Nightmare           Anti\n"
    "List published by the: INTERNATIONAL TABLE TENNIS FEDERATION (ITTF)\n"
    "The racket coverings below are only valid until 31 December 2018.\n"
    "ANNEX: RACKET COVERINGS ONLY VALID UNTIL 31 DEC 2018\n21) DONIC\n009 Twister LB            Out\n"
)


def test_old_larc_rows_suppliers_wraps_and_annex():
    rows, preamble_end, stats = parse_larc_old(LARC_OLD)
    assert LARC_OLD[:preamble_end].endswith("rubber mould.\n")  # the legend's "01) Supplier..." is not a supplier
    got = {r["product"]: (r["code"], r["pimple"], r["group"], r["status"]) for r in rows}
    assert got["Hexer Pips 44"] == ("028", "Out", "ANDRO (supplier 03)", "")
    assert got["Hexer Powergrip SFX"][1] == "In"  # wrapped row joined, not a separate "SFX" row
    assert got["Classic"][0] is None  # older rows have no code
    assert got["Rasant Turbo"][2] == "ANDRO (supplier 03)"  # supplier continues after a page header
    assert got["Nightmare"][2] == "DER-MATERIALSPEZIALIST (supplier 118)"  # wrapped supplier name
    assert got["Twister LB"][3].startswith("withdrawn: racket coverings only valid until 31 dec 2018")
    r47 = next(r for r in rows if r["product"] == "Rasanter R47")
    assert r47["display"] == "code 041 | Rasanter R47 | pimple type In (inverted)"
    assert len(rows) == 7


@pytest.mark.parametrize("mode", ["rows", "suppliers"])
def test_larc_chunks(tok, mode):
    doc = make_doc(LARC_OLD, doc_id="larc:2018B", source="larc", edition="2018B")
    chunks, _ = chunk_doc(doc, cfg(larc=mode, max_tokens=100), tok)  # room for a whole supplier block
    check_spans(doc, chunks)
    assert chunks[0].metadata["kind"] == "front_page"
    r47 = next(c for c in chunks if "Rasanter R47" in c.text)
    assert r47.metadata["header"] == "ITTF LARC 2018B (valid 1 October 2018 - 30 June 2019) › ANDRO (supplier 03)"
    assert "pimple type In (inverted)" in embed_text(r47)
    if mode == "rows":
        assert r47.text == "041 Rasanter R47         In"  # the gold evidence span, exactly
        assert len(chunks) == 1 + 7
    else:
        assert r47.metadata["rows"] == 5 and "Hexer Pips 44" in r47.metadata["display"]
        donic = next(c for c in chunks if "Twister" in c.text)
        assert "withdrawn" in donic.metadata["header"]


LARC_2026 = (
    "LARC (List of authorized racket coverings)\n08 - Apr - 2026\nPERIOD OF VALIDITY: until 31st December.\n"
    "Brand\nProduct\nAppr. Code\nPimple\nType\nTop Sheet\nColors\nSponge Colors\nExpires On\nOx\nVersion\n"
    "Andro\nForce 6\n03-066\nIn\nBlack\norange\n-\nNo\n"
    "Andro\nForce 6\n03-066\nIn\nRed\norange\n-\nNo\n"
    "Der Materialspezialist\nHallucination\n118-044\nLong\nBlack\nred\n-\nYes\n"
)


def test_larc_2026_rows_merge_colours_and_render_readably(tok):
    rows, preamble_end, _ = parse_larc_2026(LARC_2026)
    assert LARC_2026[preamble_end:].startswith("Brand\n")
    assert len(rows) == 2
    assert rows[0]["display"] == ("Andro | Force 6 | code 03-066 | pimple type In (inverted) | top sheet Black, Red "
                                  "| sponge orange | OX version No")
    doc = make_doc(LARC_2026, doc_id="larc:2026-04", source="larc", edition="2026-04")
    chunks, _ = chunk_doc(doc, cfg(), tok)
    check_spans(doc, chunks)
    force6 = chunks[1]
    assert "Force 6\n03-066\nIn" in force6.text  # q04's gold evidence span is inside the chunk
    assert force6.metadata["header"] == "ITTF LARC 2026-04 (issued 08 Apr 2026, valid to 31 Dec 2026) › Andro"


# ------------------------------------------------------------------ reddit, wikipedia, windows

def test_reddit_comments_are_packed_whole(tok):
    comments = "".join(f"\n\n[comment, score {i}] " + "word " * 20 for i in range(6))
    doc = make_doc("# Thanks TT community\nMy new setup." + comments, doc_id="reddit:x", source="reddit",
                   date="2024-01-08", flair="Equipment")
    doc["title"] = "Thanks TT community"
    chunks, _ = chunk_doc(doc, cfg(reddit="comments"), tok)
    check_spans(doc, chunks)
    assert len(chunks) > 1
    for c in chunks[1:]:
        assert c.text.startswith("[comment, score")  # boundaries fall between comments
    assert chunks[1].metadata["header"] == 'Reddit r/tabletennis › thread "Thanks TT community" › 2024-01-08 › flair Equipment'


def test_wikipedia_clean_drops_the_tail(tok):
    text = "Para one is here.\n\nPara two is here.\n\nReferences\n\nExternal links\nCategory:Living people"
    doc = make_doc(text, doc_id="wikipedia:1", source="wikipedia")
    chunks, stats = chunk_doc(doc, cfg(wikipedia="clean"), tok)
    check_spans(doc, chunks)
    assert chunks[-1].text.endswith("Para two is here.") and stats["tail_chars_dropped"] > 0
    assert chunks[0].metadata["header"] == "Wikipedia › T"


def test_windows_without_headers_reproduce_phase1(tok):
    text = " ".join(f"word{i}," for i in range(300))
    doc = make_doc(text, doc_id="wikipedia:1", source="wikipedia")
    p3, _ = chunk_doc(doc, cfg(headers=False), tok)
    p1 = phase1_chunk_document(doc, tok, 120, 64)
    assert [(c.char_start, c.char_end) for c in p3] == [(c.char_start, c.char_end) for c in p1]


def test_windows_with_headers_shrink_by_the_header_length(tok):
    doc = make_doc(" ".join(f"word{i}," for i in range(300)), doc_id="wikipedia:1", source="wikipedia")
    chunks, _ = chunk_doc(doc, cfg(), tok)
    h = chunks[0].metadata["header_tokens"]  # "Wikipedia › T" = 3 tokens
    assert h == 3 and all(c.n_tokens + h <= 120 for c in chunks)


# ------------------------------------------------------------------ config, metrics, generation

def test_config_rejects_unknown_chunkers_and_names_variants():
    with pytest.raises(ValueError):
        Phase3Config(larc="cells")
    assert Phase3Config().variant != Phase3Config(larc="suppliers").variant
    assert Phase3Config(headers=False).variant.startswith("nohdr-")


def test_context_tokens_and_front_page_metrics():
    c = Chunk("rulebook:2026#c0", "rulebook:2026", "rulebook", "T", "x", 0, 1, 40, {"header_tokens": 7})
    assert context_tokens(c) == 47 and is_front_page(c)
    assert not is_front_page(Chunk("reddit:1#c0", "reddit:1", "reddit", "T", "x", 0, 1, 5))


def test_generation_shows_header_and_readable_row():
    c = Chunk("larc:2026-04#c1", "larc:2026-04", "larc", "T", "Andro\nForce 6", 10, 23, 30,
              {"header": "ITTF LARC 2026-04 › Andro", "display": "Andro | Force 6 | code 03-066", "page_start": 1,
               "page_end": 1})
    user = build_messages("q?", [RetrievedChunk(1, 1.0, c)])[1]["content"]
    assert "[S1] ITTF LARC 2026-04 › Andro (p. 1)\nAndro | Force 6 | code 03-066" in user


def test_supplier_blocks_split_at_the_budget(tok):
    doc = make_doc(LARC_OLD, doc_id="larc:2018B", source="larc", edition="2018B")
    chunks, _ = chunk_doc(doc, cfg(larc="suppliers", max_tokens=40), tok)
    andro = [c for c in chunks if c.metadata.get("group") == "ANDRO (supplier 03)"]
    assert len(andro) > 1 and sum(c.metadata["rows"] for c in andro) == 5
    assert all(c.n_tokens <= 40 for c in andro)
