"""Pre-retrieval routing: predict optional Qdrant payload filters (source, edition) with TypeSafe Jev.

Jev is a hosted decision model: it answers typed questions about a text and returns a probability
per label. One call per search query asks two `choice` questions (prompt v1, pre-registered as H8):

  source   rulebook | larc | wikipedia | reddit | mixed
  edition  none | rulebook:2018 ... rulebook:2026 | larc:2016B ... larc:2026-04

An edition label names its source and the exact payload value, so the 2026 rulebook ("2026") and
the April 2026 LARC ("2026-04") can't be confused. `decide()` turns the probabilities into a filter:

  source   applied if P(top) >= threshold and the top label isn't "mixed"
  edition  applied only with the source, if the top label belongs to that source and P(top) >= threshold
  anything else, a failed call or a missing key -> no filter (search everything, as C1 does)

Providers (credentials from .env, never logged):
  typesafe    POST {TYPESAFE_BASE_URL}/v1/systemone, Bearer TYPESAFE_API_KEY, model jev-1.14.0
  cloudflare  POST https://api.cloudflare.com/client/v4/accounts/{CLOUDFLARE_ACCOUNT_ID}/ai/run,
              Bearer CLOUDFLARE_API_TOKEN (Workers AI Read + Edit), model typesafe/jev
`auto` uses TypeSafe if its key is set, else Cloudflare if both of its values are set.
"""

import hashlib
import json
import os
import threading
import time
from pathlib import Path

import httpx

from rag_lab.core.paths import ENV_FILE

ROUTE_PROMPT_VERSION = "v1"
PRICE_PER_INPUT_TOKEN = 0.042 / 1_000_000  # USD; output tokens are free (TypeSafe models page)
TYPESAFE_URL = "https://api.typesafe.ai"
CLOUDFLARE_MODEL = "typesafe/jev"

SOURCES = {
    "rulebook": "ITTF Handbook or Statutes: the laws of table tennis, competition regulations, equipment rules, "
                "governance, eligibility, anti-doping, committees and their procedures",
    "larc": "ITTF List of Authorised Racket Coverings (LARC): whether a rubber is authorised, its approval code, "
            "pimple type, colours and supplier, in a given LARC edition",
    "wikipedia": "Encyclopedia articles: players' biographies and careers, tournament results and history, "
                 "events, venues and national teams",
    "reddit": "r/tabletennis community posts: equipment advice and opinions, players' personal experiences, "
              "fan discussion and analysis of matches and players",
    "mixed": "The question needs more than one of these kinds of source, or it is unclear which one",
}
RULEBOOK_EDITIONS = ("2018", "2020", "2021", "2022", "2023", "2024", "2025", "2026")
LARC_EDITIONS = {"2016B": "LARC 2016B", "2017A": "LARC 2017A", "2018B": "LARC 2018B",
                 "2026-04": "the April 2026 LARC (2026-04)"}
EDITIONS = {"none": "The question names no edition or year of the ITTF Handbook/Statutes or of the LARC, "
                    "or it is not about either of them",
            **{f"rulebook:{y}": f"The {y} edition of the ITTF Handbook / Statutes" for y in RULEBOOK_EDITIONS},
            **{f"larc:{e}": f"Racket coverings in {d}" for e, d in LARC_EDITIONS.items()}}

QUESTIONS = {
    "source": {"type": "choice", "criteria": SOURCES,
               "instructions": "This is a question to a search engine over a table tennis document collection. "
                               "Which kind of source contains the answer?"},
    "edition": {"type": "choice", "criteria": EDITIONS,
                "instructions": "Which single edition of the ITTF Handbook/Statutes or of the LARC does the question "
                                "ask about? Choose none unless the question names that edition or year."},
}


