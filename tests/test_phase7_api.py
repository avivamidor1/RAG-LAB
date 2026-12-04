"""Phase 7 API on the tiny corpus: no network, no models, no Docker (in-memory Qdrant, fakes)."""

import asyncio
import time

import httpx
import openai
import pytest
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient

from rag_lab.experiments.phases.phase6_qdrant import indexer
from rag_lab.experiments.phases.phase6_qdrant.config import Phase6Config
from rag_lab.experiments.phases.phase7_api.app import ApiError, Gate, create_app
from rag_lab.experiments.phases.phase7_api.service import RAGService
from rag_lab.experiments.phases.phase7_api.settings import Settings
from tests.test_phase5_routing import ScriptedLLM
from tests.test_phase6_qdrant import index, make6  # noqa: F401  (fixture)

pytestmark = pytest.mark.filterwarnings("ignore:.*(Local mode|local Qdrant).*:UserWarning")


def factory(index, populated=True, llm=None):
    def build(settings):
        client = QdrantClient(":memory:")
        if populated:
            indexer.build(Phase6Config(), client=client, index=index, quiet=True)
        p = make6(index, client, top_k=5)
        p._llm = llm or ScriptedLLM()
        return p
    return build


def client_for(index, settings=None, llm_ok=True, raise_server_exceptions=True, **kw):
    settings = settings or Settings()
    svc = RAGService(settings, factory=factory(index, **kw), llm_check=lambda: llm_ok)
    return TestClient(create_app(settings, svc, warmup=False), raise_server_exceptions=raise_server_exceptions), svc


def test_health_search_and_ask(index):
    c, svc = client_for(index)
    with c:
        h = c.get("/health")
        assert h.status_code == 200 and h.json()["status"] == "ok" and h.json()["backend"] == "qdrant"
        assert h.json()["qdrant"]["points"] == len(index[0].chunks) and h.json()["config"]["fusion"] == "server"

        r = c.post("/search", json={"question": "service toss height", "top_k": 3})
        assert r.status_code == 200 and r.headers["X-Request-ID"] == r.json()["request_id"]
        body = r.json()
        assert [s["label"] for s in body["sources"]] == ["S1", "S2", "S3"]
        direct = svc.pipeline.graph.retrieval.invoke({"question": "service toss height", "k": 3})["retrieved"]
        assert [s["chunk_id"] for s in body["sources"]] == [x.chunk.chunk_id for x in direct]
        assert set(body["latency"]) >= {"search_ms", "rerank_ms", "total_ms", "queued_ms"}
        assert body["sources"][0]["text"] is None

        a = c.post("/ask", json={"question": "how high is the service toss", "include_text": True})
        assert a.status_code == 200
        body = a.json()
        assert body["answer"] == "answer [S1]" and body["citations"] == ["S1"] and body["invalid_citations"] == []
        assert body["sources"][0]["cited"] and not any(s["cited"] for s in body["sources"][1:])
        assert body["sources"][0]["text"] and body["cost_usd"] > 0 and body["latency"]["generate_ms"] > 0


def test_input_validation(index):
    c, _ = client_for(index)
    with c:
        assert c.post("/search", json={"question": "hi"}).status_code == 422
        assert c.post("/ask", json={"question": "valid question", "top_k": 11}).status_code == 422
        assert c.post("/search", json={}).status_code == 422


def test_api_key(index):
    c, _ = client_for(index, Settings(api_key="k-test"))
    with c:
        q = {"question": "service toss height"}
        assert c.post("/search", json=q).status_code == 401
        assert c.post("/search", json=q, headers={"X-API-Key": "wrong"}).status_code == 401
        assert c.post("/search", json=q, headers={"X-API-Key": "k-test"}).status_code == 200
        assert c.get("/health").status_code == 200  # probes need no key


