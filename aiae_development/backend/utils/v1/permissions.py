"""Pure authorization predicates used by foundation services.

This module provides a focused technical helper shared by backend components without
owning business workflow decisions.
"""

from utils.v1.enum import RoleKey


def can_view_system(
    *,
    workspace_role: RoleKey | None,
    system_roles: set[RoleKey],
) -> bool:
    """Return whether view system."""
    return workspace_role is RoleKey.WORKSPACE_ADMIN or bool(system_roles)


def can_manage_workspace_members(workspace_role: RoleKey | None) -> bool:
    """Return whether manage workspace members."""
    return workspace_role is RoleKey.WORKSPACE_ADMIN


def can_manage_system_members(
    *,
    workspace_role: RoleKey | None,
    primary_system_roles: set[RoleKey],
) -> bool:
    """Return whether manage system members."""
    if workspace_role is RoleKey.WORKSPACE_ADMIN:
        return True
    return bool(
        primary_system_roles
        & {RoleKey.PROJECT_OWNER, RoleKey.BUSINESS_OWNER, RoleKey.TECHNICAL_OWNER}
    )
