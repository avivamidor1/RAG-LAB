"""LLM access for generation and judging (OpenAI Chat Completions).

The key is read from OPENAI_API_KEY: the shell environment first, then
rag-lab/.env (git-ignored). Every call records tokens, latency and cost so each
eval run reports what it spent.

`FakeLLM` has the same interface and never touches the network. It runs the
whole pipeline offline (`--fake-llm`), which is how the tests exercise it.
"""

import os
import time
from typing import TypeVar

from pydantic import BaseModel

from rag_lab.common.config import ENV_FILE
from rag_lab.common.types import LLMResult

# USD per 1M tokens (input, output), standard tier.
# Source: https://developers.openai.com/api/docs/pricing (checked 2026-12-01).
# Cached-input discounts are ignored, so costs are slight over-estimates.
PRICES = {
    "gpt-4.1": (2.00, 8.00),
    "gpt-4.1-mini": (0.40, 1.60),
    "gpt-4o": (2.50, 10.00),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-5": (1.25, 10.00),
    "gpt-5-mini": (0.25, 2.00),
    "gpt-5-nano": (0.05, 0.40),
    "gpt-5.5": (5.00, 30.00),
}

T = TypeVar("T", bound=BaseModel)


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    price_in, price_out = PRICES.get(model, (float("nan"), float("nan")))
    return (input_tokens * price_in + output_tokens * price_out) / 1e6


def _api_key() -> str:
    if not os.environ.get("OPENAI_API_KEY") and ENV_FILE.exists():
        from dotenv import load_dotenv

        load_dotenv(ENV_FILE, override=False)
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise RuntimeError(
            f"OPENAI_API_KEY is not set. Add a line OPENAI_API_KEY=... to {ENV_FILE} "
            "(git-ignored), or run with --fake-llm to test the pipeline offline."
        )
    return key


class OpenAILLM:
    def __init__(self, timeout: float = 120.0, max_retries: int = 4):
        from openai import OpenAI

        self.client = OpenAI(api_key=_api_key(), timeout=timeout, max_retries=max_retries)

    def chat(self, messages: list[dict], model: str, temperature: float | None = 0.0,
             max_tokens: int = 1024, seed: int | None = 7) -> LLMResult:
        kwargs = dict(model=model, messages=messages, max_completion_tokens=max_tokens, seed=seed)
        if temperature is not None:  # reasoning models reject temperature: pass None for them
            kwargs["temperature"] = temperature
        t0 = time.monotonic()
        resp = self.client.chat.completions.create(**kwargs)
        return self._result(resp, model, resp.choices[0].message.content or "", t0)

    def parse(self, messages: list[dict], model: str, schema: type[T],
              temperature: float | None = 0.0, max_tokens: int = 1024) -> tuple[T, LLMResult]:
        """Structured output: the reply is validated against a Pydantic model."""
        kwargs = dict(model=model, messages=messages, response_format=schema,
                      max_completion_tokens=max_tokens)
        if temperature is not None:
            kwargs["temperature"] = temperature
        t0 = time.monotonic()
        resp = self.client.chat.completions.parse(**kwargs)
        msg = resp.choices[0].message
        if msg.parsed is None:
            raise RuntimeError(f"model returned no parsable output (refusal: {msg.refusal!r})")
        return msg.parsed, self._result(resp, model, msg.content or "", t0)

    @staticmethod
    def _result(resp, model: str, text: str, t0: float) -> LLMResult:
        u = resp.usage
        return LLMResult(text=text, model=resp.model, input_tokens=u.prompt_tokens,
                         output_tokens=u.completion_tokens,
                         cost_usd=cost_usd(model, u.prompt_tokens, u.completion_tokens),
                         latency_s=round(time.monotonic() - t0, 3))


class FakeLLM:
    """Offline stand-in. Answers by citing the first source; judges everything 'partial'."""

    def chat(self, messages, model, temperature=0.0, max_tokens=1024, seed=None) -> LLMResult:
        text = "[offline fake answer] According to the sources [S1], this is a placeholder."
        return LLMResult(text, f"fake:{model}", sum(len(m["content"]) for m in messages) // 4, 20, 0.0, 0.0)

    def parse(self, messages, model, schema, temperature=0.0, max_tokens=1024):
        fields = {}
        for name, info in schema.model_fields.items():
            ann = info.annotation
            options = getattr(ann, "__args__", None)
            fields[name] = options[1] if options and len(options) > 1 else "offline fake"
        obj = schema(**fields)
        return obj, LLMResult(obj.model_dump_json(), f"fake:{model}", 0, 0, 0.0, 0.0)


def make_llm(fake: bool = False):
    return FakeLLM() if fake else OpenAILLM()
