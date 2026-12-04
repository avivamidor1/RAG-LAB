"""Phase 1 pipeline: question -> embed -> top-k chunks -> grounded answer with citations."""

from pathlib import Path

from rag_lab.core.embeddings import Embedder
from rag_lab.core.llm import make_llm
from rag_lab.core.types import Answer, RetrievedChunk
from rag_lab.experiments.phases.phase1_baseline import index as index_mod
from rag_lab.experiments.phases.phase1_baseline.config import Phase1Config
from rag_lab.experiments.phases.phase1_baseline.generation import build_messages, parse_citations


class Phase1Pipeline:
    name = "phase1_baseline"

    def __init__(self, cfg: Phase1Config | None = None, index_dir: Path | None = None,
                 llm=None, fake_llm: bool = False):
        self.cfg = cfg or Phase1Config()
        self.index_dir = index_dir or self.cfg.index_dir
        self.index, self.manifest = index_mod.load(self.index_dir)
        # Passages are already embedded; queries don't need the cache.
        self.embedder = Embedder(self.cfg.embed_model)
        self._llm = llm
        self._fake = fake_llm

    @property
    def llm(self):
        if self._llm is None:  # created on first use: retrieval-only evals need no API key
            self._llm = make_llm(fake=self._fake)
        return self._llm

    def describe(self) -> dict:
        return {"pipeline": self.name, "index_dir": str(self.index_dir),
                "config": self.cfg.to_dict(), "index_manifest": self.manifest}

    def retrieve(self, question: str, k: int) -> list[RetrievedChunk]:
        qvec = self.embedder.embed_query(question, prefix=self.cfg.query_prefix)
        return self.index.search(qvec, k)

    def answer(self, question: str) -> Answer:
        retrieved = self.retrieve(question, self.cfg.top_k)
        messages = build_messages(question, retrieved)
        result = self.llm.chat(messages, model=self.cfg.gen_model, temperature=self.cfg.temperature,
                               max_tokens=self.cfg.max_output_tokens)
        cited, invalid = parse_citations(result.text, retrieved)
        return Answer(question=question, text=result.text, retrieved=retrieved,
                      cited_chunk_ids=cited, invalid_citations=invalid, llm=result, messages=messages)
