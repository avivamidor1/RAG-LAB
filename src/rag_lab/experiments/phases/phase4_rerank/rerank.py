"""Moved to rag_lab.retrieval.rerank in Phase 8; this name is the same module object."""

import sys

from rag_lab.retrieval import rerank as _moved

sys.modules[__name__] = _moved
