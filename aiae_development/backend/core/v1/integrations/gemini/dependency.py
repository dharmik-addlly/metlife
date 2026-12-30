"""Share AI provider setup and cleanup across HTTP requests and durable workers.

This module adapts an external platform to an internal AIAE contract so business
services remain provider independent.
"""

from collections.abc import AsyncGenerator
from contextlib import aclosing

from config.v1.agent_run_config import agent_run_config as settings
from config.v1.metiq_config import gemini_config
from core.v1.integrations.gemini.provider import GeminiAIProvider
from core.v1.services.agents.runtime.contracts import AIProvider
from core.v1.services.agents.runtime.model_routes import Route, RoutedProvider
from model.api.v1.build_code import (
    CodeRunControlAction,
    DecideCodePlanAction,
    DecideCodeReviewAction,
)
from model.api.v1.context import AgentStreamRequest
from utils.v1.errors import ProviderUnavailableError


def _route(name: str, model: str | None) -> Route:
    """Keep credentials scoped to the selected transport."""
    if name == "gemini":
        if not gemini_config.GEMINI_ENABLED:
            raise ProviderUnavailableError("provider_disabled")
        if not gemini_config.GOOGLE_CLOUD_PROJECT:
            raise ProviderUnavailableError("provider_not_configured")
        return Route(name, GeminiAIProvider(gemini_config), model)

    from core.v1.integrations.text_provider import TextProvider, supports_text

    key = (
        settings.AIAE_OPENAI_API_KEY
        if name == "openai"
        else settings.AIAE_ANTHROPIC_API_KEY
    )
    if not model or not key or not key.get_secret_value().strip():
        raise ProviderUnavailableError("provider_not_configured")
    return Route(name, TextProvider(name, key.get_secret_value()), model, supports_text)


async def get_ai_provider() -> AsyncGenerator[AIProvider]:
    """Yield one configured provider and close it when its caller exits."""
    target = settings.AIAE_FALLBACK_PROVIDER
    nodes = settings.AIAE_FALLBACK_NODES
    if target and (not nodes or not settings.AIAE_FALLBACK_MODEL):
        raise ProviderUnavailableError("provider_not_configured")
    primary = _route(settings.AIAE_AGENT_PROVIDER, settings.AIAE_AGENT_MODEL)
    provider = primary.provider
    try:
        if primary.model or target:
            fallback = _route(target, settings.AIAE_FALLBACK_MODEL) if target else None
            provider = RoutedProvider(primary, fallback, nodes)
        yield provider
    finally:
        await provider.aclose()


async def get_agent_stream_provider(
    payload: AgentStreamRequest,
) -> AsyncGenerator[AIProvider | None]:
    """Skip model setup for code-run commands that only apply deterministic gates."""
    if isinstance(
        payload, (DecideCodePlanAction, DecideCodeReviewAction, CodeRunControlAction)
    ):
        yield None
        return

    async with aclosing(get_ai_provider()) as provider_stream:
        yield await anext(provider_stream)
