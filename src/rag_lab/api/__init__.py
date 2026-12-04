"""The served API (Phase 8): the LangGraph agent over HTTP, with per-thread conversations.

  uv run uvicorn rag_lab.api.app:app --host 127.0.0.1 --port 8000

Phase 7's API (rag_lab.experiments.phases.phase7_api) is kept frozen as measured; this one serves
rag_lab.agent.RAGAgent instead of Phase6Pipeline. Same gate, timeouts, error mapping and logs;
POST /ask takes an optional thread_id, and GET /threads/{thread_id} returns a conversation.
"""
