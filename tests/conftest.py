import re

import pytest


class WordTokenizer:
    """Stand-in for a HuggingFace fast tokenizer: one token per word or punctuation mark.

    Same call shape as the real thing for what chunking uses:
    tokenizer(text, add_special_tokens=False, return_offsets_mapping=True)["offset_mapping"].
    """

    def __call__(self, text, add_special_tokens=False, return_offsets_mapping=False):
        spans = [(m.start(), m.end()) for m in re.finditer(r"\w+|[^\w\s]", text)]
        out = {"input_ids": list(range(len(spans)))}
        if return_offsets_mapping:
            out["offset_mapping"] = spans
        return out


class SubwordTokenizer(WordTokenizer):
    """Splits every word into 3-character pieces with no gap between them, like
    WordPiece's "previous" + "##ly". Pieces after the first are word continuations."""

    def __call__(self, text, add_special_tokens=False, return_offsets_mapping=False):
        spans = []
        for m in re.finditer(r"\w+|[^\w\s]", text):
            spans += [(p, min(p + 3, m.end())) for p in range(m.start(), m.end(), 3)]
        out = {"input_ids": list(range(len(spans)))}
        if return_offsets_mapping:
            out["offset_mapping"] = spans
        return out


@pytest.fixture
def tok():
    return WordTokenizer()


@pytest.fixture
def subtok():
    return SubwordTokenizer()


def make_doc(text, doc_id="wikipedia:1", source="wikipedia", **meta):
    return {"doc_id": doc_id, "source": source, "title": "T", "text": text, "metadata": meta}
