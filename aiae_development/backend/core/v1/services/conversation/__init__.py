"""Public conversation service interface.

API routes import ConversationService through this package interface.
Conversation scope and message implementation details remain private modules.
"""

from core.v1.services.conversation.conversation_service import ConversationService
from core.v1.services.conversation.scope_service import ConversationScopeService

__all__ = ["ConversationService", "ConversationScopeService"]
