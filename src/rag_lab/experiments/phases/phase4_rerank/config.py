"""Every Phase 4 knob. Phase 4 changes neither the chunks nor first-stage retrieval: it reuses
Phase 3's index (E2a: rulebook sections, LARC rows, headers) and Phase 2's hybrid RRF, and adds
two stages around them:

  question -> [query transform] -> hybrid retrieval (per query) -> RRF over queries
           -> [cross-encoder rerank of the top `rerank_depth`] -> top k

  uv run python -m rag_lab.eval.run_eval --phase phase4_rerank --set reranker=bge-base
  uv run python -m rag_lab.eval.run_eval --phase phase4_rerank --set query=hyde
"""

from dataclasses import dataclass

from rag_lab.core.paths import INDEX_ROOT
from rag_lab.experiments.phases.phase3_chunking.config import Phase3Config

# Cross-encoders: score (question, passage) jointly, instead of comparing two separate embeddings.
RERANKERS = {
    "none": None,
    "minilm": "cross-encoder/ms-marco-MiniLM-L-6-v2",  # 22M params, English, MS MARCO web search
    "bge-base": "BAAI/bge-reranker-base",  # 278M params
    "bge-m3": "BAAI/bge-reranker-v2-m3",  # 568M params, multilingual, newer
}
QUERY_MODES = ("none", "hyde", "multi", "decompose")


@dataclass(frozen=True)
class Phase4Config(Phase3Config):
    name: str = "phase4_rerank"

    # --- query transformation (an LLM call before retrieval; cached per question) -----------
    # hyde: a hypothetical answer passage replaces the question on the dense side (BM25 keeps it)
    # multi: the question + n_rewrites rewrites, each retrieved, fused with RRF
    # decompose: multi-part questions split into sub-questions, each retrieved, fused with RRF
    query: str = "none"
    n_rewrites: int = 3
    query_model: str = "gpt-4.1-mini"

    # --- reranking --------------------------------------------------------------------------
    reranker: str = "none"  # see RERANKERS
    rerank_depth: int = 50  # how many fused candidates the cross-encoder re-scores
    rerank_max_length: int = 512  # tokens of (question + passage) the cross-encoder reads

    def __post_init__(self):
        super().__post_init__()
        if self.reranker not in RERANKERS:
            raise ValueError(f"reranker={self.reranker!r}; options: {', '.join(RERANKERS)}")
        if self.query not in QUERY_MODES:
            raise ValueError(f"query={self.query!r}; options: {', '.join(QUERY_MODES)}")
        if self.rerank_depth < self.top_k:
            raise ValueError(f"rerank_depth ({self.rerank_depth}) must be >= top_k ({self.top_k})")

    @property
    def index_dir(self):
        """Phase 3's index for this chunking variant: Phase 4 never re-chunks or re-embeds."""
        return INDEX_ROOT / "phase3_chunking" / self.variant
