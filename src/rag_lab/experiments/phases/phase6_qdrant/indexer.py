"""Load Phase 3's index into a Qdrant collection. No re-chunking, no re-embedding.

One point per chunk:
  id       the chunk's row number in chunks.jsonl, so a hit maps back to `chunks[id]` exactly
  dense    the stored bge-small vector (384-d, unit norm), distance DOT (= cosine, as in NumPy;
           COSINE would re-normalise and could move the last bits of the score)
  bm25     a sparse vector: the chunk's row of Phase 3's BM25 weight matrix. A query is the
           query's term ids with weight 1.0, so the sparse dot product *is* the BM25 score.
             baked         values = idf * saturated tf  (IDF frozen at build time)
             idf_modifier  values = saturated tf; Qdrant multiplies by IDF at query time
                           (Modifier.IDF: same Lucene formula), so IDF follows upserts/deletes
  payload  the chunk (id, doc, title, text, metadata) plus flat keyword fields source, edition,
           group, kind ("" when absent) with payload indexes for filtering

Point ids are fixed, so re-running only overwrites: the collection never holds duplicates.

  uv run python -m rag_lab.experiments.phases.phase6_qdrant.indexer                       # rag_lab_p3
  uv run python -m rag_lab.experiments.phases.phase6_qdrant.indexer --set quantization=int8
  uv run python -m rag_lab.experiments.phases.phase6_qdrant.indexer --set bm25=idf_modifier --recreate
"""

import argparse
import json
import time

import numpy as np
from qdrant_client import QdrantClient, models
from scipy import sparse

from rag_lab.core.paths import INDEX_ROOT
from rag_lab.core.types import Chunk
from rag_lab.core.config import apply_overrides
from rag_lab.experiments.phases.phase3_chunking import index as index_mod
from rag_lab.experiments.phases.phase3_chunking.bm25 import BM25Index
from rag_lab.experiments.phases.phase6_qdrant.config import Phase6Config

DENSE, SPARSE = "dense", "bm25"
FILTER_FIELDS = ("source", "edition", "group", "kind")
MANIFEST_DIR = INDEX_ROOT / "phase6_qdrant"


def filter_fields(chunk: Chunk) -> dict:
    m = chunk.metadata
    return {"source": chunk.source, "edition": str(m.get("edition") or ""), "group": str(m.get("group") or ""),
            "kind": str(m.get("kind") or "")}


def payload(chunk: Chunk) -> dict:
    """Everything needed to rebuild the Chunk from Qdrant alone (Phase 7 can drop chunks.jsonl)."""
    return {**filter_fields(chunk), "chunk": chunk.to_dict()}


def idf(bm25: BM25Index) -> np.ndarray:
    """Phase 3's (= Lucene's = Qdrant's Modifier.IDF) idf per term, from the stored matrix."""
    n = bm25.n_docs
    df = np.diff(bm25.weights.tocsc().indptr).astype(np.float64)
    return np.log1p((n - df + 0.5) / (df + 0.5))


def sparse_rows(bm25: BM25Index, mode: str) -> sparse.csr_matrix:
    """Per-chunk sparse values: the baked weights, or the weights with IDF divided back out."""
    w = bm25.weights.tocsr().astype(np.float32)
    if mode == "idf_modifier":
        w = sparse.csr_matrix(w.multiply(1.0 / idf(bm25)[None, :]).astype(np.float32))
    w.sort_indices()
    return w


def collection_config(cfg: Phase6Config, dim: int) -> dict:
    quant = None
    if cfg.quantization == "int8":
        quant = models.ScalarQuantization(scalar=models.ScalarQuantizationConfig(
            type=models.ScalarType.INT8, quantile=0.99, always_ram=True))
    return dict(
        vectors_config={DENSE: models.VectorParams(
            size=dim, distance=models.Distance.DOT, quantization_config=quant,
            hnsw_config=models.HnswConfigDiff(m=cfg.hnsw_m, ef_construct=cfg.hnsw_ef_construct))},
        sparse_vectors_config={SPARSE: models.SparseVectorParams(
            index=models.SparseIndexParams(on_disk=False),
            modifier=models.Modifier.IDF if cfg.bm25 == "idf_modifier" else None)},
    )


