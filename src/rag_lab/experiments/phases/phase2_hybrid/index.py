"""Build and load the Phase 2 indexes.

  uv run python -m rag_lab.experiments.phases.phase2_hybrid.index                  # BM25 for both analyzers (~1-2 min)
  uv run python -m rag_lab.experiments.phases.phase2_hybrid.index --analyzer codes

The dense side is Phase 1's index (chunks.jsonl + embeddings.npy), loaded as is.
Only BM25 is built here, from the SAME chunks.jsonl, so row i of the BM25 matrix and
row i of the embedding matrix are the same chunk.

Output in data/indexes/phase2_hybrid/:
  bm25_<analyzer>/weights.npz   sparse [n_chunks, n_terms] BM25 weights
  bm25_<analyzer>/vocab.json    term per column
  bm25_<analyzer>/params.json   analyzer, k1, b, avgdl
  manifest.json                 what was built from what
"""

import argparse
import json
import time
from datetime import datetime, timezone

import numpy as np

from rag_lab.core.paths import DOCS_PATH
from rag_lab.core.corpus import corpus_fingerprint
from rag_lab.core.types import Chunk
from rag_lab.experiments.phases.phase2_hybrid.bm25 import ANALYZERS, BM25Index
from rag_lab.experiments.phases.phase2_hybrid.config import Phase2Config
from rag_lab.experiments.phases.phase2_hybrid.retrieval import DenseIndex


def load_dense(cfg: Phase2Config) -> tuple[DenseIndex, dict]:
    d = cfg.dense_index_dir
    manifest = json.loads((d / "manifest.json").read_text())
    chunks = [Chunk(**json.loads(line)) for line in open(d / "chunks.jsonl")]
    return DenseIndex(np.load(d / "embeddings.npy"), chunks), manifest


def build(cfg: Phase2Config, analyzers: list[str]) -> dict:
    dense, dense_manifest = load_dense(cfg)
    texts = [c.text for c in dense.chunks]
    manifest_path = cfg.index_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {"bm25": {}}
    manifest.update({
        "index": cfg.name,
        "dense_index": cfg.dense_index,
        "corpus_fingerprint": dense_manifest["corpus_fingerprint"],
        "n_chunks": len(texts),
    })
    for name in analyzers:
        t0 = time.monotonic()
        idx = BM25Index.build(texts, analyzer=name, k1=cfg.bm25_k1, b=cfg.bm25_b)
        idx.save(cfg.index_dir / f"bm25_{name}")
        secs = round(time.monotonic() - t0, 1)
        manifest["bm25"][name] = {
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "k1": cfg.bm25_k1, "b": cfg.bm25_b, "vocab_size": len(idx.vocab),
            "nonzeros": int(idx.weights.nnz), "avg_terms_per_chunk": round(idx.avgdl, 1), "seconds": secs,
        }
        print(f"bm25[{name}]: {len(idx.vocab):,} terms, {idx.weights.nnz:,} non-zeros, "
              f"avg {idx.avgdl:.0f} terms/chunk, {secs}s")
    manifest_path.write_text(json.dumps(manifest, indent=2))
    return manifest


def load(cfg: Phase2Config):
    """(DenseIndex, BM25Index, manifest). Checks the BM25 index matches the config and corpus."""
    dense, _ = load_dense(cfg)
    manifest = json.loads((cfg.index_dir / "manifest.json").read_text())
    built = manifest["bm25"].get(cfg.analyzer)
    if built is None:
        raise SystemExit(f"no BM25 index for analyzer {cfg.analyzer!r}; run "
                         f"`uv run python -m rag_lab.experiments.phases.phase2_hybrid.index --analyzer {cfg.analyzer}`")
    if (built["k1"], built["b"]) != (cfg.bm25_k1, cfg.bm25_b):
        raise SystemExit(f"BM25 index was built with k1={built['k1']}, b={built['b']}; config asks for "
                         f"k1={cfg.bm25_k1}, b={cfg.bm25_b}. They are baked into the weights: rebuild.")
    current = corpus_fingerprint(DOCS_PATH)
    if manifest["corpus_fingerprint"] != current:
        print(f"WARNING: index built on corpus {manifest['corpus_fingerprint']}, current corpus is {current}.")
    bm25 = BM25Index.load(cfg.index_dir / f"bm25_{cfg.analyzer}")
    return dense, bm25, manifest


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--analyzer", nargs="+", choices=sorted(ANALYZERS), default=sorted(ANALYZERS))
    args = ap.parse_args()
    build(Phase2Config(), args.analyzer)


if __name__ == "__main__":
    main()
