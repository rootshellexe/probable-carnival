"""Provider-neutral LLM access: validation, one retry, fallback, cache, rate limit."""
from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from typing import Protocol

from pydantic import BaseModel, ValidationError

from app.config import get_settings
from app.schemas import INSUFFICIENT_FALLBACK, ReasoningOutput

log = logging.getLogger("cloudreaper.llm")


class LLMClient(Protocol):
    name: str
    model: str

    def generate(self, system: str, prompt: str, schema: type[BaseModel]) -> str: ...


class RateLimiter:
    def __init__(self, rpm: int):
        self.interval = 60.0 / max(rpm, 1)
        self.lock = threading.Lock()
        self.next_at = 0.0

    def wait(self):
        with self.lock:
            now = time.monotonic()
            delay = max(0.0, self.next_at - now)
            self.next_at = max(now, self.next_at) + self.interval
        if delay:
            time.sleep(delay)


def evidence_hash(evidence: dict) -> str:
    return hashlib.sha256(json.dumps(evidence, sort_keys=True, default=str).encode()).hexdigest()


def call_validated(llm: LLMClient, system: str, prompt: str) -> tuple[ReasoningOutput, dict]:
    """Returns (output, meta). Never raises: falls back to insufficient_evidence."""
    meta = {"provider": llm.name, "model": llm.model, "attempts": 0, "fallback": False, "error": None}
    for attempt in (1, 2):
        meta["attempts"] = attempt
        try:
            raw = llm.generate(system, prompt, ReasoningOutput)
            return ReasoningOutput.model_validate_json(raw), meta
        except ValidationError as e:
            meta["error"] = f"invalid output: {e.error_count()} validation error(s)"
        except Exception as e:  # noqa: BLE001  provider/network errors
            meta["error"] = f"{type(e).__name__}: {str(e)[:200]}"
            log.warning("LLM call failed: %s", meta["error"])
            if attempt == 1 and any(x in str(e) for x in ("429", "RESOURCE_EXHAUSTED", "503", "UNAVAILABLE")):
                time.sleep(8)  # rate limit or overloaded model: back off once before the retry
    meta["fallback"] = True
    return INSUFFICIENT_FALLBACK, meta


_llm: LLMClient | None = None
_limiter: RateLimiter | None = None


def get_llm() -> LLMClient:
    global _llm, _limiter
    if _llm is None:
        s = get_settings()
        if s.gemini_api_key:
            from app.llm.gemini import GeminiClient
            _limiter = RateLimiter(s.llm_rpm)
            _llm = GeminiClient(s.gemini_api_key, s.llm_model, _limiter)
        else:
            from app.llm.stub import StubLLMClient
            _llm = StubLLMClient()
    return _llm


def set_llm(llm: LLMClient | None):
    global _llm
    _llm = llm
