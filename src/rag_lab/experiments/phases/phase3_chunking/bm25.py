"""Moved to rag_lab.retrieval.bm25 in Phase 8; this name is the same module object."""

import sys

from rag_lab.retrieval import bm25 as _moved

sys.modules[__name__] = _moved
