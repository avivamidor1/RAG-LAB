"""Phase 3 pipeline: Phase 2 retrieval (dense + BM25 -> RRF) over structure-aware chunks with headers."""

from rag_lab.core.embeddings import Embedder
from rag_lab.core.llm import make_llm
from rag_lab.core.types import Answer, RetrievedChunk
from rag_lab.experiments.phases.phase3_chunking import index as index_mod
from rag_lab.experiments.phases.phase3_chunking.config import Phase3Config
from rag_lab.experiments.phases.phase3_chunking.generation import build_messages, parse_citations
from rag_lab.experiments.phases.phase3_chunking.retrieval import HybridRetriever


class Phase3Pipeline:
    name = "phase3_chunking"
    config_cls = Phase3Config  # lets `run_eval --set key=value` build a modified config

    def __init__(self, cfg: Phase3Config | None = None, llm=None, fake_llm: bool = False):
        self.cfg = cfg or Phase3Config()
        dense, bm25, self.manifest = index_mod.load(self.cfg)
        self.retriever = HybridRetriever(dense, bm25, mode=self.cfg.retrieval, candidates=self.cfg.candidates,
                                         rrf_k=self.cfg.rrf_k, dense_weight=self.cfg.dense_weight)
        self.embedder = Embedder(self.cfg.embed_model)
        self._llm = llm
        self._fake = fake_llm

    @property
    def llm(self):
        if self._llm is None:  # created on first use: retrieval-only evals need no API key
            self._llm = make_llm(fake=self._fake)
        return self._llm

    def describe(self) -> dict:
        manifest = {k: v for k, v in self.manifest.items() if k != "chunker_stats"}  # per-doc stats: too long
        return {"pipeline": self.name, "index_dir": str(self.cfg.index_dir),
                "config": self.cfg.to_dict(), "index_manifest": manifest}

    def retrieve(self, question: str, k: int) -> list[RetrievedChunk]:
        qvec = None
        if self.cfg.retrieval != "bm25":  # pure BM25 needs no embedding model
            qvec = self.embedder.embed_query(question, prefix=self.cfg.query_prefix)
        return self.retriever.search(qvec, question, k)

    def answer(self, question: str) -> Answer:
        retrieved = self.retrieve(question, self.cfg.top_k)
        messages = build_messages(question, retrieved)
        result = self.llm.chat(messages, model=self.cfg.gen_model, temperature=self.cfg.temperature,
                               max_tokens=self.cfg.max_output_tokens)
        cited, invalid = parse_citations(result.text, retrieved)
        return Answer(question=question, text=result.text, retrieved=retrieved,
                      cited_chunk_ids=cited, invalid_citations=invalid, llm=result, messages=messages)
