"""Moved to rag_lab.retrieval.qdrant in Phase 8; this name is the same module object."""

import sys

from rag_lab.retrieval import qdrant as _moved

sys.modules[__name__] = _moved
