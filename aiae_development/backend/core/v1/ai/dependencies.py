"""Request-scoped AI provider dependency."""

from collections.abc import AsyncIterator

from config.v1.metiq_config import gemini_config
from core.v1.ai.contracts import AIProvider
from core.v1.ai.gemini_provider import GeminiProvider
from utils.v1.errors import ProviderUnavailableError


async def get_ai_provider() -> AsyncIterator[AIProvider]:
    if not gemini_config.GEMINI_ENABLED:
        raise ProviderUnavailableError("provider_disabled")
    if not gemini_config.GOOGLE_CLOUD_PROJECT:
        raise ProviderUnavailableError("provider_not_configured")

    provider = GeminiProvider(gemini_config)
    try:
        yield provider
    finally:
        await provider.aclose()
