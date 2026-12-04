"""Phase 4 pipeline: [query transform] -> Phase 3 hybrid retrieval per query -> RRF over queries
-> [cross-encoder rerank] -> top k -> Phase 3 generation (unchanged).

With query=none and reranker=none it is exactly Phase 3 (a test checks this).
"""

import time

from rag_lab.core.embeddings import Embedder
from rag_lab.core.llm import make_llm
from rag_lab.core.types import Answer, RetrievedChunk
from rag_lab.experiments.phases.phase3_chunking import index as index_mod
from rag_lab.experiments.phases.phase3_chunking.fusion import rrf
from rag_lab.experiments.phases.phase3_chunking.generation import build_messages, parse_citations
from rag_lab.experiments.phases.phase3_chunking.retrieval import HybridRetriever
from rag_lab.experiments.phases.phase4_rerank.config import RERANKERS, Phase4Config
from rag_lab.experiments.phases.phase4_rerank.query import QueryCache, transform
from rag_lab.experiments.phases.phase4_rerank.rerank import CrossEncoderReranker


class Phase4Pipeline:
    name = "phase4_rerank"
    config_cls = Phase4Config

    def __init__(self, cfg: Phase4Config | None = None, llm=None, fake_llm: bool = False,
                 index=None, embedder=None, reranker=None, query_cache: QueryCache | None = None):
        self.cfg = cfg or Phase4Config()
        dense, bm25, self.manifest = index or index_mod.load(self.cfg)  # tests inject a tiny index
        self.retriever = HybridRetriever(dense, bm25, mode=self.cfg.retrieval, candidates=self.cfg.candidates,
                                         rrf_k=self.cfg.rrf_k, dense_weight=self.cfg.dense_weight)
        self.embedder = embedder or Embedder(self.cfg.embed_model)
        model_name = RERANKERS[self.cfg.reranker]
        self.reranker = reranker or (CrossEncoderReranker(model_name, self.cfg.rerank_max_length)
                                     if model_name else None)
        self.query_cache = query_cache if query_cache is not None else (
            QueryCache() if self.cfg.query != "none" and not fake_llm else None)
        self._llm = llm
        self._fake = fake_llm
        self.last_timing: dict = {}  # per-stage cost of the latest retrieve(), read by run_eval

    @property
    def llm(self):
        if self._llm is None:  # created on first use: retrieval-only evals without transforms need no key
            self._llm = make_llm(fake=self._fake)
        return self._llm

    def describe(self) -> dict:
        manifest = {k: v for k, v in self.manifest.items() if k != "chunker_stats"}
        return {"pipeline": self.name, "index_dir": str(self.cfg.index_dir), "config": self.cfg.to_dict(),
                "reranker_model": RERANKERS[self.cfg.reranker], "index_manifest": manifest}

    def _first_stage(self, question: str, n: int) -> tuple[list[RetrievedChunk], dict]:
        """Transform the question, retrieve n candidates per query, fuse over queries."""
        t = transform(self.cfg.query, question, self.llm if self.cfg.query != "none" else None,
                      self.cfg.query_model, self.cfg.n_rewrites, self.query_cache)
        t0 = time.perf_counter()
        lists = []
        for q in t.queries:
            qvec = None
            if self.cfg.retrieval != "bm25":
                prefix = "" if q.dense_is_passage else self.cfg.query_prefix
                qvec = self.embedder.embed_query(q.dense_text, prefix=prefix)
            lists.append(self.retriever.retrieve(qvec, q.bm25_text, n))
        if len(lists) == 1:
            fused = lists[0]
        else:  # each list is already a fused hybrid ranking; RRF again across queries
            fused = rrf([[i for i, _ in hits] for hits in lists], k=self.cfg.rrf_k)[:n]
        chunks = self.retriever.dense.chunks
        out = [RetrievedChunk(rank=r + 1, score=float(s), chunk=chunks[i]) for r, (i, s) in enumerate(fused)]
        info = {"transform_s": t.latency_s, "transform_cost_usd": t.cost_usd, "n_queries": len(t.queries),
                "retrieve_s": time.perf_counter() - t0, "llm_output": t.llm_output}
        return out, info

    def retrieve(self, question: str, k: int) -> list[RetrievedChunk]:
        depth = max(k, self.cfg.rerank_depth) if self.reranker else k
        candidates, info = self._first_stage(question, depth)
        t0 = time.perf_counter()
        if self.reranker:
            candidates = self.reranker.rerank(question, candidates, k)
        info["rerank_s"] = time.perf_counter() - t0
        self.last_timing = info
        return candidates[:k]

    def answer(self, question: str) -> Answer:
        retrieved = self.retrieve(question, self.cfg.top_k)
        messages = build_messages(question, retrieved)
        result = self.llm.chat(messages, model=self.cfg.gen_model, temperature=self.cfg.temperature,
                               max_tokens=self.cfg.max_output_tokens)
        cited, invalid = parse_citations(result.text, retrieved)
        return Answer(question=question, text=result.text, retrieved=retrieved,
                      cited_chunk_ids=cited, invalid_citations=invalid, llm=result, messages=messages)