# ---------------------------------------------------------------- prompt v2 (v1.3, H9 amended)
# Corpus-aware descriptions, written from C3's dev failures (see LAB_NOTES): which source in THIS
# corpus holds the answer, not which kind of text sounds right.
SOURCES_V2 = {
    "rulebook": "Strictly the official ITTF laws of table tennis and equipment regulations: ball, table and racket "
                "specifications, service rules, scoring, umpiring. NOT the format of a specific tournament, NOT the "
                "qualification rules for a given championship, NOT casual or variant games (such as pingpongo)",
    "larc": "Strictly the ITTF List of Authorised Racket Coverings: whether a rubber is approved, brand and model names, "
            "approval codes, pimple types, colours, validity dates",
    "reddit": "r/tabletennis posts: player statistics, specific match details and scores, recent tournament results "
              "(especially 2024-2026), fan trivia, equipment recommendations and community discussion",
    "wikipedia": "Encyclopedia articles: player biographies, historical overviews of table tennis, variant sports, and "
                 "tournament overview pages including event formats and qualification structures",
    "mixed": "The question needs facts from more than one of these sources",
}
EDITIONS_V2 = {"none": "The question names no edition of the ITTF Handbook/Statutes or of the LARC. A year that dates "
                       "an event, a match or a season is not an edition",
               "multiple": "The question names two or more editions, for example to compare them",
               **{k: v for k, v in EDITIONS.items() if k != "none"}}
QUESTIONS_V2 = {
    "source": {"type": "choice", "criteria": SOURCES_V2,
               "instructions": "This is a question to a search engine over a table tennis collection with four "
                               "sources. Which source contains the answer?"},
    "edition": {"type": "choice", "criteria": EDITIONS_V2,
                "instructions": "Does the question explicitly name an edition of the ITTF Handbook/Statutes or of the "
                                "LARC? Choose that edition only if it is named."},
}
PROMPTS = {"v1": QUESTIONS, "v2": QUESTIONS_V2}


class JevError(Exception):
    pass


def load_env() -> None:
    if ENV_FILE.exists():
        from dotenv import load_dotenv

        load_dotenv(ENV_FILE, override=False)


def provider_from_env(preference: str = "auto") -> str | None:
    """'typesafe', 'cloudflare' or None (not configured)."""
    load_env()
    has_ts = bool(os.environ.get("TYPESAFE_API_KEY"))
    has_cf = bool(os.environ.get("CLOUDFLARE_ACCOUNT_ID") and os.environ.get("CLOUDFLARE_API_TOKEN"))
    if preference == "typesafe":
        return "typesafe" if has_ts else None
    if preference == "cloudflare":
        return "cloudflare" if has_cf else None
    return "typesafe" if has_ts else "cloudflare" if has_cf else None


class JevClient:
    """One HTTP call per question set. Retries once on 429/5xx; raises JevError otherwise."""

    def __init__(self, provider: str, model: str = "jev-1.14.0", timeout_s: float = 10.0, http: httpx.Client | None = None):
        if provider not in ("typesafe", "cloudflare"):
            raise ValueError(f"provider={provider!r}")
        self.provider, self.timeout_s = provider, timeout_s
        self.model = model if provider == "typesafe" else CLOUDFLARE_MODEL
        self._http = http or httpx.Client(timeout=timeout_s)

    def _request(self, state: str, questions: dict) -> tuple[str, dict, dict]:
        if self.provider == "typesafe":
            base = os.environ.get("TYPESAFE_BASE_URL") or TYPESAFE_URL
            return (f"{base.rstrip('/')}/v1/systemone", {"Authorization": f"Bearer {os.environ['TYPESAFE_API_KEY']}"},
                    {"model": self.model, "state": state, "questions": questions})
        account = os.environ["CLOUDFLARE_ACCOUNT_ID"]
        return (f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run",
                {"Authorization": f"Bearer {os.environ['CLOUDFLARE_API_TOKEN']}"},
                {"model": self.model, "input": {"state": state, "questions": questions}})

    def decide(self, state: str, questions: dict) -> dict:
        url, headers, body = self._request(state, questions)
        for attempt in (1, 2):
            try:
                r = self._http.post(url, headers=headers, json=body)
            except httpx.TransportError as e:
                if attempt == 2:
                    raise JevError(f"transport: {type(e).__name__}") from None
                continue
            if r.status_code in (429, 500, 502, 503, 529) and attempt == 1:
                time.sleep(0.5)
                continue
            if r.status_code != 200:
                raise JevError(f"HTTP {r.status_code}")
            data = r.json()
            if isinstance(data, dict) and "result" in data and "answers" not in data:  # Cloudflare envelope
                data = data["result"]
            if not isinstance(data, dict) or "answers" not in data:
                raise JevError("response has no answers")
            return data
        raise JevError("no response")


