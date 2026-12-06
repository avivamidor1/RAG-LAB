"""Phase 8 agent on the tiny corpus: no network, no models, no Docker (in-memory Qdrant, fakes)."""

import json
import pickle

import pytest
from qdrant_client import QdrantClient

from rag_lab.agent.graph import RAGAgent
from rag_lab.agent.memory import make_checkpointer, thread_config
from rag_lab.agent.nodes import parse_citations
from rag_lab.agent.prompts import ANSWER_PROMPT, CONTEXTUALIZE_SYSTEM, CONTEXTUALIZE_SYSTEM_V2, answer_messages
from rag_lab.agent.sources import build_messages
from rag_lab.agent.sources import parse_citations as parse_citation_ids
from rag_lab.agent.tracing import AgentTracer, is_local
from rag_lab.core.config import RAGConfig
from rag_lab.core.types import Chunk, LLMResult, RetrievedChunk
from rag_lab.experiments.phases.phase6_qdrant import indexer
from rag_lab.experiments.phases.phase6_qdrant.config import Phase6Config
from rag_lab.retrieval.rerank import CrossEncoderReranker
from tests.test_phase5_routing import FakeCrossEncoder, FakeEmbedder
from tests.test_phase6_qdrant import QUERIES, index, make6  # noqa: F401  (fixture)

pytestmark = pytest.mark.filterwarnings("ignore:.*(Local mode|local Qdrant).*:UserWarning")
SMALL = dict(candidates=10, rerank_depth=10, top_k=3)


class ConversationLLM:
    """Answers "answer [S1]"; rewrites a follow-up to a scripted standalone question."""

    def __init__(self, rewrite="tuttle spring rubber 2017A", fail_rewrite=False):
        self.rewrite, self.fail_rewrite, self.calls = rewrite, fail_rewrite, []

    def chat(self, messages, model, temperature=0.0, max_tokens=800, seed=None):
        is_rewrite = messages[0]["content"] in (CONTEXTUALIZE_SYSTEM, CONTEXTUALIZE_SYSTEM_V2)
        self.calls.append(("contextualize" if is_rewrite else "generate", messages))
        if is_rewrite:
            if self.fail_rewrite:
                raise TimeoutError("upstream")
            return LLMResult(self.rewrite, model, 120, 12, 0.0001, 0.3)
        return LLMResult("answer [S1] and [S2][S9]", model, 500, 20, 0.002, 0.5)


def qdrant_client(index):
    client = QdrantClient(":memory:")
    indexer.build(RAGConfig(), client=client, index=index, quiet=True)
    return client


def make8(index, client=None, llm=None, checkpointer=None, tracer=None, router=None, **cfg):
    return RAGAgent(RAGConfig(**{**SMALL, **cfg}), llm=llm or ConversationLLM(), index=index, router=router,
                    qdrant_client=client, embedder=FakeEmbedder(),
                    reranker=CrossEncoderReranker("fake", model=FakeCrossEncoder()),
                    checkpointer=checkpointer if checkpointer is not None else make_checkpointer("memory"), tracer=tracer)


def ids(rs):
    return [r.chunk.chunk_id for r in rs]


# ---------------------------------------------------------------- G0 on the tiny corpus: single turn = C1

@pytest.mark.parametrize("backend", ["qdrant", "numpy"])
def test_single_turn_retrieval_equals_phase6(index, backend):
    client = qdrant_client(index)
    agent = make8(index, client, backend=backend)
    p6 = make6(index, client, backend=backend)
    assert type(agent.backend).__name__ == ("QdrantBackend" if backend == "qdrant" else "NumpyBackend")
    for q in QUERIES:
        for k in (1, 3, 8):
            a, b = agent.retrieve(q, k), p6.retrieve(q, k)
            assert ids(a) == ids(b) and [r.score for r in a] == [r.score for r in b]
    assert agent.last_timing["n_llm_calls"] == 0


