"""Every Phase 3 knob in one place. Experiments override fields from the command line:

  uv run python -m rag_lab.experiments.phases.phase3_chunking.index --set larc=suppliers        # build that variant
  uv run python -m rag_lab.eval.run_eval --phase phase3_chunking --set larc=suppliers  # evaluate it

Each chunking variant is its own index (`variant` names the folder), so several can
exist side by side and be compared. Retrieval is frozen at Phase 2's winner.
"""

from dataclasses import asdict, dataclass

from rag_lab.core.paths import INDEX_ROOT

CHUNKERS = {
    "rulebook": ("windows", "sections"),
    "larc": ("windows", "rows", "suppliers"),
    "reddit": ("windows", "comments"),
    "wikipedia": ("windows", "clean"),
}


@dataclass(frozen=True)
class Phase3Config:
    name: str = "phase3_chunking"

    # --- chunking: the only variable in this phase ----------------------------------------
    # Contextual header (source, edition, chapter/section, supplier, thread title...) prepended
    # to what is embedded, indexed by BM25 and shown to the generator. The chunk's character
    # span is unchanged, so gold evidence spans still line up.
    headers: bool = True
    # One chunker per source (CHUNKERS). "windows" = Phase 1's 510-token windows; with
    # headers on, each window shrinks by its header's length so header + text fit the model.
    rulebook: str = "sections"  # split at ALL-CAPS section titles; contents list + index dropped
    larc: str = "rows"  # rows: one table row per chunk; suppliers: one supplier block per chunk
    reddit: str = "windows"  # comments: whole comments packed into chunks
    wikipedia: str = "windows"  # clean: References/External links/Category tail cut, paragraphs packed
    max_tokens: int = 400  # text budget of a structured chunk (header comes on top, <= 510 total)
    min_section_tokens: int = 30  # smaller rulebook sections merge into the next one
    window_tokens: int = 510  # "windows" chunkers: same as Phase 1
    window_overlap: int = 64
    split_overlap: int = 32  # when one unit (section paragraph, comment) is over max_tokens

    embed_model: str = "BAAI/bge-small-en-v1.5"
    query_prefix: str = "Represent this sentence for searching relevant passages: "

    # --- retrieval: frozen at Phase 2's winner (RRF + simple analyzer) ---------------------
    retrieval: str = "hybrid_rrf"
    analyzer: str = "simple"
    bm25_k1: float = 1.2
    bm25_b: float = 0.75
    candidates: int = 50
    rrf_k: int = 60
    dense_weight: float = 0.5
    top_k: int = 5

    # --- generation: unchanged except the source header ----------------------------------
    gen_model: str = "gpt-4.1-mini"
    temperature: float = 0.0
    max_output_tokens: int = 800

    def __post_init__(self):
        for source, options in CHUNKERS.items():
            if getattr(self, source) not in options:
                raise ValueError(f"{source}={getattr(self, source)!r}; options: {', '.join(options)}")

    @property
    def variant(self) -> str:
        """Names the index folder: everything that changes the chunks or the vectors."""
        return (f"{'hdr' if self.headers else 'nohdr'}-rb_{self.rulebook}-larc_{self.larc}"
                f"-rd_{self.reddit}-wk_{self.wikipedia}-t{self.max_tokens}")

    @property
    def index_dir(self):
        return INDEX_ROOT / self.name / self.variant

    def to_dict(self) -> dict:
        return asdict(self) | {"variant": self.variant}
