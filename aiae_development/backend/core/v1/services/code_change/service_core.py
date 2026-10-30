"""Governed local planning, editing, checking, and review for AIAE code runs.

This module contains shared authorization, hashing, response conversion and repository
setup used by code-change components. It avoids duplicating core run invariants across
planning and build operations.
"""

import hashlib
import json
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.code_change_config import CodeChangeConfig
from core.v1.services.code_change.repository import LocalRepository
from core.v1.services.conversation.scope_service import ConversationScopeService
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.code_change import (
    CodePlan,
    CodeRunResponse,
)
from model.database.v1 import (
    AccessAssignment,
    CodeRun,
    CodeRunEvent,
)
from utils.v1.enum import AssignmentStatus, RoleKey
from utils.v1.errors import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
)


def _hash_json(value: object) -> str:
    """Return a deterministic digest for JSON."""
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _response(run: CodeRun) -> CodeRunResponse:
    """Build the API response for module."""
    return CodeRunResponse(
        id=run.id,
        system_id=run.system_id,
        system_version_id=run.system_version_id,
        context_package_id=run.context_package_id,
        state=run.state,
        base_sha=run.base_sha,
        plan=CodePlan.model_validate(run.plan),
        plan_hash=run.plan_hash,
        allowed_paths=run.allowed_paths,
        check_commands=run.check_commands,
        created_at=run.created_at,
        updated_at=run.updated_at,
    )


class _CodeChangeCore:
    """Define the data and behavior for code change core."""

    @staticmethod
    def _set_state(run: CodeRun, state: str) -> None:
        """Advance the durable state revision whenever the run state changes."""
        if run.state != state:
            run.state = state
            run.state_version = getattr(run, "state_version", 0) + 1

    @classmethod
    async def _repository(cls, system_id: UUID, relative: str) -> LocalRepository:
        """Load and return the configured repository for code change core."""
        settings = CodeChangeConfig()
        if (
            settings.APP_ENVIRONMENT != "development"
            or not settings.AIAE_CODE_PILOT_ENABLED
        ):
            raise ConflictError("Local code-run pilot is disabled on this server.")
        grants = settings.AIAE_CODE_REPOSITORIES
        if not grants:
            raise ConflictError("System repository grants are not configured.")
        if relative not in grants.get(str(system_id), []):
            raise AuthorizationError("Repository is not granted to this system.")
        return await LocalRepository.open(relative)

    @classmethod
    async def _require_operator(
        cls, session: AsyncSession, principal: CurrentPrincipal, run: CodeRun
    ) -> None:
        """Require operator before allowing the operation to continue."""
        if principal.is_workspace_admin or principal.user_id == run.created_by_id:
            return
        assignment = await session.scalar(
            select(AccessAssignment.id).where(
                AccessAssignment.user_id == principal.user_id,
                AccessAssignment.system_id == run.system_id,
                AccessAssignment.role_key == RoleKey.TECHNICAL_OWNER,
                AccessAssignment.status == AssignmentStatus.ACTIVE,
            )
        )
        if assignment is None:
            raise AuthorizationError("Code run operator access is required.")

    @classmethod
    async def _load(
        cls,
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        run_id: UUID,
        *,
        lock: bool = False,
    ) -> CodeRun:
        """Load and return code change core."""
        run = await session.scalar(
            select(CodeRun)
            .where(CodeRun.id == run_id, CodeRun.system_id == system_id)
            .with_for_update()
            if lock
            else select(CodeRun).where(
                CodeRun.id == run_id, CodeRun.system_id == system_id
            )
        )
        if run is None:
            raise NotFoundError("Code run not found.")
        await ConversationScopeService.load_visible(
            session, principal, system_id, version_id=run.system_version_id
        )
        return run

    @classmethod
    def _event(
        cls,
        session: AsyncSession,
        run: CodeRun,
        event_type: str,
        payload: dict,
        actor_id: UUID | None,
        correlation_id: UUID,
    ) -> None:
        """Build the durable event for code change core."""
        run.event_sequence += 1
        session.add(
            CodeRunEvent(
                id=uuid4(),
                run_id=run.id,
                sequence=run.event_sequence,
                event_type=event_type,
                payload=payload,
                actor_id=actor_id,
                correlation_id=correlation_id,
            )
        )
