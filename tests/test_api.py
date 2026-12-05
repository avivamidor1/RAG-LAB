"""The production API (Phase 8 agent) on the tiny corpus: no network, no models, no Docker."""

import httpx
import openai
import pytest
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient

from rag_lab.agent.memory import make_checkpointer
from rag_lab.api.app import create_app
from rag_lab.api.service import RAGService
from rag_lab.api.settings import Settings
from tests.test_phase6_qdrant import index  # noqa: F401  (fixture)
from tests.test_phase8_agent import ConversationLLM, make8, qdrant_client

pytestmark = pytest.mark.filterwarnings("ignore:.*(Local mode|local Qdrant).*:UserWarning")


def client_for(index, settings=None, llm_ok=True, raise_server_exceptions=True, populated=True, llm=None,
               checkpointer=None):
    settings = settings or Settings(memory="memory")

    def build(_settings):
        return make8(index, qdrant_client(index) if populated else QdrantClient(":memory:"), llm=llm or ConversationLLM(),
                     checkpointer=checkpointer)

    svc = RAGService(settings, factory=build, llm_check=lambda: llm_ok)
    return TestClient(create_app(settings, svc, warmup=False), raise_server_exceptions=raise_server_exceptions), svc


def test_health_search_and_stateless_ask(index):
    c, svc = client_for(index)
    with c:
        h = c.get("/health").json()
        assert h["status"] == "ok" and h["backend"] == "qdrant" and h["config"]["checkpointer"] == "memory"
        r = c.post("/search", json={"question": "service toss height", "top_k": 3})
        body = r.json()
        assert r.status_code == 200 and [s["label"] for s in body["sources"]] == ["S1", "S2", "S3"]
        assert [s["chunk_id"] for s in body["sources"]] == [x.chunk.chunk_id for x in svc.agent.search("service toss height", 3)[0]]
        a = c.post("/ask", json={"question": "how high is the service toss", "include_text": True}).json()
        assert a["answer"].startswith("answer [S1]") and a["citations"] == ["S1", "S2"] and a["invalid_citations"] == ["S9"]
        assert [x["label"] for x in a["citation_refs"]] == ["S1", "S2"] and a["citation_refs"][0]["chunk_id"] == a["sources"][0]["chunk_id"]
        assert a["thread_id"] is None and a["rewritten"] is False and a["search_query"] == "how high is the service toss"
        assert a["latency"]["contextualize_ms"] == 0 and a["cost_usd"] > 0


def test_thread_follow_up_is_rewritten_and_listed(index):
    llm = ConversationLLM(rewrite="tuttle spring rubber")
    c, _ = client_for(index, llm=llm)
    with c:
        first = c.post("/ask", json={"question": "service toss height", "thread_id": "t-1"}).json()
        second = c.post("/ask", json={"question": "and the rubber from that supplier?", "thread_id": "t-1"}).json()
        other = c.post("/ask", json={"question": "Ma Long Olympic", "thread_id": "t-2"}).json()
        assert first["rewritten"] is False and second["rewritten"] is True and other["rewritten"] is False
        assert second["search_query"] == "tuttle spring rubber" and second["latency"]["contextualize_ms"] >= 0  # fake LLM: µs, may round to 0
        assert [k for k, _ in llm.calls] == ["generate", "contextualize", "generate", "generate"]
        turns = c.get("/threads/t-1").json()["turns"]
        assert [t["question"] for t in turns] == ["service toss height", "and the rubber from that supplier?"]
        assert c.get("/threads/unknown").json()["turns"] == []


def test_thread_survives_restart_with_sqlite(index, tmp_path):
    db = tmp_path / "checkpoints.sqlite"
    c1, _ = client_for(index, checkpointer=make_checkpointer("sqlite", db))
    with c1:
        c1.post("/ask", json={"question": "service toss height", "thread_id": "keep"})
    llm = ConversationLLM()
    c2, _ = client_for(index, llm=llm, checkpointer=make_checkpointer("sqlite", db))  # a new server process
    with c2:
        r = c2.post("/ask", json={"question": "and the rubber?", "thread_id": "keep"}).json()
        assert r["rewritten"] and [k for k, _ in llm.calls] == ["contextualize", "generate"]


def test_input_validation(index):
    c, _ = client_for(index)
    with c:
        assert c.post("/ask", json={"question": "valid question", "thread_id": "has space"}).status_code == 422
        assert c.post("/ask", json={"question": "valid question", "thread_id": "x" * 65}).status_code == 422
        assert c.post("/ask", json={"question": "valid question", "top_k": 11}).status_code == 422
        assert c.get("/threads/bad%20id").status_code == 422


def test_api_key_covers_threads(index):
    c, _ = client_for(index, Settings(api_key="k-test", memory="memory"))
    with c:
        assert c.get("/threads/t-1").status_code == 401
        assert c.get("/threads/t-1", headers={"X-API-Key": "k-test"}).status_code == 200
        assert c.get("/health").status_code == 200


