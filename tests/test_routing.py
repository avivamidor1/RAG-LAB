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
    routed = make8(index, client, router=FixedRouter({"source": "larc"}), route="jev")
    assert {"route_filters"} <= set(routed.retrieval.get_graph().nodes) and {"route_filters"} <= set(routed.chat.get_graph().nodes)
    chunks, report = routed.search("service toss height", 3)
    assert chunks and {c.chunk.source for c in chunks} == {"larc"} and report["route"]["applied"]
    assert {c.chunk.source for c in plain.search("service toss height", 3)[0]} != {"larc"}  # unfiltered differs
    unrouted = make8(index, client, router=FixedRouter({}), route="jev")  # low confidence: same as no routing
    assert [c.chunk.chunk_id for c in unrouted.search("service toss height", 3)[0]] == \
        [c.chunk.chunk_id for c in plain.search("service toss height", 3)[0]]


def test_follow_up_is_routed_on_the_rewrite(index):
    router = FixedRouter({"source": "larc"})
    agent = make8(index, qdrant_client(index), llm=ConversationLLM(rewrite="tuttle spring rubber"), router=router, route="jev")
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
    svc = RAGService(s, factory=lambda _: make8(index, qdrant_client(index), router=FixedRouter({"source": "larc"}), route="jev"),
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


# ------------------------------------------------------------------ v1.3: prompt/policy v2 and dedupe

from rag_lab.agent.routing import EDITIONS_V2, QUESTIONS_V2, SOURCES_V2, decide_v2  # noqa: E402


def test_v2_labels():
    assert set(SOURCES_V2) == {"rulebook", "larc", "wikipedia", "reddit", "mixed"}
    assert "pingpongo" in SOURCES_V2["rulebook"] and "2024-2026" in SOURCES_V2["reddit"]
    assert {"none", "multiple", "larc:2026-04", "rulebook:2026"} <= set(EDITIONS_V2)


@pytest.mark.parametrize("src, ed, filters, dedupe", [
    ({"larc": 0.6, "reddit": 0.4}, {"larc:2018B": 0.95, "none": 0.05}, {"source": "larc", "edition": "2018B"}, False),  # edition wins
    ({"rulebook": 0.97, "wikipedia": 0.03}, {"none": 0.98, "multiple": 0.02}, {"source": "rulebook"}, True),
    ({"rulebook": 0.97, "wikipedia": 0.03}, {"multiple": 0.95, "none": 0.05}, {"source": "rulebook"}, False),  # no edition, no dedupe
    ({"reddit": 0.95, "wikipedia": 0.05}, {"none": 1.0}, {"source": "reddit"}, True),
    ({"reddit": 0.85, "wikipedia": 0.15}, {"none": 1.0}, {}, True),
    ({"mixed": 0.97, "reddit": 0.03}, {"rulebook:2026": 0.6, "none": 0.4}, {}, False),
])
def test_decide_v2(src, ed, filters, dedupe):
    out = decide_v2(answers(src, ed), 0.9)
    assert out["filters"] == filters and out["applied"] is bool(filters) and out["dedupe"] is dedupe and out["reason"]


def test_router_v2_sends_v2_questions_and_keys_by_prompt(tmp_path):
    seen = []

    class Client(FakeClient):
        def decide(self, state, questions):
            seen.append(questions)
            return jev_response({"rulebook": 0.99, "mixed": 0.01}, {"none": 0.99, "multiple": 0.01})

    c = Client()
    v1, v2 = JevRouter(client=c), JevRouter(client=c, prompt="v2")
    assert v1.key("q") != v2.key("q")
    r = v2.route("q")
    assert seen[-1] is QUESTIONS_V2 and r["prompt"] == "v2" and r["dedupe"] and r["filters"] == {"source": "rulebook"}
    with pytest.raises(ValueError):
        JevRouter(client=c, prompt="v9")


def rb(cid, edition, header_tail, text, score):
    from rag_lab.core.types import Chunk, RetrievedChunk

    title = "ITTF Statutes" if edition == "2026" else "ITTF Handbook"
    c = Chunk(chunk_id=cid, doc_id=f"rulebook:{edition}", source="rulebook", title=title, text=text, char_start=0,
              char_end=len(text), n_tokens=10, metadata={"edition": edition, "header": f"{title} {edition} › {header_tail}"})
    return RetrievedChunk(rank=0, score=score, chunk=c)


BALL_2026 = "2.3 THE BALL The ball shall be spherical, with a diameter of 40mm. The ball shall weigh 2.7g. The ball shall be made of plastic material and shall be white or orange, and matt."
BALL_2020 = "2.3 THE BALL The ball shall be spherical, with a diameter of 40mm. The ball shall weigh 2.7g. The ball shall be made of celluloid or similar plastics material and shall be white or orange, and matt."


def test_dedupe_collapses_cross_edition_copies_only():
    from rag_lab.core.types import Chunk, RetrievedChunk
    from rag_lab.retrieval.dedupe import dedupe_rulebook

    other = RetrievedChunk(rank=0, score=4.0, chunk=Chunk("wikipedia:1#c0", "wikipedia:1", "wikipedia", "t", BALL_2026, 0, 1, 5, {}))
    ranked = [rb("rulebook:2026#c124", "2026", "The Laws › 2.3 THE BALL", BALL_2026, 6.0),
              rb("rulebook:2025#c124", "2025", "The Laws › 2.3 THE BALL", BALL_2026, 5.9),   # identical copy
              rb("rulebook:2020#c57", "2020", "The Laws › 2.3 THE BALL", BALL_2020, 5.5),    # reworded copy (J ~0.75)
              other,                                                                         # not rulebook: kept
              rb("rulebook:2026#c125", "2026", "The Laws › 2.3 THE BALL", "Part two of the section about something else entirely", 5.0),
              rb("rulebook:2026#c130", "2026", "The Laws › 2.4 THE RACKET", "The racket may be of any size, shape or weight", 4.5)]
    kept, collapsed = dedupe_rulebook(ranked)
    assert collapsed == ["rulebook:2025#c124", "rulebook:2020#c57"]
    assert [r.chunk.chunk_id for r in kept] == ["rulebook:2026#c124", "wikipedia:1#c0", "rulebook:2026#c125", "rulebook:2026#c130"]
    assert [r.rank for r in kept] == [1, 2, 3, 4] and kept[0].score == 6.0  # best copy kept, nothing moved down


def test_dedupe_never_merges_parts_of_one_edition():
    from rag_lab.retrieval.dedupe import dedupe_rulebook

    same = [rb("rulebook:2026#c1", "2026", "S › 1", BALL_2026, 3.0), rb("rulebook:2026#c2", "2026", "S › 1", BALL_2026, 2.0)]
    assert dedupe_rulebook(same)[1] == []


def test_search_dedupe_flag_reaches_retrieval(index):
    agent = make8(index, qdrant_client(index))
    plain = agent.retriever.search("service toss height", 3)
    deduped = agent.retriever.search("service toss height", 3, dedupe=True)
    assert plain.collapsed == [] and len(deduped.retrieved) <= 3
    assert [r.rank for r in deduped.retrieved] == list(range(1, len(deduped.retrieved) + 1))


# --- policy "edition" (v1.3 frozen for the H9 gate) -------------------------------------------

def _answers(src, ed):
    return {"source": {"probabilities": src}, "edition": {"probabilities": ed}}


def test_edition_policy_never_filters_on_source_alone():
    from rag_lab.agent.routing import decide_edition
    out = decide_edition(_answers({"wikipedia": 0.99, "reddit": 0.01}, {"none": 0.97}), 0.9)
    assert out["filters"] == {} and not out["applied"] and out["dedupe"]
    assert "advisory" in out["reason"]


def test_edition_policy_keeps_confident_edition_filter():
    from rag_lab.agent.routing import decide_edition
    out = decide_edition(_answers({"rulebook": 0.6, "wikipedia": 0.4}, {"rulebook:2022": 0.95, "none": 0.05}), 0.9)
    assert out["filters"] == {"source": "rulebook", "edition": "2022"} and out["applied"] and not out["dedupe"]


def test_edition_policy_multiple_is_unfiltered():
    from rag_lab.agent.routing import decide_edition
    out = decide_edition(_answers({"rulebook": 0.99}, {"multiple": 0.96}), 0.9)
    assert out["filters"] == {} and not out["dedupe"]


def test_router_policy_pairing_and_default():
    import pytest
    from rag_lab.agent.routing import JevRouter

    class C:
        provider, model = "typesafe", "jev-1.14.0"
    assert JevRouter(client=C(), prompt="v2").policy == "v2"
    assert JevRouter(client=C(), prompt="v2", policy="edition").policy == "edition"
    with pytest.raises(ValueError):
        JevRouter(client=C(), prompt="v1", policy="edition")
    r = JevRouter(client=C(), prompt="v2", policy="edition")
    assert r.key("q") == JevRouter(client=C(), prompt="v2").key("q")  # saved answers replay across policies


def test_config_serves_edition_policy_by_default():
    from rag_lab.core.config import RAGConfig
    assert RAGConfig().route_policy == "edition" and RAGConfig().route == "off"


# --- H9 final: route off by default, selectable per request; dedupe on by default ("auto") ---------

def test_names_edition_cues():
    from rag_lab.retrieval.dedupe import names_edition
    assert names_edition("What did the 2022 Handbook say about towels?")
    assert names_edition("Is it on the 2017A list?") and names_edition("How did the ball rule change?")
    assert not names_edition("How high must the service toss be?")


def test_route_is_selectable_per_request(index):
    client = qdrant_client(index)
    agent = make8(index, client, router=FixedRouter({"source": "larc"}))  # route="off" default, router wired
    chunks, report = agent.search("service toss height", 3)
    assert report["route"] == {} and {c.chunk.source for c in chunks} != {"larc"}
    chunks, report = agent.search("service toss height", 3, route="jev")
    assert report["route"]["applied"] and {c.chunk.source for c in chunks} == {"larc"}


def test_route_jev_without_router_is_refused(index):
    import pytest
    from rag_lab.agent.graph import RouteUnavailable
    with pytest.raises(RouteUnavailable):
        make8(index, qdrant_client(index)).search("service toss height", 3, route="jev")


def test_dedupe_auto_by_default_and_skipped_when_edition_named(index):
    agent = make8(index, qdrant_client(index))
    assert agent.search("service toss height", 3)[1]["dedupe"]["by"] == "auto"
    assert agent.search("service toss height", 3)[1]["dedupe"]["on"]
    assert not agent.search("service toss height in the 2022 edition", 3)[1]["dedupe"]["on"]
    off = make8(index, qdrant_client(index), dedupe="off")
    assert off.search("service toss height", 3)[1]["dedupe"] == {"on": False, "by": "off", "collapsed": []}


def test_api_route_toggle_and_dedupe_field(index):
    from fastapi.testclient import TestClient

    from rag_lab.api.app import create_app
    from rag_lab.api.service import RAGService
    from rag_lab.api.settings import Settings

    s = Settings(memory="memory")
    svc = RAGService(s, factory=lambda _: make8(index, qdrant_client(index), router=FixedRouter({"source": "larc"})),
                     llm_check=lambda: True)
    with TestClient(create_app(s, svc, warmup=False)) as c:
        off = c.post("/search", json={"question": "service toss height"}).json()
        assert off["route"] is None and off["dedupe"]["by"] == "auto"
        on = c.post("/search", json={"question": "service toss height", "route": "jev"}).json()
        assert on["route"]["filters"] == {"source": "larc"} and on["dedupe"]["by"] == "jev"
        a = c.post("/ask", json={"question": "service toss height", "route": "jev"}).json()
        assert a["graph_path"] == ["route_filters", "retrieve", "generate"]
        assert c.post("/search", json={"question": "service toss height", "route": "maybe"}).status_code == 422
        h = c.get("/health").json()
        assert h["routing"]["selectable"] and h["routing"]["default"] == "off"
    bare = RAGService(s, factory=lambda _: make8(index, qdrant_client(index)), llm_check=lambda: True)
    with TestClient(create_app(s, bare, warmup=False)) as c:
        r = c.post("/search", json={"question": "service toss height", "route": "jev"})
        assert r.status_code == 400 and r.json()["error"] == "route_unavailable"
