"""Moved to rag_lab.ingestion.qdrant_indexer in Phase 8. This module re-exports it and keeps the
Phase 6 command line, so experiment collections still read Phase6Config:

  uv run python -m rag_lab.experiments.phases.phase6_qdrant.indexer --set quantization=int8
"""

import argparse

from rag_lab.core.config import apply_overrides
from rag_lab.experiments.phases.phase6_qdrant.config import Phase6Config
from rag_lab.ingestion.qdrant_indexer import (  # noqa: F401
    DENSE, FILTER_FIELDS, MANIFEST_DIR, SPARSE, build, collection_config, create, filter_fields, idf,
    is_complete, payload, points, sparse_rows, wait_green)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE")
    ap.add_argument("--recreate", action="store_true", help="drop the collection first")
    args = ap.parse_args()
    build(apply_overrides(Phase6Config(), dict(s.split("=", 1) for s in args.set)), recreate=args.recreate)


if __name__ == "__main__":
    main()