def points(chunks: list[Chunk], embeddings: np.ndarray, rows: sparse.csr_matrix, start: int = 0):
    for i, chunk in enumerate(chunks, start=start):
        r = rows[i]
        yield models.PointStruct(
            id=i, payload=payload(chunk),
            vector={DENSE: embeddings[i].tolist(),
                    SPARSE: models.SparseVector(indices=r.indices.tolist(), values=r.data.tolist())})


def create(client: QdrantClient, cfg: Phase6Config, dim: int) -> None:
    client.create_collection(cfg.collection_name, **collection_config(cfg, dim))
    for f in FILTER_FIELDS:
        client.create_payload_index(cfg.collection_name, f, field_schema=models.PayloadSchemaType.KEYWORD, wait=True)


def is_complete(client: QdrantClient, name: str, chunks: list[Chunk]) -> bool:
    """Same number of points, and the first and last point are the same chunks as on disk."""
    if not client.collection_exists(name) or client.count(name, exact=True).count != len(chunks):
        return False
    got = client.retrieve(name, [0, len(chunks) - 1], with_payload=["chunk"])
    return sorted((p.id, p.payload["chunk"]["chunk_id"]) for p in got) == [
        (0, chunks[0].chunk_id), (len(chunks) - 1, chunks[-1].chunk_id)]


def wait_green(client: QdrantClient, name: str, timeout_s: float = 1800) -> float:
    """Wait for the optimizer to finish building segments and HNSW graphs. Returns seconds waited."""
    t0 = time.perf_counter()
    while client.get_collection(name).status != models.CollectionStatus.GREEN:
        if time.perf_counter() - t0 > timeout_s:
            raise TimeoutError(f"collection {name} still optimizing after {timeout_s:.0f}s")
        time.sleep(1)
    return time.perf_counter() - t0


def build(cfg: Phase6Config, client: QdrantClient | None = None, index=None, recreate: bool = False,
          batch_size: int = 256, quiet: bool = False) -> dict:
    """Create and fill the collection unless it is already complete. Returns a manifest dict."""
    client = client or QdrantClient(url=cfg.qdrant_url, prefer_grpc=cfg.prefer_grpc, timeout=120)
    dense, bm25, p3_manifest = index or index_mod.load(cfg)
    chunks, emb, name = dense.chunks, dense.embeddings, cfg.collection_name
    if recreate and client.collection_exists(name):
        client.delete_collection(name)
    if is_complete(client, name, chunks):
        if not quiet:
            print(f"{name}: already complete ({len(chunks)} points); --recreate to rebuild")
        return {"collection": name, "skipped": True, "points": len(chunks)}
    if not client.collection_exists(name):
        create(client, cfg, emb.shape[1])
    t0 = time.perf_counter()
    client.upload_points(name, points(chunks, emb, sparse_rows(bm25, cfg.bm25)), batch_size=batch_size,
                         parallel=1, wait=True)
    upload_s = time.perf_counter() - t0
    optimize_s = wait_green(client, name)
    info = client.get_collection(name)
    manifest = {
        "collection": name, "points": info.points_count, "indexed_vectors": info.indexed_vectors_count,
        "segments": info.segments_count, "upload_s": round(upload_s, 1), "optimize_s": round(optimize_s, 1),
        "phase3_variant": cfg.variant, "corpus_fingerprint": p3_manifest.get("corpus_fingerprint"),
        "config": {k: getattr(cfg, k) for k in ("bm25", "quantization", "hnsw_m", "hnsw_ef_construct")},
    }
    if not quiet:
        MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
        (MANIFEST_DIR / f"{name}.json").write_text(json.dumps(manifest, indent=2))
        print(json.dumps(manifest, indent=2))
    return manifest


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE")
    ap.add_argument("--recreate", action="store_true", help="drop the collection first")
    args = ap.parse_args()
    cfg = apply_overrides(Phase6Config(), dict(s.split("=", 1) for s in args.set))
    build(cfg, recreate=args.recreate)


if __name__ == "__main__":
    main()
