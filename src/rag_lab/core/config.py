"""Configuration shared by production code and experiments.

`RAGConfig` is the served system's settings in one flat, frozen dataclass: the adopted choice of
every phase (Phase 3 chunking, Phase 2 hybrid RRF, Phase 4 MiniLM rerank, Phase 6 C1 Qdrant) and
nothing that was measured but not adopted. Field names match the phase configs, so production
modules accept either (a test checks every default here equals Phase6Config()'s).

`apply_overrides` turns `--set key=value` strings into a typed copy of any frozen config.
"""

from dataclasses import asdict, dataclass, fields, replace

from rag_lab.core.paths import INDEX_ROOT

CHUNKERS = {
    "rulebook": ("windows", "sections"),
    "larc": ("windows", "rows", "suppliers"),
    "reddit": ("windows", "comments"),
    "wikipedia": ("windows", "clean"),
}
RERANKERS = {
    "none": None,
    "minilm": "cross-encoder/ms-marco-MiniLM-L-6-v2",
    "bge-base": "BAAI/bge-reranker-base",
    "bge-m3": "BAAI/bge-reranker-v2-m3",
}


@dataclass(frozen=True)
class RAGConfig:
    # --- chunking (Phase 3, E2a): selects the index folder --------------------------------
    headers: bool = True
    rulebook: str = "sections"
    larc: str = "rows"
    reddit: str = "windows"
    wikipedia: str = "windows"
    max_tokens: int = 400
    min_section_tokens: int = 30
    window_tokens: int = 510
    window_overlap: int = 64
    split_overlap: int = 32
    embed_model: str = "BAAI/bge-small-en-v1.5"
    query_prefix: str = "Represent this sentence for searching relevant passages: "
    # --- first-stage retrieval (Phase 2): hybrid RRF ----------------------------------------
    analyzer: str = "simple"
    bm25_k1: float = 1.2
    bm25_b: float = 0.75
    candidates: int = 50
    rrf_k: int = 60
    top_k: int = 5
    # --- rerank (Phase 4, R1) ----------------------------------------------------------------
    reranker: str = "minilm"
    rerank_depth: int = 50
    rerank_max_length: int = 512
    # --- generation ----------------------------------------------------------------------------
    gen_model: str = "gpt-4.1-mini"
    temperature: float = 0.0
    max_output_tokens: int = 800
    # --- search backend (Phase 6, C1) ------------------------------------------------------
    backend: str = "qdrant"  # numpy: in-memory arrays, also the fallback when Qdrant is down
    qdrant_url: str = "http://127.0.0.1:6333"
    prefer_grpc: bool = False
    collection: str = ""  # empty = derived (collection_name)
    search: str = "exact"
    hnsw_ef: int = 128
    hnsw_m: int = 16
    hnsw_ef_construct: int = 100
    fusion: str = "server"
    quantization: str = "none"
    quant_oversampling: float = 1.0
    bm25: str = "idf_modifier"
    # --- conversation (Phase 8) ---------------------------------------------------------------
    contextualize_model: str = "gpt-4.1-mini"  # rewrites a follow-up into a standalone question
    contextualize_prompt: str = "v1"  # "v1" | "v2" (entity-preserving); adopted only if H7 holds
    dedupe: str = "auto"  # "off" | "auto": collapse cross-edition rulebook copies unless the query names an edition/year (H9 final)
    route_selectable: bool = False  # build the Jev router even when route="off", so a request can turn it on (the API does)
    route: str = "off"  # "off" | "jev": pre-retrieval source/edition filters (v1.2, H8)
    route_threshold: float = 0.9  # pre-registered in H8; never tuned on dev
    route_model: str = "jev-1.14.0"  # TypeSafe direct; Cloudflare always serves typesafe/jev
    route_provider: str = "auto"  # "auto" | "typesafe" | "cloudflare"
    route_prompt: str = "v2"  # Jev labels + policy: "v1" (C3) | "v2" (v1.3: corpus-aware labels, edition, dedupe)
    route_policy: str = "edition"  # "v1" | "v2" (source or edition filter) | "edition" (v1.3 frozen for H9: edition filter only)
    route_cache: str = ""  # JSON-lines cache of Jev responses (eval reruns are free); "" = none
    history_turns: int = 3  # earlier turns the rewrite reads (6 messages)
    checkpointer: str = "memory"  # memory: in-process; sqlite: data/checkpoints.sqlite (the API sets it)
    # --- observability -------------------------------------------------------------------------
    trace: bool = False

    def __post_init__(self):
        for source, options in CHUNKERS.items():
            if getattr(self, source) not in options:
                raise ValueError(f"{source}={getattr(self, source)!r}; options: {', '.join(options)}")
        for name, value, options in (("reranker", self.reranker, tuple(RERANKERS)), ("backend", self.backend, ("numpy", "qdrant")),
                                     ("search", self.search, ("exact", "hnsw")), ("fusion", self.fusion, ("client", "server")),
                                     ("quantization", self.quantization, ("none", "int8")),
                                     ("bm25", self.bm25, ("baked", "idf_modifier")),
                                     ("checkpointer", self.checkpointer, ("sqlite", "memory"))):
            if value not in options:
                raise ValueError(f"{name}={value!r}; options: {', '.join(options)}")
        if self.rerank_depth < self.top_k:
            raise ValueError(f"rerank_depth ({self.rerank_depth}) must be >= top_k ({self.top_k})")
        if self.backend == "numpy" and (self.search, self.quantization) != ("exact", "none"):
            raise ValueError("search=hnsw and quantization need backend=qdrant")

    @property
    def variant(self) -> str:
        """Names the index folder: everything that changes the chunks or the vectors."""
        return (f"{'hdr' if self.headers else 'nohdr'}-rb_{self.rulebook}-larc_{self.larc}"
                f"-rd_{self.reddit}-wk_{self.wikipedia}-t{self.max_tokens}")

    @property
    def index_dir(self):
        """The chunk index lives where Phase 3 built it (moving 80k chunks gains nothing)."""
        return INDEX_ROOT / "phase3_chunking" / self.variant

    @property
    def collection_name(self) -> str:
        if self.collection:
            return self.collection
        return "rag_lab_p3" + ("_idf" if self.bm25 == "idf_modifier" else "") + ("_int8" if self.quantization == "int8" else "")

    def to_dict(self) -> dict:
        return asdict(self) | {"variant": self.variant}


def apply_overrides(cfg, overrides: dict[str, str]):
    """Return a copy of a frozen config dataclass with string overrides ("rrf_k": "30")
    converted to each field's type. Unknown keys are an error, not silently ignored."""
    known = {f.name: f for f in fields(cfg)}
    changes = {}
    for key, raw in overrides.items():
        if key not in known:
            raise SystemExit(f"unknown config field {key!r}; known: {', '.join(known)}")
        current = getattr(cfg, key)
        if isinstance(current, bool):
            if raw.lower() not in ("true", "false", "1", "0"):
                raise SystemExit(f"{key} expects true/false, got {raw!r}")
            changes[key] = raw.lower() in ("true", "1")
        else:
            changes[key] = type(current)(raw)
    return replace(cfg, **changes)
