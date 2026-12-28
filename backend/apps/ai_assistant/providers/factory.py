"""Factory resolving the admin-configured LLM provider with zero-downtime fallback."""
from __future__ import annotations

from .anthropic_provider import AnthropicLLMProvider
from .base import BaseLLMProvider
from .gemini_provider import GeminiLLMProvider
from .grounded_fallback import DatabaseGroundedAdvisorProvider
from .openai_provider import OpenAILLMProvider

_LLM_PROVIDERS: dict[str, BaseLLMProvider] = {
    "gemini": GeminiLLMProvider(),
    "openai": OpenAILLMProvider(),
    "anthropic": AnthropicLLMProvider(),
}

_GROUNDED_FALLBACK = DatabaseGroundedAdvisorProvider()


def get_available_providers_status() -> dict[str, bool]:
    return {code: adapter.is_configured() for code, adapter in _LLM_PROVIDERS.items()}


def resolve_llm_provider(preferred_code: str) -> tuple[BaseLLMProvider, BaseLLMProvider]:
    """
    Returns `(primary_provider, fallback_provider)`.
    1. Uses admin-configured `preferred_code` (`gemini`, `openai`, `anthropic`) if its API key is set.
    2. Otherwise checks if another configured LLM API key is available.
    3. Otherwise uses `DatabaseGroundedAdvisorProvider` so local/staging environments
       deliver verified PostgreSQL product recommendations without crashing.
    """
    norm = (preferred_code or "gemini").strip().lower()
    preferred = _LLM_PROVIDERS.get(norm)
    if preferred and preferred.is_configured():
        return preferred, _GROUNDED_FALLBACK

    for adapter in _LLM_PROVIDERS.values():
        if adapter.is_configured():
            return adapter, _GROUNDED_FALLBACK

    return _GROUNDED_FALLBACK, _GROUNDED_FALLBACK
