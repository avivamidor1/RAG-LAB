"""Second-stage reranking with a cross-encoder.

First-stage retrieval compares two vectors made separately (bi-encoder) or counts shared words
(BM25): fast over 80k chunks, but neither reads the question and the passage together. A
cross-encoder feeds "[question] [SEP] [passage]" through one transformer and outputs a relevance
score, so every question word can attend to every passage word. Far better at judging, far too
slow for 80k chunks: hence retrieve 50 cheaply, then rerank those 50.

The passage is what the index embeds: header + body (so the cross-encoder sees "ITTF LARC 2018B
› TIBHAR" as well as "037 MX-K In"). No score cache: the point of this phase includes measuring
what reranking costs in latency, and a cache would hide it.
"""

import threading

from rag_lab.core.types import RetrievedChunk
from rag_lab.experiments.phases.phase3_chunking.structure import embed_text


class CrossEncoderReranker:
    def __init__(self, model_name: str, max_length: int = 512, batch_size: int = 16, model=None):
        self.model_name = model_name
        self.max_length = max_length
        self.batch_size = batch_size
        self._model = model  # tests inject a fake with .predict(pairs) -> scores
        self._lock = threading.Lock()

    @property
    def model(self):
        if self._model is None:
            import torch
            from sentence_transformers import CrossEncoder

            device = "mps" if torch.backends.mps.is_available() else "cpu"
            self._model = CrossEncoder(self.model_name, max_length=self.max_length, device=device)
        return self._model

    def scores(self, question: str, passages: list[str]) -> list[float]:
        if not passages:
            return []
        with self._lock:  # the eval answers questions in threads; one model on one device
            out = self.model.predict([(question, p) for p in passages], batch_size=self.batch_size,
                                     show_progress_bar=False)
        return [float(s) for s in out]

    def rerank(self, question: str, candidates: list[RetrievedChunk], k: int) -> list[RetrievedChunk]:
        """Re-score candidates against the ORIGINAL question; best first, ranks renumbered.
        Ties keep the first-stage order (sort is stable)."""
        s = self.scores(question, [embed_text(r.chunk) for r in candidates])
        order = sorted(range(len(candidates)), key=lambda i: -s[i])
        return [RetrievedChunk(rank=n + 1, score=s[i], chunk=candidates[i].chunk) for n, i in enumerate(order[:k])]
