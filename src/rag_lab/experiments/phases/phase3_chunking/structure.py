"""Moved to rag_lab.ingestion.chunking.structure in Phase 8; this name is the same module object."""

import sys

from rag_lab.ingestion.chunking import structure as _moved

sys.modules[__name__] = _moved
