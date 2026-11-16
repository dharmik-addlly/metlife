"""Request-scoped AI provider dependency.

This module adapts an external platform to an internal AIAE contract so business
services remain provider independent.
"""

from collections.abc import AsyncIterator
from contextlib import aclosing

from config.v1.metiq_config import gemini_config
from core.v1.integrations.gemini.provider import GeminiAIProvider
from core.v1.services.agents.runtime.contracts import AIProvider
from model.api.v1.context import (
    AgentStreamRequest,
    CodeRunControlAction,
    DecideCodePlanAction,
    DecideCodeReviewAction,
)
from utils.v1.errors import ProviderUnavailableError


async def get_ai_provider() -> AsyncIterator[AIProvider]:
    """Return AI provider."""
    if not gemini_config.GEMINI_ENABLED:
        raise ProviderUnavailableError("provider_disabled")
    if not gemini_config.GOOGLE_CLOUD_PROJECT:
        raise ProviderUnavailableError("provider_not_configured")

    provider = GeminiAIProvider(gemini_config)
    try:
        yield provider
    finally:
        await provider.aclose()


async def get_agent_stream_provider(
    payload: AgentStreamRequest,
) -> AsyncIterator[AIProvider | None]:
    """Skip model setup for code-run commands that only apply deterministic gates."""
    if isinstance(
        payload, (DecideCodePlanAction, DecideCodeReviewAction, CodeRunControlAction)
    ):
        yield None
        return

    async with aclosing(get_ai_provider()) as provider_stream:
        yield await anext(provider_stream)
