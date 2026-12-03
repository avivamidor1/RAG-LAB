"""Every Phase 1 knob in one place. Later phases copy this file and change values here,
so `diff phases/phase1_baseline/config.py phases/phaseN_*/config.py` shows the experiment."""

from dataclasses import asdict, dataclass

from rag_lab.common.config import INDEX_ROOT


@dataclass(frozen=True)
class Phase1Config:
    name: str = "phase1_baseline"

    # --- chunking: fixed token windows, same rule for every source -----------------
    # bge accepts 512 tokens INCLUDING its two special tokens ([CLS], [SEP]), so the
    # content budget is 510. Anything longer is silently truncated at embedding time.
    chunk_tokens: int = 510
    chunk_overlap: int = 64  # ~12.5%

    # --- embeddings -------------------------------------------------------------------
    embed_model: str = "BAAI/bge-small-en-v1.5"  # 384-d, measured 106 chunks/s on the M4
    # bge v1.5 recommends this prefix on queries (not passages) for short-query retrieval.
    query_prefix: str = "Represent this sentence for searching relevant passages: "

    # --- retrieval ----------------------------------------------------------------------
    top_k: int = 5  # chunks given to the generator; no filters, no reranking

    # --- generation ---------------------------------------------------------------------
    gen_model: str = "gpt-4.1-mini"
    temperature: float = 0.0
    max_output_tokens: int = 800

    @property
    def index_dir(self):
        return INDEX_ROOT / self.name

    def to_dict(self) -> dict:
        return asdict(self)
