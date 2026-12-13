"""Submit, authorize, and read durable asynchronous agent workflow runs.

This service keeps HTTP concerns out of queue persistence, validates exact system scope,
and uses caller supplied idempotency keys without deduplicating intentional new work.
"""

import hashlib
import json
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.jobs.build_runs import is_build_execution
from core.v1.services.agents.jobs.store import AgentRunStore
from core.v1.services.conversation.scope_service import ConversationScopeService
from model.api.v1.agent_run import (
    AgentRunEventResponse,
    AgentRunResponse,
    AgentRunSubmissionResponse,
    DurableAgentRequest,
)
from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import AgentRun
from utils.v1.enum import SystemStatus
from utils.v1.errors import (
    AuthorizationError,
    BadRequestError,
    ConflictError,
    NotFoundError,
)
from utils.v1.section_access import STAGE_GATES, require_section_editor


class AgentRunService:
    """Coordinate durable agent run submission and authorized reads."""

    @staticmethod
    async def submit(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        request: DurableAgentRequest,
        correlation_id: UUID,
        idempotency_key: str | None = None,
        *,
        commit: bool = True,
        approved_plan_id: UUID | None = None,
        approved_handoff_id: UUID | None = None,
    ) -> AgentRunSubmissionResponse:
        """Queue one command or return its idempotent predecessor."""
        conversation_id = request.conversation_id
        scope = await ConversationScopeService.load_visible(
            session,
            principal,
            system_id,
            conversation_id=conversation_id,
        )
        assert scope.version is not None
        await session.refresh(scope.system, with_for_update=True)
        if scope.system.status == SystemStatus.DELETED:
            raise NotFoundError("Project not found.")
        payload = request.model_dump(mode="json")
        if request.action == "chat" and payload.get("review_artifact_id") is None:
            payload.pop("review_artifact_id", None)
        if approved_plan_id is not None:
            assert request.action == "start_build"
            payload["_approved_plan_id"] = str(approved_plan_id)
        if approved_handoff_id is not None:
            payload["_approved_handoff_id"] = str(approved_handoff_id)
        serialized = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        request_hash = hashlib.sha256(serialized).hexdigest()
        if request.action == "chat" and payload.get("review_intent") is None:
            # Plain Chat does not need a new queued field. Keep the existing hash
            # so retrying a request across this change remains idempotent.
            payload.pop("review_intent", None)
        key_hash = AgentRunService._idempotency_hash(idempotency_key)
        if key_hash is not None:
            existing = await session.scalar(
                select(AgentRun).where(
                    AgentRun.system_id == system_id,
                    AgentRun.created_by_id == principal.user_id,
                    AgentRun.idempotency_key == key_hash,
                )
            )
            if existing is not None:
                if existing.request_hash != request_hash:
                    raise ConflictError(
                        "The idempotency key was already used for another request."
                    )
                return AgentRunService._submission(existing, reused=True)
        run = AgentRun(
            id=uuid4(),
            system_id=system_id,
            system_version_id=scope.version.id,
            conversation_id=conversation_id,
            created_by_id=principal.user_id,
            action=request.action,
            request_payload=payload,
            request_hash=request_hash,
            idempotency_key=key_hash,
            status="queued",
            event_sequence=0,
            attempt_count=0,
            correlation_id=correlation_id,
        )
        if (run.action == "decide_build" and is_build_execution(run)) or (
            run.action == "retry_current_step"
            and scope.system.current_stage == "build"
            and scope.system.working_version_id == run.system_version_id
            and scope.conversation is not None
            and scope.conversation.view_key == "build"
        ):
            run.current_stage = "build"
        session.add(run)
        try:
            await session.flush()
        except IntegrityError:
            if not commit:
                raise
            await session.rollback()
            if key_hash is None:
                raise
            existing = await session.scalar(
                select(AgentRun).where(
                    AgentRun.system_id == system_id,
                    AgentRun.created_by_id == principal.user_id,
                    AgentRun.idempotency_key == key_hash,
                )
            )
            if existing is None:
                raise
            if existing.request_hash != request_hash:
                raise ConflictError(
                    "The idempotency key was already used for another request."
                ) from None
            return AgentRunService._submission(existing, reused=True)
        await AgentRunStore.append(
            session,
            run,
            "agent_run_queued",
            {
                "system_id": str(system_id),
                "run_id": str(run.id),
                "status": "queued",
                "message": "Your request is queued",
            },
        )
        if commit:
            await session.commit()
        return AgentRunService._submission(run, reused=False)

    @staticmethod
    async def read(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        run_id: UUID,
    ) -> AgentRunResponse:
        """Return one visible durable run."""
        run = await AgentRunStore.load_visible(session, principal, system_id, run_id)
        return AgentRunResponse.model_validate(run)

    @staticmethod
    async def cancel(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        run_id: UUID,
    ) -> AgentRunResponse:
        """Cancel a queued or running command and make the event replayable."""
        visible = await AgentRunStore.load_visible(
            session, principal, system_id, run_id
        )
        if visible.action == "chat":
            if visible.created_by_id != principal.user_id:
                raise AuthorizationError(
                    "Only the conversation requester can stop this response."
                )
        else:
            scope = await ConversationScopeService.load_visible(
                session, principal, system_id
            )
            gate = STAGE_GATES.get(
                visible.current_stage
                or (
                    "build"
                    if is_build_execution(visible)
                    else scope.system.current_stage
                )
            )
            require_section_editor(scope, principal, gate)
        if visible.status == "cancelled" or visible.cancel_requested_at is not None:
            return AgentRunResponse.model_validate(visible)
        run = await session.scalar(
            select(AgentRun).where(AgentRun.id == run_id).with_for_update()
        )
        assert run is not None
        if run.status == "cancelled" or run.cancel_requested_at is not None:
            return AgentRunResponse.model_validate(run)
        if run.status not in {"queued", "running"}:
            raise ConflictError("Only a queued or running request can be cancelled.")
        if run.status == "running":
            run.cancel_requested_at = datetime.now(UTC)
            await AgentRunStore.append(
                session,
                run,
                "agent_run_cancellation_requested",
                {
                    "system_id": str(system_id),
                    "run_id": str(run_id),
                    "status": "running",
                    "step": "cancellation_requested",
                    "message": "Stopping your request",
                },
            )
            await session.commit()
            return AgentRunResponse.model_validate(run)
        await AgentRunStore.append(
            session,
            run,
            "agent_run_cancelled",
            {
                "system_id": str(system_id),
                "run_id": str(run_id),
                "status": "cancelled",
                "message": "Your request was cancelled",
            },
        )
        await AgentRunStore.finish(session, run, "cancelled")
        return AgentRunResponse.model_validate(run)

    @staticmethod
    async def events(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        run_id: UUID,
        after: int,
    ) -> list[AgentRunEventResponse]:
        """Return an authorized ordered event page after one sequence."""
        events, _, _ = await AgentRunStore.event_page(
            session, principal, system_id, run_id, after
        )
        return events

    @staticmethod
    async def event_page(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        run_id: UUID,
        after: int,
    ) -> tuple[list[AgentRunEventResponse], str, int]:
        """Read events and terminal state together under one visibility check."""
        return await AgentRunStore.event_page(
            session, principal, system_id, run_id, after
        )

    @staticmethod
    def _submission(run: AgentRun, *, reused: bool) -> AgentRunSubmissionResponse:
        """Build a submission response with its idempotency outcome."""
        data = AgentRunResponse.model_validate(run).model_dump()
        return AgentRunSubmissionResponse(**data, reused=reused)

    @staticmethod
    def _idempotency_hash(value: str | None) -> str | None:
        """Validate and hash an optional caller supplied idempotency key."""
        if value is None:
            return None
        normalized = value.strip()
        if not normalized or len(normalized) > 200:
            raise BadRequestError("Idempotency-Key must contain 1 to 200 characters.")
        return hashlib.sha256(normalized.encode()).hexdigest()
