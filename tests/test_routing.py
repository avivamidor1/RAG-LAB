"""v1.2 route_filters: Jev decision rule, HTTP client (both providers), router fallbacks and cache,
and the filter reaching retrieval and the API. No network: httpx.MockTransport and fake routers."""

import json

import httpx
import pytest

from rag_lab.agent import routing
from rag_lab.agent.routing import EDITIONS, QUESTIONS, SOURCES, JevClient, JevError, JevRouter, decide
from tests.test_phase6_qdrant import index  # noqa: F401  (fixture)
from tests.test_phase8_agent import ConversationLLM, make8, qdrant_client

pytestmark = pytest.mark.filterwarnings("ignore:.*(Local mode|local Qdrant).*:UserWarning")


def answers(src: dict, ed: dict) -> dict:
    top = lambda d: max(d, key=d.get)
    return {"source": {"type": "choice", "choice": top(src), "confidence": max(src.values()), "probabilities": src},
            "edition": {"type": "choice", "choice": top(ed), "confidence": max(ed.values()), "probabilities": ed}}


def jev_response(src: dict, ed: dict, tokens: int = 500) -> dict:
    return {"model": "jev-1.14.0", "answers": answers(src, ed), "usage": {"input_tokens": tokens, "output_tokens": 40}}


# ------------------------------------------------------------------ the pre-registered rule

def test_labels_cover_the_indexed_editions():
    assert set(SOURCES) == {"rulebook", "larc", "wikipedia", "reddit", "mixed"}
    eds = {k.split(":", 1)[1] for k in EDITIONS if k != "none"}
    assert eds == {"2018", "2020", "2021", "2022", "2023", "2024", "2025", "2026", "2016B", "2017A", "2018B", "2026-04"}
    assert "larc:2026-04" in EDITIONS and "rulebook:2026" in EDITIONS  # the two "2026"s stay distinct
    assert {q["type"] for q in QUESTIONS.values()} == {"choice"}


@pytest.mark.parametrize("src, ed, filters, applied", [
    ({"larc": 0.95, "reddit": 0.05}, {"larc:2026-04": 0.93, "none": 0.07}, {"source": "larc", "edition": "2026-04"}, True),
    ({"rulebook": 0.97, "larc": 0.03}, {"rulebook:2026": 0.92, "larc:2026-04": 0.08}, {"source": "rulebook", "edition": "2026"}, True),
    ({"rulebook": 0.97, "larc": 0.03}, {"rulebook:2026": 0.6, "rulebook:2025": 0.4}, {"source": "rulebook"}, True),  # weak edition
    ({"rulebook": 0.97, "larc": 0.03}, {"larc:2017A": 0.95, "none": 0.05}, {"source": "rulebook"}, True),  # edition of another source
    ({"reddit": 0.95, "wikipedia": 0.05}, {"none": 0.99, "rulebook:2026": 0.01}, {"source": "reddit"}, True),
    ({"reddit": 0.89, "wikipedia": 0.11}, {"none": 1.0}, {}, False),  # below 0.9: search everything
    ({"mixed": 0.96, "reddit": 0.04}, {"none": 1.0}, {}, False),  # mixed never filters
])
def test_decide(src, ed, filters, applied):
    out = decide(answers(src, ed), 0.9)
    assert out["filters"] == filters and out["applied"] is applied and out["reason"]
    assert out["probabilities"]["source"] == src


def test_decide_without_answers_is_unfiltered():
    assert decide({}, 0.9)["applied"] is False


# ------------------------------------------------------------------ HTTP client

def mock_client(provider, handler, monkeypatch):
    monkeypatch.setenv("TYPESAFE_API_KEY", "ts-test")
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "acc123")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "cf-test")
    monkeypatch.delenv("TYPESAFE_BASE_URL", raising=False)
    return JevClient(provider, http=httpx.Client(transport=httpx.MockTransport(handler)))


