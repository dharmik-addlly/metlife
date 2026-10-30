"""Google Gemini integration boundary.

This module marks the gemini package and exposes its supported public interface to
callers.
"""

from core.v1.integrations.gemini.dependency import get_ai_provider
from core.v1.integrations.gemini.provider import GeminiAIProvider

__all__ = ["GeminiAIProvider", "get_ai_provider"]