def decide(answers: dict, threshold: float) -> dict:
    """Jev's answers -> {filters, applied, reason, probabilities} under the pre-registered rule."""
    src, ed = answers.get("source") or {}, answers.get("edition") or {}
    src_p, ed_p = src.get("probabilities") or {}, ed.get("probabilities") or {}
    out = {"filters": {}, "applied": False, "probabilities": {"source": src_p, "edition": ed_p},
           "choice": {"source": src.get("choice"), "edition": ed.get("choice")}}
    top_src = max(src_p, key=src_p.get) if src_p else src.get("choice")
    p_src = src_p.get(top_src, 0.0)
    if not top_src or top_src not in SOURCES:
        return out | {"reason": "no source answer"}
    if top_src == "mixed":
        return out | {"reason": f"mixed or unclear (P={p_src:.2f})"}
    if p_src < threshold:
        return out | {"reason": f"source {top_src} P={p_src:.2f} < {threshold}"}
    filters = {"source": top_src}
    top_ed = max(ed_p, key=ed_p.get) if ed_p else ed.get("choice")
    p_ed = ed_p.get(top_ed, 0.0)
    reason = f"source {top_src} P={p_src:.2f}"
    if top_ed and top_ed != "none" and ":" in top_ed:
        ed_src, edition = top_ed.split(":", 1)
        if ed_src != top_src:
            reason += f"; edition {top_ed} ignored (not {top_src})"
        elif p_ed < threshold:
            reason += f"; edition {edition} P={p_ed:.2f} < {threshold}"
        else:
            filters["edition"] = edition
            reason += f"; edition {edition} P={p_ed:.2f}"
    return out | {"filters": filters, "applied": True, "reason": reason}


def top_label(probs: dict) -> tuple[str | None, float]:
    if not probs:
        return None, 0.0
    label = max(probs, key=probs.get)
    return label, probs[label]


def decide_v2(answers: dict, threshold: float) -> dict:
    """Policy v2 (H9 amended): a confident edition label filters source + edition (it wins over the source
    answer); else a confident non-mixed source filters by source; dedupe when P(none) >= threshold."""
    src_p = (answers.get("source") or {}).get("probabilities") or {}
    ed_p = (answers.get("edition") or {}).get("probabilities") or {}
    out = {"filters": {}, "applied": False, "probabilities": {"source": src_p, "edition": ed_p},
           "choice": {"source": (answers.get("source") or {}).get("choice"),
                      "edition": (answers.get("edition") or {}).get("choice")},
           "dedupe": ed_p.get("none", 0.0) >= threshold}
    top_ed, p_ed = top_label(ed_p)
    top_src, p_src = top_label(src_p)
    if top_ed and ":" in top_ed and p_ed >= threshold:
        source, edition = top_ed.split(":", 1)
        note = "" if top_src == source else f" (source answer {top_src} {p_src:.2f} overridden)"
        return out | {"filters": {"source": source, "edition": edition}, "applied": True,
                      "reason": f"edition {top_ed} P={p_ed:.2f}{note}"}
    ed_note = f"; edition {top_ed} P={p_ed:.2f}" if top_ed else ""
    if top_src in SOURCES_V2 and top_src != "mixed" and p_src >= threshold:
        return out | {"filters": {"source": top_src}, "applied": True, "reason": f"source {top_src} P={p_src:.2f}{ed_note}"}
    why = "no source answer" if not top_src else ("mixed" if top_src == "mixed" else f"source {top_src} P={p_src:.2f} < {threshold}")
    return out | {"reason": why + ed_note}


