"""Request-scoped AI provider dependency."""

from collections.abc import AsyncIterator

from config.v1.metiq_config import gemini_config
from core.v1.integrations.gemini.provider import GeminiAIProvider
from core.v1.services.agents.provider_contracts import AIProvider
from utils.v1.errors import ProviderUnavailableError


async def get_ai_provider() -> AsyncIterator[AIProvider]:
    if not gemini_config.GEMINI_ENABLED:
        raise ProviderUnavailableError("provider_disabled")
    if not gemini_config.GOOGLE_CLOUD_PROJECT:
        raise ProviderUnavailableError("provider_not_configured")

    provider = GeminiAIProvider(gemini_config)
    try:
        yield provider
    finally:
        await provider.aclose()
