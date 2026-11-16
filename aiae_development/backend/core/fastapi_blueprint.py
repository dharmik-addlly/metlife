"""Register every version-one API router on the shared FastAPI blueprint.

API modules own endpoint behavior. This module only assigns their URL prefixes and
OpenAPI tags, keeping the complete public route structure easy to audit in one place.
"""

from core import connect_router
from core.v1.api.agents.agent_run_api import router as agent_run_router
from core.v1.api.agents.agent_stream_api import router as agent_stream_router
from core.v1.api.agents.code_change_api import router as code_change_router
from core.v1.api.agents.planning_api import router as planning_router
from core.v1.api.agents.prototype_api import router as prototype_router
from core.v1.api.auth.auth_api import router as auth_router
from core.v1.api.conversation.conversation_api import router as conversation_router
from core.v1.api.source.artifact_api import router as artifact_router
from core.v1.api.source.source_category_api import router as source_category_router
from core.v1.api.system.github_api import router as github_router
from core.v1.api.system.github_callback_api import router as github_callback_router
from core.v1.api.system.system_api import router as system_router
from core.v1.api.system.system_member_api import router as system_member_router
from core.v1.api.system.system_version_api import router as system_version_router
from core.v1.api.workspace.workspace_api import router as workspace_router

# Identifies the current authenticated user.
connect_router.include_router(
    auth_router,
    prefix="/auth",
    tags=["Identity"],
)

# Reads the fixed workspace and administers workspace memberships.
connect_router.include_router(
    workspace_router,
    prefix="/workspace",
    tags=["Workspace"],
)

# Creates, lists, reads, and updates governed systems.
connect_router.include_router(
    system_router,
    prefix="/systems",
    tags=["Systems"],
)

# Reads and assigns system-scoped member roles.
connect_router.include_router(
    system_member_router,
    prefix="/systems",
    tags=["Systems"],
)

# Manages system-version history and working-version activation.
connect_router.include_router(
    system_version_router,
    prefix="/systems",
    tags=["Systems"],
)

# Reads governed conversation summaries and message history.
connect_router.include_router(
    conversation_router,
    prefix="/systems",
    tags=["Conversations"],
)

# Runs a connected agent workflow and streams its live progress.
connect_router.include_router(
    agent_stream_router,
    prefix="/systems",
    tags=["Agent Workflows"],
)

# Submits, cancels, inspects, and replays durable asynchronous agent runs.
connect_router.include_router(
    agent_run_router,
    prefix="/systems",
    tags=["Agent Workflows"],
)

# Exposes code-run status, review evidence, and durable event streams.
connect_router.include_router(
    code_change_router,
    prefix="/systems",
    tags=["Code Changes"],
)

# Lists controlled source categories available for document uploads.
connect_router.include_router(prototype_router, prefix="/systems", tags=["Prototypes"])
connect_router.include_router(planning_router, prefix="/systems", tags=["Planning"])

# Lists controlled source categories available for document uploads.
connect_router.include_router(
    source_category_router,
    prefix="/source-categories",
    tags=["Sources"],
)

# Uploads, lists, reads, and downloads governed source artifacts.
connect_router.include_router(
    artifact_router,
    prefix="/systems",
    tags=["Sources"],
)

connect_router.include_router(github_router, prefix="/systems", tags=["GitHub"])
connect_router.include_router(
    github_callback_router, prefix="/integrations/github", tags=["GitHub"]
)

__all__ = ["connect_router"]
