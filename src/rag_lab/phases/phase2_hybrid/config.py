"""Every Phase 2 knob in one place. Experiments override fields from the command line:

  uv run python -m rag_lab.eval.run_eval --phase phase2_hybrid --set retrieval=bm25 --set analyzer=simple
"""

from dataclasses import asdict, dataclass

from rag_lab.common.config import INDEX_ROOT


@dataclass(frozen=True)
class Phase2Config:
    name: str = "phase2_hybrid"

    # --- chunks + dense: reused from Phase 1, unchanged ---------------------------------
    # Same chunks, same vectors: the only variable in this phase is retrieval.
    dense_index: str = "phase1_baseline"
    embed_model: str = "BAAI/bge-small-en-v1.5"
    query_prefix: str = "Represent this sentence for searching relevant passages: "

    # --- retrieval ----------------------------------------------------------------------
    # dense | bm25 | hybrid_rrf | hybrid_weighted
    retrieval: str = "hybrid_rrf"  # best of experiments A-D
    # How text becomes BM25 terms (bm25.ANALYZERS):
    #   simple: lowercase alphanumeric runs, stopwords removed
    #   codes:  simple + keeps "03-066"/"2.4.6" whole + splits "16cm" -> "16", "cm"
    # simple won (experiments A-D, LAB_NOTES Phase 2): codes also glued ordinary hyphenated
    # words ("pips-out") into rare whole-word terms and lost q23.
    analyzer: str = "simple"
    # BM25: k1 = how fast repeated terms stop adding score; b = length normalisation (0..1).
    # Lucene/Elasticsearch defaults. Baked into the index: changing them needs a rebuild.
    bm25_k1: float = 1.2
    bm25_b: float = 0.75
    candidates: int = 50  # top-N taken from EACH retriever before fusing
    rrf_k: int = 60  # RRF damping constant (Cormack et al. 2009); larger = flatter
    dense_weight: float = 0.5  # hybrid_weighted only: 1.0 = pure dense, 0.0 = pure BM25
    top_k: int = 5

    # --- generation: unchanged from Phase 1 ---------------------------------------------
    gen_model: str = "gpt-4.1-mini"
    temperature: float = 0.0
    max_output_tokens: int = 800

    @property
    def index_dir(self):
        return INDEX_ROOT / self.name

    @property
    def dense_index_dir(self):
        return INDEX_ROOT / self.dense_index

    def to_dict(self) -> dict:
        return asdict(self)
