"""Official Google Gemini REST API Provider (`v1beta/models/{model}:generateContent`)."""
from __future__ import annotations

import json
from typing import Any

import requests
from django.conf import settings

from .base import BaseLLMProvider, LLMProviderError, LLMResponse, parse_llm_json_output

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
HTTP_TIMEOUT = 25


class GeminiLLMProvider(BaseLLMProvider):
    provider_code = "gemini"

    def is_configured(self) -> bool:
        return bool(getattr(settings, "GEMINI_API_KEY", "").strip())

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
            raise LLMProviderError("GEMINI_API_KEY is not configured.")

        effective_model = (model_name or "gemini-2.5-flash").strip()
        if not effective_model.startswith("gemini"):
            effective_model = "gemini-2.5-flash"

        contents = []
        for msg in conversation_messages[-10:]:
            role = "model" if msg["role"].upper() == "ASSISTANT" else "user"
            contents.append({"role": role, "parts": [{"text": msg["content"]}]})

        # Inject authoritative database RAG context on the final user turn
        context_block = (
            "\n\n[VERIFIED_DATABASE_CONTEXT_JSON]\n"
            + json.dumps(rag_context, ensure_ascii=False)
        )
        if contents and contents[-1]["role"] == "user":
            contents[-1]["parts"][0]["text"] += context_block
        else:
            contents.append({"role": "user", "parts": [{"text": context_block}]})

        res = requests.post(
            f"{GEMINI_API_BASE}/{effective_model}:generateContent",
            headers={
                "x-goog-api-key": settings.GEMINI_API_KEY.strip(),
                "Content-Type": "application/json",
            },
            json={
                "systemInstruction": {"parts": [{"text": system_prompt}]},
                "contents": contents,
                "generationConfig": {
                    "temperature": float(temperature),
                    "maxOutputTokens": int(max_tokens),
                    "responseMimeType": "application/json",
                },
            },
            timeout=HTTP_TIMEOUT,
        )
        if res.status_code != 200:
            raise LLMProviderError(f"Gemini API returned HTTP {res.status_code}.")

        body = res.json()
        candidates = body.get("candidates") or []
        parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
        raw_text = "".join(str(p.get("text") or "") for p in parts)
        parsed = parse_llm_json_output(raw_text)

        return LLMResponse(
            reply_text=str(parsed.get("reply_text") or "").strip(),
            recommended_product_ids=[str(x) for x in (parsed.get("recommended_product_ids") or [])],
            complementary_product_ids=[str(x) for x in (parsed.get("complementary_product_ids") or [])],
            follow_up_questions=[str(q) for q in (parsed.get("follow_up_questions") or [])[:4]],
            provider_used=self.provider_code,
            model_used=effective_model,
        )
