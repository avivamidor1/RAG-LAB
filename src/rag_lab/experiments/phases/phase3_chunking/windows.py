"""Moved to rag_lab.ingestion.chunking.windows in Phase 8; this name is the same module object."""

import sys

from rag_lab.ingestion.chunking import windows as _moved

sys.modules[__name__] = _moved
