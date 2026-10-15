"""Google Gemini integration boundary."""

from core.v1.integrations.gemini.dependency import get_ai_provider
from core.v1.integrations.gemini.provider import GeminiAIProvider

__all__ = ["GeminiAIProvider", "get_ai_provider"]
