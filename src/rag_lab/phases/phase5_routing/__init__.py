"""Phase 5: routing, metadata filtering and observability.

The pipeline becomes a LangGraph state machine (graph.py) over a search interface (backend.py):
a router labels the question's source and editions (router.py), retrieval can be restricted to
them, rulebook questions can be rewritten, LARC supplier rows can be fetched whole, and an
evidence grader can trigger one corrective search before generation. Every node can be traced
to a self-hosted Langfuse (tracing.py). Phases 1-4 are imported, never modified.
"""
