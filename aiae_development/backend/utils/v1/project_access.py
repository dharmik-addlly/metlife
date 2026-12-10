"""Project-scoped ownership and archived project access."""

from sqlalchemy import literal, or_, select
from sqlalchemy.sql.elements import ColumnElement

from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import AccessAssignment, System
from utils.v1.enum import AssignmentStatus, RoleKey, SystemStatus


def project_owner_condition(principal: CurrentPrincipal) -> ColumnElement[bool]:
    """A workspace role alone never grants ownership of another project."""
    return (
        select(AccessAssignment.id)
        .where(
            AccessAssignment.system_id == System.id,
            AccessAssignment.user_id == principal.user_id,
            AccessAssignment.role_key == RoleKey.PROJECT_OWNER,
            AccessAssignment.status == AssignmentStatus.ACTIVE,
        )
        .correlate(System)
        .exists()
    )


def project_open_condition(principal: CurrentPrincipal) -> ColumnElement[bool]:
    """Archived projects are available only to admins and assigned owners."""
    if principal.is_workspace_admin:
        return literal(True)
    return or_(
        System.status != SystemStatus.ARCHIVED, project_owner_condition(principal)
    )
