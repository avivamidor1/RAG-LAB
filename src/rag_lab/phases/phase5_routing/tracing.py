"""Langfuse tracing, or nothing.

Every graph node runs inside `tracer.span(...)`. When tracing is enabled AND Langfuse keys are
configured AND the server answers an auth check, spans go to Langfuse. Otherwise `span()` yields
a no-op object: no network, no exceptions, and the outputs are the same either way (a test
checks this).

Server: the self-hosted Langfuse already running in Docker at http://localhost:3000 (shared
with another project; rag_lab does not run its own stack). One-time setup:
  1. In the Langfuse UI, create a project named "rag-lab" and an API key pair for it.
  2. Put them in the git-ignored .env, next to the URL that is already there:
       LANGFUSE_BASE_URL=http://localhost:3000
       LANGFUSE_PUBLIC_KEY=pk-lf-...
       LANGFUSE_SECRET_KEY=sk-lf-...
  3. Run with `--set trace=true`. Traces land in the rag-lab project, separate from the other one.

Langfuse computes nothing for us: latency, tokens and cost are measured in the pipeline and
attached to the spans, so a trace and an eval run report the same numbers.
"""

import logging
import os
from contextlib import contextmanager

from rag_lab.common.config import ENV_FILE

log = logging.getLogger(__name__)


class _NoopSpan:
    def update(self, **kwargs) -> None:
        pass


NOOP = _NoopSpan()


class Tracer:
    def __init__(self, enabled: bool = False, client=None):
        self.client = client  # tests inject a fake; otherwise created only if enabled and reachable
        self.reason = "injected" if client else "disabled (trace=false)"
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
        try:
            from langfuse import Langfuse

            client = Langfuse(timeout=3)
            if not client.auth_check():
                return None, "no-op: Langfuse auth check failed"
            return client, f"langfuse at {os.environ.get('LANGFUSE_BASE_URL', 'default host')}"
        except Exception as e:  # server down (Docker not running), wrong URL...
            return None, f"no-op: Langfuse unreachable ({type(e).__name__})"

    @contextmanager
    def span(self, name: str, as_type: str = "span", **kwargs):
        if self.client is None:
            yield NOOP
            return
        with self.client.start_as_current_observation(name=name, as_type=as_type, **kwargs) as s:
            yield s

    def trace_id(self) -> str | None:
        return self.client.get_current_trace_id() if self.client else None

    def flush(self) -> None:
        if self.client is not None:
            self.client.flush()
