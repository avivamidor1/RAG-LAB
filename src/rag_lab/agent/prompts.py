"""The agent's prompts as LangChain ChatPromptTemplates.

ANSWER_PROMPT renders exactly the messages Phases 3-7 sent (agent.sources.build_messages): same
system prompt, same "Sources: ... Question: ..." user message, byte for byte (a test checks it).
Only the container changed, so single-turn answers can be compared with every earlier phase.

CONTEXTUALIZE_PROMPT is new in Phase 8. On a follow-up turn it rewrites the user's message into a
standalone search question from the conversation so far; the first turn never sees it (the graph
skips the node). Versioned: a change of wording is a new version, logged with the runs it made.
v2 (entity-preserving) is selected by RAGConfig.contextualize_prompt; see LAB_NOTES H7.
"""

from langchain_core.messages import BaseMessage
from langchain_core.prompts import ChatPromptTemplate

from rag_lab.agent.sources import SYSTEM_PROMPT, source_header
from rag_lab.core.types import RetrievedChunk
from rag_lab.ingestion.chunking.structure import body_text

ANSWER_PROMPT = ChatPromptTemplate.from_messages(
    [("system", "{system}"), ("human", "Sources:\n\n{sources}\n\nQuestion: {question}")],
    template_format="f-string",
).partial(system=SYSTEM_PROMPT)

CONTEXTUALIZE_PROMPT_VERSION = "v1"
CONTEXTUALIZE_SYSTEM = """You rewrite the user's latest message in a conversation about table tennis \
into one standalone question that a search engine can answer without the conversation.

Rules:
1. Replace pronouns and references ("it", "that rule", "the second one", "what about 2021?") with \
the names, editions, rules or products they refer to in the conversation.
2. Keep every specific term the user wrote (names, numbers, editions, product names) unchanged.
3. If the latest message is already standalone, or starts a new topic, return it unchanged.
4. Do not answer the question. Do not add facts that are not in the conversation.
5. Return only the question, nothing else."""
CONTEXTUALIZE_PROMPT = ChatPromptTemplate.from_messages(
    [("system", CONTEXTUALIZE_SYSTEM),
     ("human", "Conversation so far:\n{history}\n\nLatest message: {question}\n\nStandalone question:")],
)


CONTEXTUALIZE_SYSTEM_V2 = """You rewrite the user's latest message in a conversation about table tennis \
into one standalone question that a search engine can answer without the conversation.

Rules:
1. Find what the latest message refers to ("it", "they", "those", "that edition", "the final", \
"what about ...?") and replace each reference with the exact name from the conversation.
2. Copy names verbatim, character for character: players, products and brands (e.g. "Tuttle", \
"Spectol Red"), documents and editions (e.g. "LARC 2017A", "2026 ITTF Statutes"), events, rules, \
numbers and dates. Never shorten, paraphrase, translate, correct or generalize a name.
3. If the reference is to something named only in an earlier assistant answer, use that name as written.
4. When the latest message continues the previous topic, keep the most recently named entity, \
document and edition in the question, even if the user didn't repeat them.
5. If the latest message is already standalone or starts a new topic, return it unchanged.
6. Do not answer the question. Do not add facts, names or details that are not in the conversation.
7. Return only the question, nothing else."""
CONTEXTUALIZE_PROMPTS = {
    "v1": CONTEXTUALIZE_PROMPT,
    "v2": ChatPromptTemplate.from_messages(
        [("system", CONTEXTUALIZE_SYSTEM_V2),
         ("human", "Conversation so far:\n{history}\n\nLatest message: {question}\n\nStandalone question:")],
    ),
}


def format_sources(retrieved: list[RetrievedChunk]) -> str:
    return "\n\n---\n\n".join(f"[S{i}] {source_header(r.chunk)}\n{body_text(r.chunk)}"
                              for i, r in enumerate(retrieved, 1))


def format_history(turns: list[dict], max_turns: int = 3, max_answer_chars: int = 600) -> str:
    """The last few turns as plain text. Answers are cut: the rewrite needs their topic, not all of it."""
    lines = []
    for t in turns[-max_turns:]:
        a = t["answer"] if len(t["answer"]) <= max_answer_chars else t["answer"][:max_answer_chars] + " ..."
        lines += [f"User: {t['question']}", f"Assistant: {a}"]
    return "\n".join(lines)


def to_dicts(messages: list[BaseMessage]) -> list[dict]:
    """LangChain messages -> the {"role", "content"} dicts our LLM client (and the judge) take."""
    roles = {"system": "system", "human": "user", "ai": "assistant"}
    return [{"role": roles[m.type], "content": m.content} for m in messages]


def answer_messages(question: str, retrieved: list[RetrievedChunk]) -> list[dict]:
    return to_dicts(ANSWER_PROMPT.format_messages(sources=format_sources(retrieved), question=question))


def contextualize_messages(question: str, turns: list[dict], max_turns: int = 3, version: str = "v1") -> list[dict]:
    template = CONTEXTUALIZE_PROMPTS[version]
    return to_dicts(template.format_messages(history=format_history(turns, max_turns), question=question))
