"""Langfuse for the agent, or nothing.

LangGraph reports every node to LangChain callbacks, so Langfuse's CallbackHandler traces the
graph with no code in the nodes: one trace per invoke, one span per node, with the node's input
and output state (small: ids, not chunk text). The thread id becomes the Langfuse session, so a
conversation shows as one session with a trace per turn.

Our LLM calls go through core.llm, not LangChain, so `generation()` records each one as a Langfuse
generation (model, tokens, cost, latency measured by us) inside the current node span.

Disabled, missing keys, or server down: no handler, no-op generations, identical outputs.
Only a localhost Langfuse is used (the self-hosted one from Phase 5; nothing leaves the machine).
"""

import os
from contextlib import contextmanager
from urllib.parse import urlparse

from rag_lab.core.paths import ENV_FILE


class _Noop:
    def update(self, **kwargs) -> None:
        pass


def langfuse_host() -> str:
    return os.environ.get("LANGFUSE_BASE_URL") or os.environ.get("LANGFUSE_HOST") or ""


def is_local(url: str) -> bool:
    return urlparse(url).hostname in ("localhost", "127.0.0.1", "::1")


class AgentTracer:
    def __init__(self, enabled: bool = False, client=None, handler_factory=None):
        self.client, self.reason = client, "injected" if client else "disabled (trace=false)"
        self._handler_factory = handler_factory
        if enabled and client is None:
            self.client, self.reason = self._connect()

    @property
    def active(self) -> bool:
        return self.client is not None

    @staticmethod
    def _connect():
        if ENV_FILE.exists():
            from dotenv import load_dotenv

            load_dotenv(ENV_FILE, override=False)
        if not (os.environ.get("LANGFUSE_PUBLIC_KEY") and os.environ.get("LANGFUSE_SECRET_KEY")):
            return None, "no-op: LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY not set"
        if not is_local(langfuse_host()):
            return None, "no-op: LANGFUSE_BASE_URL is not localhost"
        try:
            from langfuse import Langfuse

            client = Langfuse(timeout=3)
            if not client.auth_check():
                return None, "no-op: Langfuse auth check failed"
            return client, f"langfuse at {langfuse_host()}"
        except Exception as e:  # server down, wrong URL...
            return None, f"no-op: Langfuse unreachable ({type(e).__name__})"

    def invoke_config(self, thread_id: str | None = None, tags: list[str] | None = None) -> dict:
        """Callbacks + metadata for graph.invoke(config=...). Empty when tracing is off."""
        if not self.active:
            return {}
        if self._handler_factory:
            handler = self._handler_factory()
        else:
            from langfuse.langchain import CallbackHandler

            handler = CallbackHandler()
        meta = {"langfuse_tags": tags or ["rag-lab", "phase8"]}
        if thread_id:
            meta["langfuse_session_id"] = thread_id
        return {"callbacks": [handler], "metadata": meta}

    def trace_url(self, trace_id: str | None) -> str | None:
        """Link to a trace in the local Langfuse UI (the project id is looked up once)."""
        if not (self.active and trace_id and is_local(langfuse_host())):
            return None
        if not hasattr(self, "_project_id"):
            try:
                projects = self.client.api.projects.get().data
                self._project_id = projects[0].id if projects else None
            except Exception:
                self._project_id = None
        if not self._project_id:
            return None
        return f"{langfuse_host().rstrip('/')}/project/{self._project_id}/traces/{trace_id}"

    @contextmanager
    def generation(self, name: str, **kwargs):
        if not self.active:
            yield _Noop()
            return
        with self.client.start_as_current_observation(name=name, as_type="generation", **kwargs) as g:
            yield g

    def flush(self) -> None:
        if self.active:
            self.client.flush()
