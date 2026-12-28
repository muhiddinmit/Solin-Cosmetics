"""Abstract contract and structured JSON response parser for modular LLM providers."""
from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


class LLMProviderError(Exception):
    """Raised when an upstream LLM API request fails or returns unparseable content."""


@dataclass
class LLMResponse:
    reply_text: str
    recommended_product_ids: list[str] = field(default_factory=list)
    complementary_product_ids: list[str] = field(default_factory=list)
    comparison_rows: list[dict[str, Any]] = field(default_factory=list)
    follow_up_questions: list[str] = field(default_factory=list)
    provider_used: str = ""
    model_used: str = ""


JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)


def parse_llm_json_output(raw_text: str) -> dict[str, Any]:
    """
    Parses structured JSON returned by Gemini / OpenAI / Anthropic, tolerating
    optional markdown code fences while falling back safely to plain text reply.
    """
    cleaned = (raw_text or "").strip()
    if not cleaned:
        raise LLMProviderError("Empty response from LLM provider.")

    candidates = [cleaned]
    fenced = JSON_FENCE_RE.search(cleaned)
    if fenced:
        candidates.insert(0, fenced.group(1).strip())
    else:
        first_brace = cleaned.find("{")
        last_brace = cleaned.rfind("}")
        if first_brace != -1 and last_brace > first_brace:
            candidates.append(cleaned[first_brace : last_brace + 1])

    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, dict) and parsed.get("reply_text"):
                return parsed
        except json.JSONDecodeError:
            continue

    return {
        "reply_text": cleaned,
        "recommended_product_ids": [],
        "complementary_product_ids": [],
        "follow_up_questions": [],
    }


class BaseLLMProvider(ABC):
    provider_code: str

    @abstractmethod
    def is_configured(self) -> bool:
        raise NotImplementedError

    @abstractmethod
    def generate_structured_advice(
        self,
        *,
        system_prompt: str,
        conversation_messages: list[dict[str, str]],
        rag_context: dict[str, Any],
        model_name: str,
        temperature: float,
        max_tokens: int,
    ) -> LLMResponse:
        raise NotImplementedError