def test_typesafe_request_shape(monkeypatch):
    seen = {}

    def handler(req):
        seen.update(url=str(req.url), auth=req.headers["authorization"], body=json.loads(req.content))
        return httpx.Response(200, json=jev_response({"larc": 1.0}, {"none": 1.0}))

    out = mock_client("typesafe", handler, monkeypatch).decide("q", QUESTIONS)
    assert seen["url"] == "https://api.typesafe.ai/v1/systemone" and seen["auth"] == "Bearer ts-test"
    assert seen["body"] == {"model": "jev-1.14.0", "state": "q", "questions": QUESTIONS}
    assert out["answers"]["source"]["choice"] == "larc"


def test_cloudflare_request_shape_and_envelope(monkeypatch):
    seen = {}

    def handler(req):
        seen.update(url=str(req.url), auth=req.headers["authorization"], body=json.loads(req.content))
        return httpx.Response(200, json={"result": jev_response({"reddit": 1.0}, {"none": 1.0}), "success": True,
                                         "errors": [], "messages": []})

    out = mock_client("cloudflare", handler, monkeypatch).decide("q", QUESTIONS)
    assert seen["url"] == "https://api.cloudflare.com/client/v4/accounts/acc123/ai/run" and seen["auth"] == "Bearer cf-test"
    assert seen["body"] == {"model": "typesafe/jev", "input": {"state": "q", "questions": QUESTIONS}}
    assert out["answers"]["source"]["choice"] == "reddit"  # envelope unwrapped


def test_client_retries_once_then_fails(monkeypatch):
    monkeypatch.setattr(routing.time, "sleep", lambda s: None)
    calls = []

    def flaky(req):
        calls.append(1)
        return httpx.Response(429) if len(calls) == 1 else httpx.Response(200, json=jev_response({"larc": 1.0}, {"none": 1.0}))

    assert mock_client("typesafe", flaky, monkeypatch).decide("q", QUESTIONS)["answers"] and len(calls) == 2
    with pytest.raises(JevError, match="HTTP 401"):
        mock_client("typesafe", lambda req: httpx.Response(401), monkeypatch).decide("q", QUESTIONS)


def test_provider_from_env(monkeypatch):
    monkeypatch.setattr(routing, "ENV_FILE", routing.Path("/nonexistent/.env"))
    for k in ("TYPESAFE_API_KEY", "CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    assert routing.provider_from_env() is None
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "a")
    assert routing.provider_from_env() is None  # needs both Cloudflare values
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "t")
    assert routing.provider_from_env() == "cloudflare"
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    assert routing.provider_from_env() == "typesafe" and routing.provider_from_env("cloudflare") == "cloudflare"


# ------------------------------------------------------------------ router

class FakeClient:
    provider, model = "typesafe", "jev-1.14.0"

    def __init__(self, response=None, error=None):
        self.response, self.error, self.calls = response, error, 0

    def decide(self, state, questions):
        self.calls += 1
        if self.error:
            raise JevError(self.error)
        return self.response


def test_router_fallbacks(monkeypatch):
    monkeypatch.setattr(routing, "provider_from_env", lambda pref="auto": None)
    r = JevRouter().route("anything")
    assert r["applied"] is False and r["error"] == "not_configured" and "TYPESAFE_API_KEY" in r["reason"]
    r = JevRouter(client=FakeClient(error="HTTP 503")).route("anything")
    assert r["applied"] is False and "unfiltered" in r["reason"] and r["filters"] == {}


def test_router_cache_and_cost(tmp_path):
    fake = FakeClient(jev_response({"larc": 0.99, "mixed": 0.01}, {"larc:2017A": 0.95, "none": 0.05}, tokens=1000))
    path = tmp_path / "jev.jsonl"
    r1 = JevRouter(client=fake, cache_path=path).route("Tuttle rubbers in LARC 2017A")
    r2 = JevRouter(client=fake, cache_path=path).route("Tuttle rubbers in LARC 2017A")  # a new process
    assert fake.calls == 1 and r1["filters"] == r2["filters"] == {"source": "larc", "edition": "2017A"}
    assert r1["cost_usd"] == pytest.approx(1000 * 0.042e-6) and r2["cost_usd"] == 0.0 and r2["cached"]


# ------------------------------------------------------------------ graph, retrieval, API

class FixedRouter:
    reason = "fixed"

    def __init__(self, filters):
        self.filters, self.queries = filters, []

    def route(self, query):
        self.queries.append(query)
        return {"method": "jev", "applied": bool(self.filters), "filters": self.filters, "threshold": 0.9,
                "probabilities": {"source": {"larc": 0.97}}, "reason": "fixed", "cost_usd": 1e-5, "latency_s": 0.01}


