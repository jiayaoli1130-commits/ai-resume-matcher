from functools import lru_cache

from app.core.config import Settings, get_settings
from app.services.llm.base import LLMClient, LLMError, MockLLMClient
from app.services.llm.openai_client import OpenAILLMClient


def create_llm_client(settings: Settings) -> LLMClient:
    provider = settings.llm_provider.lower()

    if provider == "mock":
        return MockLLMClient()

    if provider != "openai":
        raise LLMError(
            f"Unsupported LLM provider: {settings.llm_provider}",
            provider=provider,
        )

    if not settings.openai_api_key:
        raise LLMError(
            "OPENAI_API_KEY is required for the OpenAI LLM provider.",
            provider=provider,
        )

    if not settings.llm_model:
        raise LLMError(
            "LLM_MODEL is required for the OpenAI LLM provider.",
            provider=provider,
        )

    return OpenAILLMClient(
        api_key=settings.openai_api_key,
        model=settings.llm_model,
        timeout_seconds=settings.llm_timeout_seconds,
        max_retries=settings.llm_max_retries,
        retry_backoff_seconds=settings.llm_retry_backoff_seconds,
    )


@lru_cache
def get_llm_client() -> LLMClient:
    return create_llm_client(get_settings())
