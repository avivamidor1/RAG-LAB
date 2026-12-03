"""Reading the normalized corpus (output of Phase 0)."""

import hashlib
import json
from collections.abc import Iterator
from pathlib import Path

from rag_lab.common.config import DOCS_PATH


def iter_documents(path: Path = DOCS_PATH) -> Iterator[dict]:
    with open(path) as f:
        for line in f:
            yield json.loads(line)


def load_documents(doc_ids: set[str], path: Path = DOCS_PATH) -> dict[str, dict]:
    """Load only the documents whose id is in `doc_ids`."""
    return {d["doc_id"]: d for d in iter_documents(path) if d["doc_id"] in doc_ids}


def corpus_fingerprint(path: Path = DOCS_PATH) -> str:
    """First 12 hex chars of the file's sha256: ties every index and eval run to a corpus."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()[:12]
