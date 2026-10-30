"""Public workspace and access service interface.

API routes import workspace read and membership services from this package interface.
Authorization and persistence details remain in their implementation modules.
"""

from core.v1.services.workspace.access_service import AccessService
from core.v1.services.workspace.workspace_service import WorkspaceService

__all__ = ["AccessService", "WorkspaceService"]
