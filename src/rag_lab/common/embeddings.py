"""Local sentence-transformers embedder with a persistent on-disk cache.

The cache is keyed by sha256(model name + text), so:
  - re-running an index build after an interruption resumes where it stopped,
  - a later phase that produces the same chunk text never re-embeds it,
  - changing the model never returns stale vectors.
"""

import hashlib
import sqlite3
import threading
from pathlib import Path

import numpy as np

from rag_lab.common.config import EMBED_CACHE


def _key(model_name: str, text: str) -> str:
    return hashlib.sha256(f"{model_name}\x00{text}".encode()).hexdigest()


class EmbeddingCache:
    def __init__(self, path: Path = EMBED_CACHE):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute("CREATE TABLE IF NOT EXISTS emb (key TEXT PRIMARY KEY, dim INT, vec BLOB)")

    def get_many(self, keys: list[str]) -> dict[str, np.ndarray]:
        found = {}
        for i in range(0, len(keys), 900):  # sqlite caps the number of '?' parameters
            batch = keys[i : i + 900]
            rows = self.db.execute(
                f"SELECT key, vec FROM emb WHERE key IN ({','.join('?' * len(batch))})", batch
            )
            found.update({k: np.frombuffer(v, dtype=np.float32) for k, v in rows})
        return found

    def put_many(self, items: dict[str, np.ndarray]) -> None:
        self.db.executemany(
            "INSERT OR REPLACE INTO emb VALUES (?, ?, ?)",
            [(k, len(v), np.asarray(v, dtype=np.float32).tobytes()) for k, v in items.items()],
        )
        self.db.commit()


class Embedder:
    def __init__(self, model_name: str, cache: EmbeddingCache | None = None,
                 batch_size: int = 32, max_seq_length: int = 512, model=None):
        self.model_name = model_name
        self.cache = cache
        self.batch_size = batch_size
        self.max_seq_length = max_seq_length
        self._model = model  # tests inject a fake model
        self._lock = threading.Lock()

    @property
    def model(self):
        if self._model is None:
            import torch
            from sentence_transformers import SentenceTransformer

            device = "mps" if torch.backends.mps.is_available() else "cpu"
            self._model = SentenceTransformer(self.model_name, device=device)
            self._model.max_seq_length = self.max_seq_length
        return self._model

    @property
    def tokenizer(self):
        return self.model.tokenizer

    def _encode(self, texts: list[str], show_progress: bool = False) -> np.ndarray:
        with self._lock:  # the eval runs questions in threads; one model, one GPU queue
            vecs = self.model.encode(texts, batch_size=self.batch_size, normalize_embeddings=True,
                                     convert_to_numpy=True, show_progress_bar=show_progress)
        return np.asarray(vecs, dtype=np.float32)

    def embed_passages(self, texts: list[str], show_progress: bool = False,
                       block: int = 2048) -> np.ndarray:
        """Embed texts, using the cache. New vectors are saved every `block` texts."""
        keys = [_key(self.model_name, t) for t in texts]
        cached = self.cache.get_many(keys) if self.cache else {}
        missing = [i for i, k in enumerate(keys) if k not in cached]
        if show_progress:
            print(f"embeddings: {len(texts) - len(missing)} cached, {len(missing)} to compute")
        for start in range(0, len(missing), block):
            idx = missing[start : start + block]
            vecs = self._encode([texts[i] for i in idx], show_progress=show_progress)
            new = {keys[i]: v for i, v in zip(idx, vecs)}
            cached.update(new)
            if self.cache:
                self.cache.put_many(new)
            if show_progress:
                print(f"embeddings: {min(start + block, len(missing))}/{len(missing)} computed", flush=True)
        return np.stack([cached[k] for k in keys]) if keys else np.zeros((0, 0), np.float32)

    def embed_query(self, text: str, prefix: str = "") -> np.ndarray:
        return self._encode([prefix + text])[0]