def test_no_llm_key_blocks_ask_not_search(index):
    c, _ = client_for(index, llm_ok=False)
    with c:
        assert c.post("/search", json={"question": "service toss height"}).status_code == 200
        r = c.post("/ask", json={"question": "service toss height"})
        assert r.status_code == 503 and r.json()["error"] == "llm_not_configured"
        assert c.get("/health").json()["llm_configured"] is False


def test_llm_failure_is_502(index):
    class FailingLLM(ScriptedLLM):
        def chat(self, *a, **k):
            raise openai.APIConnectionError(request=httpx.Request("POST", "https://api.invalid"))

    c, _ = client_for(index, llm=FailingLLM())
    with c:
        r = c.post("/ask", json={"question": "service toss height"})
        assert r.status_code == 502 and r.json()["error"] == "llm_error" and "Traceback" not in r.text


def test_backend_down_is_503_and_health_unavailable(index):
    c, svc = client_for(index)
    with c:
        def down(*a, **k):
            raise httpx.ConnectError("connection refused")
        svc.pipeline.backend.client.query_points = down
        svc.pipeline.backend.client.count = down
        r = c.post("/search", json={"question": "service toss height"})
        assert r.status_code == 503 and r.json()["error"] == "backend_unavailable" and r.headers["Retry-After"]
        h = c.get("/health")
        assert h.status_code == 503 and h.json()["status"] == "unavailable" and h.json()["qdrant"]["reachable"] is False


def test_missing_collection_serves_degraded_on_numpy(index, capsys):
    c, _ = client_for(index, populated=False)
    with c:
        h = c.get("/health")
        assert h.status_code == 200 and h.json()["status"] == "degraded" and h.json()["backend"] == "numpy"
        assert c.post("/search", json={"question": "service toss height"}).json()["backend"] == "numpy"


def test_unexpected_error_is_500_with_request_id(index):
    c, svc = client_for(index, raise_server_exceptions=False)
    with c:
        svc.search = lambda *a: 1 / 0
        r = c.post("/search", json={"question": "service toss height"})
        assert r.status_code == 500 and r.json()["request_id"] and "ZeroDivisionError" in r.json()["detail"]
        assert "Traceback" not in r.text


def test_gate_queue_timeout_and_request_timeout():
    async def scenario():
        gate = Gate(Settings(max_concurrency=1, queue_timeout_s=0.1, request_timeout_s=0.15))
        slow = lambda s: (time.sleep(s), {"latency": {}})[1]
        first = asyncio.create_task(gate.run(slow, 0.4))
        await asyncio.sleep(0.02)
        with pytest.raises(ApiError) as busy:  # the only slot is taken: 503 after the queue timeout
            await gate.run(slow, 0.0)
        assert busy.value.status == 503 and "Retry-After" in busy.value.headers
        with pytest.raises(ApiError) as late:  # the first run overshoots its 0.15 s budget: 504
            await first
        assert late.value.status == 504
        assert gate.in_flight == 1  # ...but its thread still runs and still holds the slot
        await asyncio.sleep(0.4)
        assert gate.in_flight == 0
        out, queued = await gate.run(slow, 0.0)  # the slot is free again
        assert queued < 0.05
    asyncio.run(scenario())


def test_settings_from_env(monkeypatch):
    monkeypatch.setenv("RAG_LAB_MAX_CONCURRENCY", "3")
    monkeypatch.setenv("RAG_LAB_SET", "search=hnsw,hnsw_ef=256")
    monkeypatch.setenv("RAG_LAB_API_KEY", "secret-value")
    s = Settings.from_env()
    assert s.max_concurrency == 3 and s.overrides == {"search": "hnsw", "hnsw_ef": "256"}
    assert "secret-value" not in repr(s)
    with pytest.raises(ValueError):
        Settings(max_concurrency=0)


def test_readme_benchmark_table_is_current():
    """The README table is generated from results/; editing either without regenerating fails here."""
    from rag_lab.eval.benchmark_table import README, render, splice

    assert splice(README.read_text(), render()) == README.read_text(), \
        "run `uv run python -m rag_lab.eval.benchmark_table`"