def decide_edition(answers: dict, threshold: float) -> dict:
    """Policy "edition" (v1.3 as frozen for the H9 gate, after C4/C4b): only a confident edition label filters
    (source + edition); the source answer is reported but never filters; dedupe when P(none) >= threshold."""
    out = decide_v2(answers, threshold)
    if out["applied"] and "edition" not in out["filters"]:
        out = out | {"filters": {}, "applied": False, "reason": out["reason"] + "; source is advisory (policy edition)"}
    return out


POLICIES = {"v1": decide, "v2": decide_v2, "edition": decide_edition}


class JevRouter:
    """route(query) -> route dict for the state/API. Optional JSON-lines cache (eval reruns are free).
    prompt "v1" (C3, policy v1) or "v2" (v1.3 labels). policy defaults to the prompt's own ("v1" / "v2");
    "edition" is v1.3 as frozen for the H9 gate. The cache key depends on the prompt only, so a policy change
    replays saved answers for free."""

    def __init__(self, threshold: float = 0.9, model: str = "jev-1.14.0", provider: str = "auto",
                 cache_path: str | Path | None = None, client: JevClient | None = None, prompt: str = "v1",
                 policy: str | None = None):
        if prompt not in PROMPTS:
            raise ValueError(f"prompt={prompt!r}; options: {sorted(PROMPTS)}")
        policy = policy or prompt
        if policy not in POLICIES or (prompt == "v1") != (policy == "v1"):
            raise ValueError(f"policy={policy!r} with prompt={prompt!r}; v1 pairs with v1, v2 labels with v2 or edition")
        self.threshold, self.prompt, self.policy = threshold, prompt, policy
        name = client.provider if client else provider_from_env(provider)
        self.client = client or (JevClient(name, model) if name else None)
        self.reason = f"jev via {self.client.provider} ({self.client.model})" if self.client else \
            "not configured: set TYPESAFE_API_KEY, or CLOUDFLARE_ACCOUNT_ID + CLOUDFLARE_API_TOKEN"
        self.cache_path = Path(cache_path) if cache_path else None
        self._cache: dict[str, dict] = {}
        self._lock = threading.Lock()
        if self.cache_path and self.cache_path.exists():
            for line in open(self.cache_path):
                row = json.loads(line)
                self._cache[row["key"]] = row["response"]

    def key(self, query: str) -> str:
        model = self.client.model if self.client else "none"
        return hashlib.sha256(f"{model}|{self.prompt}|{query}".encode()).hexdigest()[:24]

    def route(self, query: str) -> dict:
        base = {"method": "jev", "threshold": self.threshold, "prompt": self.prompt, "policy": self.policy, "cost_usd": 0.0, "dedupe": False,
                "latency_s": 0.0, "cached": False, "model": self.client.model if self.client else None}
        if not self.client:
            return base | {"filters": {}, "applied": False, "probabilities": {}, "choice": {},
                           "reason": self.reason, "error": "not_configured"}
        k = self.key(query)
        t0 = time.perf_counter()
        cached = self._cache.get(k)
        try:
            resp = cached or self.client.decide(query, PROMPTS[self.prompt])
        except JevError as e:
            return base | {"filters": {}, "applied": False, "probabilities": {}, "choice": {},
                           "reason": f"jev failed ({e}); searched unfiltered", "error": str(e),
                           "latency_s": time.perf_counter() - t0}
        if not cached and self.cache_path:
            with self._lock:
                self._cache[k] = resp
                self.cache_path.parent.mkdir(parents=True, exist_ok=True)
                with open(self.cache_path, "a") as f:
                    f.write(json.dumps({"key": k, "query": query, "response": resp}) + "\n")
        tokens = (resp.get("usage") or {}).get("input_tokens", 0)
        return base | POLICIES[self.policy](resp.get("answers") or {}, self.threshold) | {
            "latency_s": time.perf_counter() - t0, "cached": bool(cached), "served_model": resp.get("model"),
            "input_tokens": tokens, "cost_usd": 0.0 if cached else tokens * PRICE_PER_INPUT_TOKEN}