def test_single_turn_answer_sends_the_phase3_prompt_byte_for_byte(index):
    client = qdrant_client(index)
    llm = ConversationLLM()
    agent, p6 = make8(index, client, llm=llm), make6(index, client)
    p6._llm = ConversationLLM()
    for q in QUERIES[:5]:
        a, b = agent.answer(q), p6.answer(q)
        assert a.messages == b.messages == build_messages(q, b.retrieved)
        assert ids(a.retrieved) == ids(b.retrieved)
        assert a.cited_chunk_ids == b.cited_chunk_ids and a.invalid_citations == b.invalid_citations == ["S9"]
    assert [c[0] for c in llm.calls] == ["generate"] * 5  # no rewrite on a stateless turn


def test_answer_prompt_template_renders_build_messages():
    """Including braces and odd characters in chunk text: values are never re-parsed as templates."""
    chunks = [Chunk(chunk_id=f"c{i}", doc_id=f"d{i}", source=s, title="T {x}", text=t, char_start=0, char_end=len(t),
                    n_tokens=3, metadata=m) for i, (s, t, m) in enumerate([
                        ("rulebook", "2.6.1 The ball {shall} rest freely", {"header": "ITTF 2026 › 2.6", "page_start": 3, "page_end": 4}),
                        ("reddit", "Use {{double}} braces % and $", {"date": "2024-01-02"}),
                        ("wikipedia", "Ma Long\n\nwon", {})])]
    retrieved = [RetrievedChunk(rank=i + 1, score=1.0, chunk=c) for i, c in enumerate(chunks)]
    for q in ("How high must the toss be?", "What about {this}?"):
        assert answer_messages(q, retrieved) == build_messages(q, retrieved)
    assert ANSWER_PROMPT.input_variables == ["question", "sources"]


def test_typed_citations_agree_with_phase3_parser():
    chunks = [Chunk(chunk_id=f"c{i}", doc_id="d", source="wikipedia", title="t", text="x", char_start=0, char_end=1,
                    n_tokens=1) for i in range(3)]
    retrieved = [RetrievedChunk(rank=i + 1, score=0.0, chunk=c) for i, c in enumerate(chunks)]
    for text in ("a [S2] b [S1, S3] c [S2][S7] [s1] [S0]", "none", "[S3][S3][S12]"):
        typed, invalid = parse_citations(text, retrieved)
        assert ([c.chunk_id for c in typed], invalid) == parse_citation_ids(text, retrieved)
        assert all(c.label == f"S{c.rank}" and retrieved[c.rank - 1].chunk.chunk_id == c.chunk_id for c in typed)


# ---------------------------------------------------------------- conversation

def test_follow_up_is_contextualized_first_turn_is_not(index):
    llm = ConversationLLM(rewrite="tuttle spring rubber")
    agent = make8(index, qdrant_client(index), llm=llm)
    first, tid = agent.ask("service toss height")
    assert [c[0] for c in llm.calls] == ["generate"] and first.info["rewritten"] is False
    second, tid2 = agent.ask("and what about the rubber from that supplier?", tid)
    assert tid2 == tid and [c[0] for c in llm.calls] == ["generate", "contextualize", "generate"]
    history_msg = llm.calls[1][1][1]["content"]
    assert "User: service toss height" in history_msg and "Assistant: answer [S1]" in history_msg
    assert second.info["search_query"] == "tuttle spring rubber" and second.info["rewritten"] is True
    # the generator gets the standalone question, so its prompt is the single-turn prompt for it
    assert second.messages == build_messages("tuttle spring rubber", second.retrieved)
    assert ids(second.retrieved) == ids(agent.retrieve("tuttle spring rubber", 3))
    assert [t["question"] for t in agent.history(tid)] == ["service toss height", "and what about the rubber from that supplier?"]


def test_threads_do_not_leak(index):
    llm = ConversationLLM()
    agent = make8(index, qdrant_client(index), llm=llm)
    _, a = agent.ask("service toss height")
    _, b = agent.ask("Ma Long Olympic")  # a new thread: a first turn, not a follow-up of thread a
    assert a != b and [c[0] for c in llm.calls] == ["generate", "generate"]
    assert len(agent.history(a)) == len(agent.history(b)) == 1


