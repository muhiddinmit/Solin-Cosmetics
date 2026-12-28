"""Official OpenAI Chat Completions REST API Provider (`/v1/chat/completions`)."""
from __future__ import annotations

import json
from typing import Any

import requests
from django.conf import settings

from .base import BaseLLMProvider, LLMProviderError, LLMResponse, parse_llm_json_output

OPENAI_CHAT_URL = "https://api.openai.com/v1/chat/completions"
HTTP_TIMEOUT = 25


class OpenAILLMProvider(BaseLLMProvider):
    provider_code = "openai"

    def is_configured(self) -> bool:
        return bool(getattr(settings, "OPENAI_API_KEY", "").strip())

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
            raise LLMProviderError("OPENAI_API_KEY is not configured.")

        effective_model = (model_name or "gpt-4o-mini").strip()
        if effective_model.startswith(("gemini", "claude")):
            effective_model = "gpt-4o-mini"

        messages = [
            {"role": "system", "content": system_prompt},
            {
                "role": "system",
                "content": "VERIFIED_DATABASE_CONTEXT_JSON:\n"
                + json.dumps(rag_context, ensure_ascii=False),
            },
        ]
        for msg in conversation_messages[-10:]:
            role = "assistant" if msg["role"].upper() == "ASSISTANT" else "user"
            messages.append({"role": role, "content": msg["content"]})

        res = requests.post(
            OPENAI_CHAT_URL,
            headers={
                "Authorization": f"Bearer {settings.OPENAI_API_KEY.strip()}",
                "Content-Type": "application/json",
            },
            json={
                "model": effective_model,
                "messages": messages,
                "temperature": float(temperature),
                "max_tokens": int(max_tokens),
                "response_format": {"type": "json_object"},
            },
            timeout=HTTP_TIMEOUT,
        )
        if res.status_code != 200:
            raise LLMProviderError(f"OpenAI API returned HTTP {res.status_code}.")

        body = res.json()
        choices = body.get("choices") or []
        raw_text = ((choices[0].get("message") or {}).get("content") or "") if choices else ""
        parsed = parse_llm_json_output(raw_text)

        return LLMResponse(
            reply_text=str(parsed.get("reply_text") or "").strip(),
            recommended_product_ids=[str(x) for x in (parsed.get("recommended_product_ids") or [])],
            complementary_product_ids=[str(x) for x in (parsed.get("complementary_product_ids") or [])],
            follow_up_questions=[str(q) for q in (parsed.get("follow_up_questions") or [])[:4]],
            provider_used=self.provider_code,
            model_used=effective_model,
        )
