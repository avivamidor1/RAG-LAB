"""Every Phase 6 knob. Phase 5's graph, router, reranker and generator are unchanged; only the
first-stage search moves from NumPy arrays into Qdrant (docker-compose.yml, port 6333).

The defaults are C1, adopted after Q0-Q5 (LAB_NOTES, Phase 6 decision): exact search, RRF fused
server-side in one request, no quantization, and IDF applied by Qdrant at query time (correct under
upserts and deletes). With every Phase 5 node off they match R1 under the amended parity
definition: same top 5 and metrics, every other difference a BM25 near-tie. The Q0 parity
configuration is `--set fusion=client --set bm25=baked`.

  docker compose up -d qdrant
  uv run python -m rag_lab.experiments.phases.phase6_qdrant.indexer                       # once per collection
  uv run python -m rag_lab.eval.run_eval --phase phase6_qdrant --set search=hnsw --set hnsw_ef=128
"""

from dataclasses import dataclass

from rag_lab.experiments.phases.phase5_routing.config import Phase5Config

BACKENDS = ("numpy", "qdrant")
SEARCHES = ("exact", "hnsw")
FUSIONS = ("client", "server")
QUANTIZATIONS = ("none", "int8")
BM25_MODES = ("baked", "idf_modifier")


@dataclass(frozen=True)
class Phase6Config(Phase5Config):
    name: str = "phase6_qdrant"

    backend: str = "qdrant"  # numpy = Phase 5's in-memory arrays (also the fallback if Qdrant is down)
    qdrant_url: str = "http://127.0.0.1:6333"
    prefer_grpc: bool = False  # HTTP by default; gRPC (6334) is measured as an option
    collection: str = ""  # empty = derived from bm25 / quantization (see collection_name)

    # exact: brute force over every point (what NumPy does). hnsw: the approximate graph index.
    search: str = "exact"
    hnsw_ef: int = 128  # search-time beam width (hnsw only)
    hnsw_m: int = 16  # build-time graph degree
    hnsw_ef_construct: int = 100  # build-time beam width

    # client: two queries, fused in Python with Phase 2's rrf(). server: one query_points call with
    # a dense and a sparse prefetch and Qdrant's RRF (sent as k = rrf_k + 1: Qdrant ranks from 0; its default k is 2).
    fusion: str = "server"

    # int8 scalar quantization of the dense vectors, searched with rescoring on the originals.
    quantization: str = "none"
    quant_oversampling: float = 1.0

    # baked: sparse values are Phase 3's idf * saturated tf (IDF frozen at build time).
    # idf_modifier: values are the saturated tf only and Qdrant applies IDF at query time, so IDF
    # follows inserts and deletes.
    bm25: str = "idf_modifier"

    @property
    def collection_name(self) -> str:
        if self.collection:
            return self.collection
        name = "rag_lab_p3"
        if self.bm25 == "idf_modifier":
            name += "_idf"
        if self.quantization == "int8":
            name += "_int8"
        return name

    def __post_init__(self):
        super().__post_init__()
        for field, value, options in (("backend", self.backend, BACKENDS), ("search", self.search, SEARCHES),
                                      ("fusion", self.fusion, FUSIONS), ("quantization", self.quantization, QUANTIZATIONS),
                                      ("bm25", self.bm25, BM25_MODES)):
            if value not in options:
                raise ValueError(f"{field}={value!r}; options: {', '.join(options)}")
        # fusion and bm25 have a NumPy equivalent (client-side rrf(), baked IDF) and are ignored there;
        # approximate search and quantization don't, so asking for them on NumPy is an error.
        if self.backend == "numpy" and (self.search, self.quantization) != ("exact", "none"):
            raise ValueError("search=hnsw and quantization need backend=qdrant")
        if self.hnsw_ef < 1 or self.quant_oversampling < 1.0:
            raise ValueError("hnsw_ef >= 1 and quant_oversampling >= 1.0")