def test_failed_rewrite_searches_the_raw_message(index):
    llm = ConversationLLM(fail_rewrite=True)
    agent = make8(index, qdrant_client(index), llm=llm)
    _, tid = agent.ask("service toss height")
    ans, _ = agent.ask("Ma Long Olympic", tid)
    assert ans.info["search_query"] == "Ma Long Olympic" and ans.info["rewritten"] is False
    assert {"node": "contextualize", "error": "TimeoutError"} in ans.info["llm_calls"]


def test_checkpoint_holds_ids_not_chunks(index):
    agent = make8(index, qdrant_client(index))
    _, tid = agent.ask("service toss height")
    agent.ask("tuttle spring rubber", tid)
    values = agent.chat.get_state(thread_config(tid)).values
    blob = json.dumps(values)  # JSON-safe: no Chunk, RetrievedChunk or numpy object anywhere
    assert "Chunk(" not in blob and len(pickle.dumps(values)) < 20_000
    assert set(values["hits"][0]) == {"rank", "chunk_id", "score"}


def test_sqlite_memory_survives_a_restart(index, tmp_path):
    db = tmp_path / "checkpoints.sqlite"
    client = qdrant_client(index)
    _, tid = make8(index, client, checkpointer=make_checkpointer("sqlite", db)).ask("service toss height")
    llm = ConversationLLM()
    restarted = make8(index, client, llm=llm, checkpointer=make_checkpointer("sqlite", db))  # new process, same file
    ans, _ = restarted.ask("and the rubber?", tid)
    assert [c[0] for c in llm.calls] == ["contextualize", "generate"] and ans.info["rewritten"]
    assert len(restarted.history(tid)) == 2


# ---------------------------------------------------------------- tracing

def test_tracing_off_is_silent_and_on_tags_the_session(index, monkeypatch):
    off = AgentTracer(False)
    assert off.invoke_config("t1") == {} and not off.active

    class FakeClient:
        def flush(self):
            pass

    on = AgentTracer(client=FakeClient(), handler_factory=lambda: "handler")
    cfg = on.invoke_config("t1")
    assert cfg["callbacks"] == ["handler"] and cfg["metadata"]["langfuse_session_id"] == "t1"
    assert is_local("http://localhost:3000") and is_local("http://127.0.0.1:3000") and not is_local("https://cloud.langfuse.com")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk")
    monkeypatch.setenv("LANGFUSE_BASE_URL", "https://cloud.langfuse.com")
    remote = AgentTracer(True)
    assert not remote.active and "not localhost" in remote.reason


def test_registry_and_config():
    from rag_lab.eval.registry import PHASES

    assert PHASES["production"] == "rag_lab.agent.graph:RAGAgent"
    with pytest.raises(ValueError):
        RAGConfig(checkpointer="redis")
    assert Phase6Config().collection_name == RAGConfig().collection_name


def test_contextualize_prompt_versions():
    from rag_lab.agent import prompts
    from rag_lab.core.config import RAGConfig

    turns = [{"question": "Which Tuttle rubbers are in LARC 2017A?", "answer": "Spring, Summer [S1]"}]
    v1 = prompts.contextualize_messages("and their pimple type?", turns)
    assert v1 == prompts.contextualize_messages("and their pimple type?", turns, version="v1")
    assert v1[0]["content"] == prompts.CONTEXTUALIZE_SYSTEM  # the default is still exactly v1
    v2 = prompts.contextualize_messages("and their pimple type?", turns, version="v2")
    assert v2[0]["content"] == prompts.CONTEXTUALIZE_SYSTEM_V2 and v2[1] == v1[1]  # only the system prompt differs
    assert RAGConfig().contextualize_prompt == "v1"
    with pytest.raises(KeyError):
        prompts.contextualize_messages("x", turns, version="v9")


def test_agent_uses_configured_contextualize_prompt(index):
    from rag_lab.agent import prompts

    llm = ConversationLLM(rewrite="tuttle spring rubber")
    agent = make8(index, qdrant_client(index), llm=llm, contextualize_prompt="v2")
    _, thread = agent.ask("service toss height", None)
    agent.ask("and the rubber?", thread)
    sent = [m for k, m in llm.calls if k == "contextualize"][0]
    assert sent[0]["content"] == prompts.CONTEXTUALIZE_SYSTEM_V2