def test_errors_map_to_status_codes(index):
    class FailingLLM(ConversationLLM):
        def chat(self, *a, **k):
            raise openai.APIConnectionError(request=httpx.Request("POST", "https://api.invalid"))

    c, _ = client_for(index, llm=FailingLLM())
    with c:
        r = c.post("/ask", json={"question": "service toss height"})
        assert r.status_code == 502 and r.json()["error"] == "llm_error"
    c, _ = client_for(index, llm_ok=False)
    with c:
        assert c.post("/ask", json={"question": "service toss height"}).json()["error"] == "llm_not_configured"
        assert c.post("/search", json={"question": "service toss height"}).status_code == 200
    c, svc = client_for(index)
    with c:
        def down(*a, **k):
            raise httpx.ConnectError("connection refused")
        svc.agent.backend.client.query_points = down
        svc.agent.backend.client.count = down
        assert c.post("/search", json={"question": "service toss height"}).status_code == 503
        assert c.get("/health").status_code == 503


def test_missing_collection_serves_degraded_on_numpy(index):
    c, _ = client_for(index, populated=False)
    with c:
        assert c.get("/health").json()["status"] == "degraded"
        assert c.post("/search", json={"question": "service toss height"}).json()["backend"] == "numpy"


def test_settings_memory(monkeypatch):
    monkeypatch.setenv("RAG_LAB_MEMORY", "memory")
    assert Settings.from_env().memory == "memory"
    assert Settings().memory == "sqlite"
    with pytest.raises(ValueError):
        Settings(memory="redis")


def test_ui_page_is_served_without_a_key(index):
    c, _ = client_for(index, Settings(api_key="k-test", memory="memory"))
    with c:
        r = c.get("/")
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
        assert "Pipeline Inspector" in r.text and "/ask" in r.text and "innerHTML" not in r.text  # text only, no HTML injection
        assert "/" not in c.get("/openapi.json").json()["paths"]


def test_ask_reports_graph_path_calls_and_trace_url(index):
    c, _ = client_for(index, llm=ConversationLLM(rewrite="tuttle spring rubber"))
    with c:
        first = c.post("/ask", json={"question": "service toss height", "thread_id": "g-1"}).json()
        second = c.post("/ask", json={"question": "and the rubber?", "thread_id": "g-1"}).json()
        assert first["graph_path"] == ["retrieve", "generate"]
        assert second["graph_path"] == ["contextualize", "retrieve", "generate"]
        assert [x["node"] for x in second["llm_calls"]] == ["contextualize", "generate"]
        assert second["llm_calls"][1]["input_tokens"] == 500 and second["llm_calls"][1]["cost_usd"] == 0.002
        assert sum(x["cost_usd"] for x in second["llm_calls"]) == pytest.approx(second["cost_usd"])
        assert second["trace_url"] is None and c.get("/health").json()["tracing"] is False  # tracing off


def test_trace_url_only_for_a_local_langfuse(monkeypatch):
    from types import SimpleNamespace

    from rag_lab.agent.tracing import AgentTracer

    client = SimpleNamespace(api=SimpleNamespace(projects=SimpleNamespace(get=lambda: SimpleNamespace(data=[SimpleNamespace(id="p1")]))))
    t = AgentTracer(client=client)
    monkeypatch.setenv("LANGFUSE_BASE_URL", "http://localhost:3000/")
    assert t.trace_url("abc") == "http://localhost:3000/project/p1/traces/abc"
    assert t.trace_url(None) is None
    monkeypatch.setenv("LANGFUSE_BASE_URL", "https://cloud.langfuse.com")
    assert t.trace_url("abc") is None
    assert AgentTracer(enabled=False).trace_url("abc") is None


def openai_429(code: str | None) -> openai.RateLimitError:
    request = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    body = {"message": "You exceeded your current quota", "type": code or "requests", "code": code}
    return openai.RateLimitError("429", response=httpx.Response(429, request=request), body=body)


@pytest.mark.parametrize("exc, status, error", [
    (openai_429("insufficient_quota"), 503, "llm_quota_exhausted"),
    (openai_429("rate_limit_exceeded"), 429, "llm_rate_limited"),
    (openai.APIConnectionError(request=httpx.Request("POST", "https://api.openai.com")), 502, "llm_error"),
])
def test_openai_errors_are_classified(index, exc, status, error):
    class FailingLLM(ConversationLLM):
        def chat(self, *a, **k):
            raise exc

    c, _ = client_for(index, llm=FailingLLM())
    with c:
        r = c.post("/ask", json={"question": "service toss height"})
        assert r.status_code == status and r.json()["error"] == error
        assert ("Retry-After" in r.headers) == (status == 429)
        if error == "llm_quota_exhausted":
            assert "Billing" in r.json()["detail"] and "/search still works" in r.json()["detail"]
        assert c.post("/search", json={"question": "service toss height"}).status_code == 200


def test_favicon_is_empty(index):
    c, _ = client_for(index)
    with c:
        r = c.get("/favicon.ico")
        assert r.status_code == 204 and r.content == b""
