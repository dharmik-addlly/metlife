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

from core.v1.services.agents.jobs.build_runs import build_runs, is_build_execution
from core.v1.services.agents.jobs.store import AgentRunStore
from core.v1.services.conversation.conversation_service import ConversationService
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.lifecycle.deliverable import (
    PENDING_ARCHITECTURE_DECISIONS,
    PENDING_TEST_DECISIONS,
)
from core.v1.services.lifecycle.review_draft import (
    ER_ANSWERS_REQUIRED,
    MODEL_QUESTIONS_PENDING,
    has_pending_review_questions,
)
from core.v1.services.system.version_lock_service import SystemVersionLockService
from model.api.v1.agent_run import (
    AgentRunEventResponse,
    AgentRunResponse,
    AgentRunSubmissionResponse,
    DurableAgentRequest,
)
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.context import ChatAction
from model.database.v1 import AgentRun
from utils.v1.constant import PROJECT_CONVERSATION_VIEW_KEY
from utils.v1.enum import SystemStatus
from utils.v1.errors import (
    AuthorizationError,
    BadRequestError,
    ConflictError,
    NotFoundError,
)
from utils.v1.section_access import STAGE_GATES, require_section_editor


def _command_hash(payload: dict) -> str:
    """Use the exact canonical payload stored for this command."""
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(serialized).hexdigest()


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
        # Match artifact saves. Inserting a run also locks its version via the FK.
        await SystemVersionLockService.lock_exact(session, system_id, scope.version.id)
        await session.refresh(scope.system, with_for_update=True)
        if scope.system.status == SystemStatus.DELETED:
            raise NotFoundError("Project not found.")
        payload = request.model_dump(mode="json")
        if (
            request.action == "refresh_context"
            and payload.get("removes_artifact_id") is None
        ):
            payload.pop("removes_artifact_id", None)
        if request.action == "chat" and payload.get("review_artifact_id") is None:
            payload.pop("review_artifact_id", None)
        if approved_plan_id is not None:
            assert request.action == "start_build"
            payload["_approved_plan_id"] = str(approved_plan_id)
        if approved_handoff_id is not None:
            payload["_approved_handoff_id"] = str(approved_handoff_id)
        if request.action == "chat" and payload.get("review_intent") is None:
            payload.pop("review_intent", None)
        request_hash = _command_hash(payload)
        key_hash = AgentRunService._idempotency_hash(idempotency_key)

        async def replay() -> AgentRunSubmissionResponse | None:
            """Read the current state after locking or losing a concurrent insert."""
            existing = await session.scalar(
                select(AgentRun)
                .where(
                    AgentRun.system_id == system_id,
                    AgentRun.created_by_id == principal.user_id,
                    AgentRun.idempotency_key == key_hash,
                )
                .execution_options(populate_existing=True)
            )
            if existing is None:
                return None
            # An earlier writer hashed a null intent before dropping it from storage.
            if existing.request_hash != request_hash and not (
                request.action == "chat"
                and "review_intent" not in payload
                and existing.request_hash
                == _command_hash(dict(payload, review_intent=None))
            ):
                raise ConflictError(
                    "The idempotency key was already used for another request."
                ) from None
            response = AgentRunService._submission(existing, reused=True)
            if commit:
                await session.commit()
            return response

        if key_hash is not None and (existing := await replay()):
            return existing
        retry = request.action == "retry_current_step"
        if (
            conversation_id is None or retry
        ) and scope.version.id != scope.system.working_version_id:
            raise ConflictError("The working version changed. Reopen the project.")
        if conversation_id is not None and (
            retry or (key_hash is None and request.action != "chat")
        ):
            # Automatic recovery keeps the original action. A manual retry must
            # join that run instead of bypassing its provider backoff and budget.
            same_work = AgentRun.action == request.action
            if retry:
                recovery = AgentRun.request_payload["_recovery_checkpoint_id"]
                # Build recovery retains its original action without the generic
                # stage checkpoint field. Share that job and its retry allowance.
                same_work = (
                    same_work
                    | recovery.as_string().is_not(None)
                    | build_runs(system_id, scope.version.id).whereclause
                )
            else:
                same_work = same_work & (AgentRun.request_hash == request_hash)
            active = await session.scalar(
                select(AgentRun)
                .where(
                    AgentRun.system_id == system_id,
                    AgentRun.system_version_id == scope.version.id,
                    AgentRun.created_by_id == principal.user_id,
                    AgentRun.conversation_id == conversation_id,
                    same_work,
                    AgentRun.status.in_(("queued", "running")),
                    AgentRun.cancel_requested_at.is_(None),
                )
                .execution_options(populate_existing=True)
                .order_by(AgentRun.created_at.desc())
                .limit(1)
            )
            if active is not None:
                response = AgentRunService._submission(active, reused=True)
                if commit:
                    await session.commit()
                return response
        # Give the reviewer the outstanding action before a worker consumes the
        # decision gate. A request for changes still goes through normal revision.
        blockers = {
            "decide_architecture": PENDING_ARCHITECTURE_DECISIONS,
            "decide_test_cases": PENDING_TEST_DECISIONS,
        }
        if request.action == "decide_data_design" and request.step == "model":
            blockers[request.action] = MODEL_QUESTIONS_PENDING
        if (
            (blocker := blockers.get(request.action))
            and request.decision == "approve"
            and await has_pending_review_questions(
                session, system_id, scope.version.id, request.artifact_id, blocker
            )
        ):
            raise ConflictError(
                ER_ANSWERS_REQUIRED if blocker == MODEL_QUESTIONS_PENDING else blocker
            )
        if (
            conversation_id is None
            and isinstance(request, ChatAction)
            and request.view_key == PROJECT_CONVERSATION_VIEW_KEY
        ):
            conversation = await ConversationService.default_project(
                session, principal, scope, correlation_id, stage_key=request.stage_key
            )
            conversation_id = conversation.id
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
            if existing := await replay():
                return existing
            raise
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
        await AgentRunStore.load_visible(session, principal, system_id, run_id)
        # The worker may advance to a different review gate before we get the lock.
        run = await AgentRunStore.lock(session, run_id)
        if run is None or run.system_id != system_id:
            raise NotFoundError("Agent run not found.")
        if run.action == "chat":
            if run.created_by_id != principal.user_id:
                raise AuthorizationError(
                    "Only the conversation requester can stop this response."
                )
        else:
            scope = await ConversationScopeService.load_visible(
                session, principal, system_id
            )
            gate = STAGE_GATES.get(
                run.current_stage
                or ("build" if is_build_execution(run) else scope.system.current_stage)
            )
            require_section_editor(scope, principal, gate)
        if run.status == "cancelled" or run.cancel_requested_at is not None:
            response = AgentRunResponse.model_validate(run)
            await session.commit()
            return response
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
        await AgentRunStore.finish_cancelled(session, run)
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
