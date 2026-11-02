"""Compose the version-one FastAPI routes in one explicit blueprint.

This module is part of the AIAE backend and exposes the focused responsibility
described above.
"""

from core import connect_router
from core.v1.api.agents.agent_run_api import router as agent_runs
from core.v1.api.agents.agent_stream_api import router as agent_stream
from core.v1.api.agents.code_change_api import router as code_changes
from core.v1.api.auth.auth_api import router as authentication
from core.v1.api.conversation.conversation_api import router as conversations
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
    tags=["Conversations"],
)
connect_router.include_router(
    agent_stream,
    prefix="/systems",
    tags=["Agent Workflows"],
)
connect_router.include_router(
    agent_runs,
    prefix="/systems",
    tags=["Agent Workflows"],
)
connect_router.include_router(
    code_changes,
    prefix="/systems",
    tags=["Code Changes"],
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
