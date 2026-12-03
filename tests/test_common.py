import numpy as np
import pytest

from rag_lab.common import llm as llm_mod
from rag_lab.common.embeddings import EmbeddingCache, Embedder
from rag_lab.eval.judge import RUBRIC, Verdict, build_judge_messages, judge


class CountingModel:
    """Fake sentence-transformers model: a deterministic vector per text; counts calls."""

    def __init__(self):
        self.encoded = 0

    def encode(self, texts, **kw):
        self.encoded += len(texts)
        v = np.array([[len(t), sum(map(ord, t)) % 97, 1.0] for t in texts], dtype=np.float32)
        return v / np.linalg.norm(v, axis=1, keepdims=True)


def test_embedding_cache_avoids_recomputing(tmp_path):
    model = CountingModel()
    emb = Embedder("m", cache=EmbeddingCache(tmp_path / "c.sqlite"), model=model)
    first = emb.embed_passages(["a", "bb", "a"])
    assert model.encoded == 3  # duplicate texts are still embedded once per position the first time
    again = Embedder("m", cache=EmbeddingCache(tmp_path / "c.sqlite"), model=model).embed_passages(["bb", "a"])
    assert model.encoded == 3  # all from cache
    np.testing.assert_allclose(again, first[[1, 0]])


def test_cache_is_per_model(tmp_path):
    cache = EmbeddingCache(tmp_path / "c.sqlite")
    m1, m2 = CountingModel(), CountingModel()
    Embedder("model-a", cache=cache, model=m1).embed_passages(["x"])
    Embedder("model-b", cache=cache, model=m2).embed_passages(["x"])
    assert m2.encoded == 1


def test_cost_calculation():
    assert llm_mod.cost_usd("gpt-4.1-mini", 1_000_000, 1_000_000) == pytest.approx(0.40 + 1.60)
    assert np.isnan(llm_mod.cost_usd("unknown-model", 10, 10))


def test_missing_key_gives_actionable_error(monkeypatch, tmp_path):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(llm_mod, "ENV_FILE", tmp_path / "missing.env")
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        llm_mod.OpenAILLM()


def test_key_is_read_from_env_file(monkeypatch, tmp_path):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    env = tmp_path / ".env"
    env.write_text("OPENAI_API_KEY=sk-test-from-file\n")
    monkeypatch.setattr(llm_mod, "ENV_FILE", env)
    assert llm_mod._api_key() == "sk-test-from-file"
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)


def test_judge_prompt_uses_the_rubric_for_the_answer_type():
    q = {"question": "Q?", "answerability": "false_premise", "answer": "Gold.", "notes": "n"}
    user = build_judge_messages(q, "The answer [S1].", "[S1] source")[1]["content"]
    assert RUBRIC["false_premise"] in user and RUBRIC["answerable"] not in user
    assert "GOLD ANSWER: Gold." in user and "The answer [S1]." in user


def test_judge_runs_offline_with_fake_llm():
    q = {"question": "Q?", "answerability": "answerable", "answer": "A", "notes": ""}
    verdict, res = judge(llm_mod.FakeLLM(), q, "ans", "src")
    assert isinstance(verdict, Verdict) and res.cost_usd == 0.0


def test_judge_prompt_scopes_correctness_to_the_question():
    q = {"question": "How high?", "answerability": "answerable", "answer": "16 cm, no spin", "notes": ""}
    system, user = (m["content"] for m in build_judge_messages(q, "16 cm [S1].", "[S1] source"))
    assert "does not lower the" in system and "cannot be \"correct\"" in system
    assert "QUESTION asks for" in RUBRIC["answerable"]
    assert "name each requested item" in user
