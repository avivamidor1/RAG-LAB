"""BM25 on a scipy sparse matrix.

BM25 scores a chunk d for a query q as a sum over query terms t:

    score(q, d) = sum_t  idf(t) * tf(t,d) * (k1 + 1) / ( tf(t,d) + k1 * (1 - b + b * |d| / avgdl) )

    idf(t) = ln(1 + (N - df(t) + 0.5) / (df(t) + 0.5))      (Lucene's variant: never negative)

- idf: rare terms count a lot ("r47" appears in a handful of chunks), common ones little.
- tf saturation (k1): the 10th "rubber" in a chunk adds much less than the 1st.
- length normalisation (b): a match in a short chunk counts more than in a long one.

Everything except the query depends only on the corpus, so it is computed once: the
index stores the per-(chunk, term) weight. A query is then a column sum over its
terms: one sparse slice, no loop over chunks.
"""

import json
import re
from collections import Counter
from pathlib import Path

import numpy as np
from scipy import sparse

# Small, conservative list: BM25's idf already down-weights common words. Removing them
# mainly keeps the matrix smaller. Words that carry meaning here ("not", "no", "before",
# "after") are deliberately kept.
STOPWORDS = frozenset("""a an and are as at be been but by for from has have i if in into is it its
of on or so such that the their then there these they this to was were will with you your
what which who whom how do does did""".split())

_WORD = re.compile(r"[a-z0-9]+")
_CODE = re.compile(r"[a-z0-9]+(?:[.\-/][a-z0-9]+)+")  # 03-066, 2.4.6, 4.0mm, 2018b/2019a
_ALPHA_DIGIT = re.compile(r"[a-z]+|[0-9]+")


def analyze_simple(text: str) -> list[str]:
    """Lowercase alphanumeric runs minus stopwords. "16cm" stays "16cm"; "03-066" -> "03", "066"."""
    return [t for t in _WORD.findall(text.lower()) if t not in STOPWORDS]


def analyze_codes(text: str) -> list[str]:
    """`simple`, plus what equipment codes and rule numbers need (like Elasticsearch's
    word_delimiter_graph with preserve_original):
      - punctuated codes are also kept whole: "03-066", "2.4.6"
      - letter/digit mixes are also split: "16cm" -> "16cm", "16", "cm"; "r47" -> "r47", "r", "47"
    so "16 cm" in a question matches "16cm" in the PDF, and a whole code is a rare,
    high-idf term that only matches the exact code."""
    low = text.lower()
    out = []
    for tok in _WORD.findall(low):
        if tok in STOPWORDS:
            continue
        out.append(tok)
        parts = _ALPHA_DIGIT.findall(tok)
        if len(parts) > 1:
            out += parts
    out += _CODE.findall(low)
    return out


ANALYZERS = {"simple": analyze_simple, "codes": analyze_codes}


class BM25Index:
    def __init__(self, weights: sparse.csc_matrix, vocab: dict[str, int], analyzer: str,
                 k1: float, b: float, avgdl: float):
        self.weights = weights  # [n_chunks, n_terms], CSC so slicing columns (terms) is fast
        self.vocab = vocab
        self.analyzer = analyzer
        self.analyze = ANALYZERS[analyzer]
        self.k1, self.b, self.avgdl = k1, b, avgdl

    @property
    def n_docs(self) -> int:
        return self.weights.shape[0]

    @classmethod
    def build(cls, texts: list[str], analyzer: str = "codes", k1: float = 1.2, b: float = 0.75) -> "BM25Index":
        analyze = ANALYZERS[analyzer]
        vocab: dict[str, int] = {}
        rows, cols, tfs = [], [], []
        doc_len = np.zeros(len(texts), dtype=np.float32)
        for i, text in enumerate(texts):
            terms = analyze(text)
            doc_len[i] = len(terms)
            for term, tf in Counter(terms).items():
                rows.append(i)
                cols.append(vocab.setdefault(term, len(vocab)))
                tfs.append(tf)
        rows = np.asarray(rows, dtype=np.int32)
        cols = np.asarray(cols, dtype=np.int32)
        tf = np.asarray(tfs, dtype=np.float32)

        n = len(texts)
        avgdl = float(doc_len.mean()) if n else 0.0
        df = np.bincount(cols, minlength=len(vocab)).astype(np.float32)  # one (doc, term) entry per doc
        idf = np.log1p((n - df + 0.5) / (df + 0.5))
        norm = k1 * (1 - b + b * doc_len[rows] / max(avgdl, 1e-9))
        w = idf[cols] * tf * (k1 + 1) / (tf + norm)
        weights = sparse.csc_matrix((w.astype(np.float32), (rows, cols)), shape=(n, len(vocab)))
        return cls(weights, vocab, analyzer, k1, b, avgdl)

    def query_terms(self, query: str) -> list[int]:
        """Vocabulary ids of the query's terms, each once (a repeated query word doesn't double its weight)."""
        return sorted({self.vocab[t] for t in self.analyze(query) if t in self.vocab})

    def scores(self, query: str) -> np.ndarray:
        ids = self.query_terms(query)
        if not ids:
            return np.zeros(self.n_docs, dtype=np.float32)
        return np.asarray(self.weights[:, ids].sum(axis=1)).ravel()

    def search(self, query: str, k: int) -> list[tuple[int, float]]:
        """Top-k (chunk index, score), best first. Chunks sharing no term with the query are never returned."""
        s = self.scores(query)
        hits = np.flatnonzero(s > 0)
        if k <= 0 or len(hits) == 0:
            return []
        k = min(k, len(hits))
        top = hits[np.argpartition(-s[hits], k - 1)[:k]]
        top = top[np.argsort(-s[top], kind="stable")]
        return [(int(i), float(s[i])) for i in top]

    def save(self, out_dir: Path) -> None:
        out_dir.mkdir(parents=True, exist_ok=True)
        sparse.save_npz(out_dir / "weights.npz", self.weights)
        terms = [None] * len(self.vocab)
        for t, i in self.vocab.items():
            terms[i] = t
        (out_dir / "vocab.json").write_text(json.dumps(terms))
        (out_dir / "params.json").write_text(json.dumps(
            {"analyzer": self.analyzer, "k1": self.k1, "b": self.b, "avgdl": self.avgdl}))

    @classmethod
    def load(cls, out_dir: Path) -> "BM25Index":
        p = json.loads((out_dir / "params.json").read_text())
        terms = json.loads((out_dir / "vocab.json").read_text())
        weights = sparse.load_npz(out_dir / "weights.npz").tocsc()
        return cls(weights, {t: i for i, t in enumerate(terms)}, p["analyzer"], p["k1"], p["b"], p["avgdl"])
