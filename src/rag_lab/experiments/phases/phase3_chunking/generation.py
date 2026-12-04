"""Moved to rag_lab.agent.sources in Phase 8; this name is the same module object."""

import sys

from rag_lab.agent import sources as _moved

sys.modules[__name__] = _moved
