"""Compose the version-one FastAPI routes in one explicit blueprint."""

from core import connect_router
from core.v1.api.auth.auth_api import router as authentication
from core.v1.api.context.agent_stream_api import router as agent_stream
from core.v1.api.context.clarification_api import router as clarifications
from core.v1.api.context.context_chat_api import router as context_chat
from core.v1.api.context.context_document_api import router as context_documents
from core.v1.api.conversation.conversation_api import router as conversations
from core.v1.api.conversation.message_api import router as conversation_messages
from core.v1.api.source.artifact_api import router as artifacts
from core.v1.api.source.source_category_api import router as source_categories
from core.v1.api.system.system_api import router as systems
from core.v1.api.system.system_member_api import router as system_members
from core.v1.api.system.system_version_api import router as system_versions
from core.v1.api.workspace.workspace_api import router as workspace

connect_router.include_router(
    authentication,
    prefix="/auth",
    tags=["Identity"],
)
connect_router.include_router(
    workspace,
    prefix="/workspace",
    tags=["Workspace"],
)
connect_router.include_router(
    systems,
    prefix="/systems",
    tags=["Systems"],
)
connect_router.include_router(
    system_members,
    prefix="/systems",
    tags=["Systems"],
)
connect_router.include_router(
    system_versions,
    prefix="/systems",
    tags=["Systems"],
)
connect_router.include_router(
    conversations,
    prefix="/systems",
    tags=["Context"],
)
connect_router.include_router(
    conversation_messages,
    prefix="/systems",
    tags=["Context"],
)
connect_router.include_router(
    clarifications,
    prefix="/systems",
    tags=["Context"],
)
connect_router.include_router(
    agent_stream,
    prefix="/systems",
    tags=["Context"],
)
connect_router.include_router(
    context_chat,
    prefix="/systems",
    tags=["Context"],
)
connect_router.include_router(
    context_documents,
    prefix="/systems",
    tags=["Context"],
)
connect_router.include_router(
    source_categories,
    prefix="/source-categories",
    tags=["Sources"],
)
connect_router.include_router(
    artifacts,
    prefix="/systems",
    tags=["Sources"],
)

__all__ = ["connect_router"]