def test_route_off_leaves_the_graph_unchanged(index):
    agent = make8(index, qdrant_client(index))
    assert "route_filters" not in agent.chat.get_graph().nodes and agent.router is None


def test_filter_reaches_retrieval(index):
    client = qdrant_client(index)
    plain = make8(index, client)
    routed = make8(index, client, router=FixedRouter({"source": "larc"}))
    assert {"route_filters"} <= set(routed.retrieval.get_graph().nodes) and {"route_filters"} <= set(routed.chat.get_graph().nodes)
    chunks, report = routed.search("service toss height", 3)
    assert chunks and {c.chunk.source for c in chunks} == {"larc"} and report["route"]["applied"]
    assert {c.chunk.source for c in plain.search("service toss height", 3)[0]} != {"larc"}  # unfiltered differs
    unrouted = make8(index, client, router=FixedRouter({}))  # low confidence: same as no routing
    assert [c.chunk.chunk_id for c in unrouted.search("service toss height", 3)[0]] == \
        [c.chunk.chunk_id for c in plain.search("service toss height", 3)[0]]


def test_follow_up_is_routed_on_the_rewrite(index):
    router = FixedRouter({"source": "larc"})
    agent = make8(index, qdrant_client(index), llm=ConversationLLM(rewrite="tuttle spring rubber"), router=router)
    _, thread = agent.ask("service toss height", None)
    ans, _ = agent.ask("and the rubber?", thread)
    assert router.queries == ["service toss height", "tuttle spring rubber"]
    assert ans.info["route"]["filters"] == {"source": "larc"} and ans.info["extra_cost_usd"] > 0


def test_api_reports_the_route(index):
    from fastapi.testclient import TestClient

    from rag_lab.api.app import create_app
    from rag_lab.api.service import RAGService
    from rag_lab.api.settings import Settings

    s = Settings(memory="memory")
    svc = RAGService(s, factory=lambda _: make8(index, qdrant_client(index), router=FixedRouter({"source": "larc"})),
                     llm_check=lambda: True)
    with TestClient(create_app(s, svc, warmup=False)) as c:
        a = c.post("/ask", json={"question": "service toss height"}).json()
        assert a["graph_path"] == ["route_filters", "retrieve", "generate"]
        assert a["route"]["applied"] and a["route"]["filters"] == {"source": "larc"} and a["latency"]["route_ms"] > 0
        assert {x["source"] for x in a["sources"]} == {"larc"}
        assert c.post("/search", json={"question": "service toss height"}).json()["route"]["filters"] == {"source": "larc"}
        assert "routeBlock" in c.get("/").text


def test_c3_summary_applies_h8():
    from rag_lab.experiments.phases.phase8_agent import c3_route_jev as c3

    def r(qid, c1_rank, jev_rank, off_c1, off_jev, verdict, filters):
        side = lambda rank, off: {"has_evidence": True, "hit5": bool(rank and rank <= 5), "rr10": 1 / rank if rank and rank <= 10 else 0.0,
                                  "first_rank": rank, "top5": [], "off_source_top5": off}
        return {"id": qid, "type": "t", "gold_source_types": ["larc"], "c1": side(c1_rank, off_c1), "jev": side(jev_rank, off_jev),
                "route": {"filters": filters, "applied": bool(filters), "latency_s": 0.2, "probabilities": {"source": {"larc": 0.95}}},
                "route_verdict": verdict}

    good = [r("a", 2, 1, 2, 0, "right", {"source": "larc"}), r("b", 1, 1, 1, 0, "right", {"source": "larc"})]
    _, v = c3.summarize(good, 0.001, 0.9)
    assert v["h8_holds"] and v["better"] == 1 and v["worse"] == 0 and v["route_verdicts"]["right"] == 2
    bad = good + [r("c", 1, None, 0, 5, "wrong", {"source": "reddit"})]
    _, v = c3.summarize(bad, 0.001, 0.9)
    assert not v["h8_holds"] and v["lost_hit5"] == ["c"] and not v["criteria"]["hit5_ge_c1"]
