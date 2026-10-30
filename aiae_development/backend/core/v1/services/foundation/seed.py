"""Idempotent creation of the fixed workspace and development administrator.

The service creates the configured regional workspace, development user and
administrator assignment when missing. Repeated calls are safe, while conflicting
configured identities fail without changing existing records.
"""

from dataclasses import dataclass
from uuid import UUID, uuid4

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.foundation_config import FoundationConfig
from model.database.v1 import AccessAssignment, AuditEvent, User, Workspace
from utils.v1.constant import EVENT_WORKSPACE_SEEDED
from utils.v1.enum import AssignmentStatus, RoleKey, UserStatus
from utils.v1.errors import ConflictError


@dataclass(frozen=True, slots=True)
class SeedResult:
    """Store the values that define seed result."""

    workspace_id: UUID
    user_id: UUID
    assignment_id: UUID
    created: bool


class FoundationSeedService:
    """Coordinate foundation seed business operations."""

    @staticmethod
    async def seed(
        session: AsyncSession,
        config: FoundationConfig,
    ) -> SeedResult:
        """Create required foundation seed records when they are missing."""
        try:
            result = await FoundationSeedService._seed(session, config)
            await session.commit()
            return result
        except BaseException:
            await session.rollback()
            raise

    @staticmethod
    async def _seed(
        session: AsyncSession,
        config: FoundationConfig,
    ) -> SeedResult:
        """Create required foundation seed records when they are missing."""
        created = False
        workspace = await session.scalar(
            select(Workspace).where(
                Workspace.workspace_key == config.AIAE_WORKSPACE_KEY
            )
        )
        if workspace is None:
            workspace = Workspace(
                workspace_key=config.AIAE_WORKSPACE_KEY,
                region_code=config.AIAE_REGION_CODE,
                environment=config.AIAE_WORKSPACE_ENVIRONMENT,
                status=config.AIAE_WORKSPACE_STATUS,
            )
            session.add(workspace)
            await session.flush()
            created = True
        elif (
            workspace.region_code != config.AIAE_REGION_CODE
            or workspace.environment != config.AIAE_WORKSPACE_ENVIRONMENT
            or workspace.status != config.AIAE_WORKSPACE_STATUS
        ):
            raise ConflictError(
                "The configured workspace key already has different settings."
            )

        users = list(
            (
                await session.scalars(
                    select(User).where(
                        User.tenant_id == config.DEV_IDENTITY_TENANT_ID,
                        or_(
                            User.object_id == config.DEV_IDENTITY_OBJECT_ID,
                            User.email == str(config.DEV_IDENTITY_EMAIL),
                        ),
                    )
                )
            ).all()
        )
        if len(users) > 1:
            raise ConflictError(
                "The configured development identity conflicts with existing users."
            )
        user = users[0] if users else None
        if user is None:
            user = User(
                tenant_id=config.DEV_IDENTITY_TENANT_ID,
                object_id=config.DEV_IDENTITY_OBJECT_ID,
                email=str(config.DEV_IDENTITY_EMAIL),
                status=UserStatus.ACTIVE,
            )
            session.add(user)
            await session.flush()
            created = True
        elif (
            user.object_id != config.DEV_IDENTITY_OBJECT_ID
            or str(user.email).lower() != str(config.DEV_IDENTITY_EMAIL).lower()
            or user.status != UserStatus.ACTIVE
        ):
            raise ConflictError(
                "The configured development identity does not match the existing user."
            )

        assignment = await session.scalar(
            select(AccessAssignment).where(
                AccessAssignment.user_id == user.id,
                AccessAssignment.workspace_id == workspace.id,
                AccessAssignment.role_key == RoleKey.WORKSPACE_ADMIN,
            )
        )
        if assignment is None:
            assignment = AccessAssignment(
                user_id=user.id,
                workspace_id=workspace.id,
                system_id=None,
                role_key=RoleKey.WORKSPACE_ADMIN,
                is_primary=True,
                status=AssignmentStatus.ACTIVE,
                assigned_by_id=user.id,
            )
            session.add(assignment)
            await session.flush()
            created = True
        elif assignment.status != AssignmentStatus.ACTIVE or not assignment.is_primary:
            raise ConflictError(
                "The existing development administrator assignment is not active "
                "and primary."
            )

        if created:
            session.add(
                AuditEvent(
                    workspace_id=workspace.id,
                    system_id=None,
                    user_id=user.id,
                    event_type=EVENT_WORKSPACE_SEEDED,
                    subject_type="workspace",
                    subject_id=workspace.id,
                    correlation_id=uuid4(),
                )
            )

        return SeedResult(
            workspace_id=workspace.id,
            user_id=user.id,
            assignment_id=assignment.id,
            created=created,
        )
