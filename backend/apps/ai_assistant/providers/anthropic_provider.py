"""Official Anthropic Claude Messages REST API Provider (`/v1/messages`)."""
from __future__ import annotations

import json
from typing import Any

import requests
from django.conf import settings

from .base import BaseLLMProvider, LLMProviderError, LLMResponse, parse_llm_json_output

ANTHROPIC_MESSAGES_URL = "https://api.anthropic.com/v1/messages"
HTTP_TIMEOUT = 25


class AnthropicLLMProvider(BaseLLMProvider):
    provider_code = "anthropic"

    def is_configured(self) -> bool:
        return bool(getattr(settings, "ANTHROPIC_API_KEY", "").strip())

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
        if not self.is_configured():
            raise LLMProviderError("ANTHROPIC_API_KEY is not configured.")

        effective_model = (model_name or "claude-3-5-haiku-latest").strip()
        if not effective_model.startswith("claude"):
            effective_model = "claude-3-5-haiku-latest"

        messages = []
        for msg in conversation_messages[-10:]:
            role = "assistant" if msg["role"].upper() == "ASSISTANT" else "user"
            messages.append({"role": role, "content": msg["content"]})

        context_str = "\n\nVERIFIED_DATABASE_CONTEXT_JSON:\n" + json.dumps(
            rag_context, ensure_ascii=False
        )
        if messages and messages[-1]["role"] == "user":
            messages[-1] = {
                "role": "user",
                "content": messages[-1]["content"] + context_str,
            }
        else:
            messages.append({"role": "user", "content": context_str})

        res = requests.post(
            ANTHROPIC_MESSAGES_URL,
            headers={
                "x-api-key": settings.ANTHROPIC_API_KEY.strip(),
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json",
            },
            json={
                "model": effective_model,
                "system": system_prompt,
                "messages": messages,
                "temperature": float(temperature),
                "max_tokens": int(max_tokens),
            },
            timeout=HTTP_TIMEOUT,
        )
        if res.status_code != 200:
            raise LLMProviderError(f"Anthropic API returned HTTP {res.status_code}.")

        body = res.json()
        blocks = body.get("content") or []
        raw_text = "".join(
            str(b.get("text") or "") for b in blocks if b.get("type") == "text"
        )
        parsed = parse_llm_json_output(raw_text)

        return LLMResponse(
            reply_text=str(parsed.get("reply_text") or "").strip(),
            recommended_product_ids=[str(x) for x in (parsed.get("recommended_product_ids") or [])],
            complementary_product_ids=[str(x) for x in (parsed.get("complementary_product_ids") or [])],
            follow_up_questions=[str(q) for q in (parsed.get("follow_up_questions") or [])[:4]],
            provider_used=self.provider_code,
            model_used=effective_model,
        )
