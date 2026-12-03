"""Read saved lifecycle artifacts and durable progress for the live workspace."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.integrations.gemini.dependency import get_ai_provider
from core.v1.services.agents.runtime.contracts import AIProvider
from core.v1.services.auth import get_current_principal
from core.v1.services.build.decisions import project_build_decisions
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.lifecycle.evidence_queries import (
    deliverable_stage,
    require_approved_artifacts,
)
from core.v1.services.lifecycle.summary import (
    REVIEWED_KINDS,
    artifact_review_records,
    load_lifecycle_summary,
)
from core.v1.services.requirements.approved_revision import queue_requirement_change
from core.v1.services.requirements.editing import RequirementEdit, edit_requirement
from core.v1.services.requirements.test_case_editing import (
    TestCaseEdit,
    revise_test_case,
)
from core.v1.services.requirements.working_draft import (
    queue_working_draft_review,
    read_working_draft,
    stage_requirement,
)
from core.v1.services.system.version_lock_service import SystemVersionLockService
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.dependencies import get_artifact_storage
from model.api.v1.agent_run import AgentRunSubmissionResponse
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.conversation import StrictRequest, StrictResponse
from model.api.v1.requirements import RequirementsArtifactResponse
from model.database.v1 import (
    AgentRun,
    Artifact,
    ArtifactChangeRequest,
    AuditEvent,
    Conversation,
)
from utils.v1.connections import get_db
from utils.v1.constant import REQUIREMENT_CHANGE_VIEW_PREFIX
from utils.v1.errors import BadRequestError, ConflictError, NotFoundError
from utils.v1.request_context import get_request_correlation_id

router = APIRouter()
_TEST_CASE_ITEM = "/{system_id}/test-cases/{artifact_id}/items/{case_id}"


@router.put(
    _TEST_CASE_ITEM, response_model=RequirementsArtifactResponse, status_code=201
)
async def edit_test_case(
    system_id: UUID,
    artifact_id: UUID,
    case_id: str,
    payload: TestCaseEdit,
    request: Request,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[ArtifactStorage, Depends(get_artifact_storage)],
) -> RequirementsArtifactResponse:
    """Save the case changes in a fresh test case baseline."""
    return await revise_test_case(
        session,
        principal,
        system_id,
        artifact_id,
        case_id,
        payload,
        storage,
        get_request_correlation_id(request),
    )


@router.delete(_TEST_CASE_ITEM, response_model=RequirementsArtifactResponse)
async def delete_test_case(
    system_id: UUID,
    artifact_id: UUID,
    case_id: str,
    request: Request,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[ArtifactStorage, Depends(get_artifact_storage)],
) -> RequirementsArtifactResponse:
    """Create a reviewable baseline without the specified case."""
    return await revise_test_case(
        session,
        principal,
        system_id,
        artifact_id,
        case_id,
        None,
        storage,
        get_request_correlation_id(request),
    )


_WORKING_DRAFT = "/{system_id}/requirements/{artifact_id}/working-draft"
_BUILD_DECISIONS = "/{system_id}/build/decisions"


class BuildDecisionReply(StrictRequest):
    """Reply to the exact decision and approved inputs shown in Conversation."""

    scope_key: str = Field(pattern=r"^build-decisions-[0-9a-f]{16}$")
    decision_id: str = Field(pattern=r"^DEC-[0-9a-f]{16}$")
    answer: str = Field(min_length=1, max_length=2000)


@router.get(_BUILD_DECISIONS)
async def read_build_decisions(
    system_id: UUID,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[ArtifactStorage, Depends(get_artifact_storage)],
) -> dict:
    return await project_build_decisions(session, principal, system_id, storage)


@router.post(_BUILD_DECISIONS)
async def answer_build_decision(
    system_id: UUID,
    payload: BuildDecisionReply,
    request: Request,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[ArtifactStorage, Depends(get_artifact_storage)],
) -> dict:
    answer = payload.answer.strip()
    if not answer:
        raise BadRequestError("Enter an answer to the decision.")
    return await project_build_decisions(
        session,
        principal,
        system_id,
        storage,
        reply=(
            payload.scope_key,
            payload.decision_id,
            answer,
            get_request_correlation_id(request),
        ),
    )


class WorkingRequirementEdit(RequirementEdit):
    """An edit and the staged item revision the reviewer saw."""

    draft_change_id: UUID | None = None


@router.get(_WORKING_DRAFT)
async def read_requirement_working_draft(
    system_id: UUID,
    artifact_id: UUID,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[ArtifactStorage, Depends(get_artifact_storage)],
) -> dict:
    return await read_working_draft(session, principal, system_id, artifact_id, storage)


@router.put(_WORKING_DRAFT + "/items/{requirement_id}")
async def stage_requirement_edit(
    system_id: UUID,
    artifact_id: UUID,
    requirement_id: str,
    payload: WorkingRequirementEdit,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[ArtifactStorage, Depends(get_artifact_storage)],
) -> dict:
    return await stage_requirement(
        session,
        principal,
        system_id,
        artifact_id,
        storage,
        requirement_id=requirement_id,
        edit=payload,
        draft_change_id=payload.draft_change_id,
    )


@router.post(_WORKING_DRAFT + "/changes/{request_id}")
async def apply_requirement_feedback(
    system_id: UUID,
    artifact_id: UUID,
    request_id: UUID,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[ArtifactStorage, Depends(get_artifact_storage)],
    provider: Annotated[AIProvider, Depends(get_ai_provider)],
) -> dict:
    return await stage_requirement(
        session,
        principal,
        system_id,
        artifact_id,
        storage,
        request_id=request_id,
        provider=provider,
    )


@router.post(_WORKING_DRAFT + "/submit", status_code=202)
async def submit_requirement_working_draft(
    system_id: UUID,
    artifact_id: UUID,
    request: Request,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> AgentRunSubmissionResponse:
    return await queue_working_draft_review(
        session, principal, system_id, artifact_id, get_request_correlation_id(request)
    )


@router.get("/{system_id}/lifecycle")
async def read_lifecycle(
    system_id: UUID,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    """Read the latest visible artifact per stage in the working system version."""
    scope = await ConversationScopeService.load_visible(session, principal, system_id)
    return await load_lifecycle_summary(
        session,
        system_id,
        scope.version.id,
        scope.system.current_stage,
    )


class ChangeRequestCreate(StrictRequest):
    """Submit feedback against the approved revision the stakeholder reviewed."""

    id: UUID
    comment: str = Field(min_length=1, max_length=4000)


class ChangeRequestResponse(StrictResponse):
    """Return a recorded follow-up request."""

    id: UUID
    comment: str
    created_at: datetime
    draft_run_id: UUID | None = None
    draft_run_status: str | None = None


@router.get("/{system_id}/lifecycle/{kind}/versions")
async def list_review_versions(
    system_id: UUID,
    kind: str,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> list[dict]:
    """List the saved revisions and decisions for the current project version."""
    scope = await ConversationScopeService.load_visible(session, principal, system_id)
    if kind not in REVIEWED_KINDS:
        raise NotFoundError("Review history not found.")
    artifacts = list(
        await session.scalars(
            select(Artifact)
            .where(
                Artifact.system_id == system_id,
                Artifact.introduced_in_version_id == scope.version.id,
                Artifact.kind == kind,
            )
            .order_by(Artifact.artifact_revision.desc(), Artifact.id.desc())
        )
    )
    return await artifact_review_records(
        session,
        system_id,
        scope.version.id,
        artifacts,
        historical=True,
    )


@router.get("/{system_id}/change-requests")
async def list_project_change_requests(
    system_id: UUID,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> list[dict]:
    """Return saved feedback on the project's deliverables for conversation history."""
    scope = await ConversationScopeService.load_visible(session, principal, system_id)
    rows = await session.execute(
        select(ArtifactChangeRequest, Artifact)
        .join(Artifact, Artifact.id == ArtifactChangeRequest.artifact_id)
        .where(
            Artifact.system_id == system_id,
            Artifact.introduced_in_version_id == scope.version.id,
        )
        .order_by(ArtifactChangeRequest.created_at.desc(), ArtifactChangeRequest.id)
    )
    return [
        {
            **ChangeRequestResponse.model_validate(feedback).model_dump(),
            "artifact_id": artifact.id,
            "kind": artifact.kind,
            "stage_key": deliverable_stage(artifact.kind),
            "revision": artifact.artifact_revision,
        }
        for feedback, artifact in rows
    ]


async def _visible_artifact(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
) -> Artifact:
    await ConversationScopeService.load_visible(session, principal, system_id)
    artifact = await session.scalar(
        select(Artifact).where(
            Artifact.id == artifact_id, Artifact.system_id == system_id
        )
    )
    if artifact is None:
        raise NotFoundError("Reviewed artifact not found.")
    return artifact


@router.get(
    "/{system_id}/artifacts/{artifact_id}/change-requests",
    response_model=list[ChangeRequestResponse],
)
async def list_change_requests(
    system_id: UUID,
    artifact_id: UUID,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> list[ChangeRequestResponse]:
    """Read feedback for the visible artifact revision."""
    artifact = await _visible_artifact(session, principal, system_id, artifact_id)
    requests = list(
        await session.scalars(
            select(ArtifactChangeRequest)
            .where(ArtifactChangeRequest.artifact_id == artifact_id)
            .order_by(ArtifactChangeRequest.created_at.desc(), ArtifactChangeRequest.id)
        )
    )
    runs = {}
    if requests and artifact.kind == "requirement_baseline":
        rows = await session.execute(
            select(Conversation.view_key, AgentRun.id, AgentRun.status)
            .join(AgentRun, AgentRun.conversation_id == Conversation.id)
            .where(
                Conversation.system_id == system_id,
                Conversation.system_version_id == artifact.introduced_in_version_id,
                Conversation.view_key.in_(
                    [f"{REQUIREMENT_CHANGE_VIEW_PREFIX}{item.id}" for item in requests]
                ),
                AgentRun.action == "start_requirements",
            )
            .order_by(AgentRun.created_at.desc(), AgentRun.id.desc())
        )
        for view_key, run_id, status in rows:
            runs.setdefault(
                view_key, {"draft_run_id": run_id, "draft_run_status": status}
            )
    return [
        ChangeRequestResponse.model_validate(item).model_copy(
            update=runs.get(f"{REQUIREMENT_CHANGE_VIEW_PREFIX}{item.id}", {})
        )
        for item in requests
    ]


@router.post(
    "/{system_id}/artifacts/{artifact_id}/change-requests",
    response_model=ChangeRequestResponse,
    status_code=201,
)
async def request_artifact_changes(
    system_id: UUID,
    artifact_id: UUID,
    payload: ChangeRequestCreate,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
    request: Request,
) -> ChangeRequestResponse:
    """Record post-approval feedback for later review."""
    artifact = await _visible_artifact(session, principal, system_id, artifact_id)
    version_id = artifact.introduced_in_version_id
    await SystemVersionLockService.lock_exact(session, system_id, version_id)
    existing = await session.get(ArtifactChangeRequest, payload.id)
    if existing is not None:
        if (
            existing.artifact_id != artifact_id
            or existing.requested_by_id != principal.user_id
            or existing.comment != payload.comment
        ):
            raise ConflictError("This change request identifier is already in use.")
        return ChangeRequestResponse.model_validate(existing)
    if artifact.kind not in REVIEWED_KINDS or artifact.kind == "data_source_catalog":
        raise ConflictError("This artifact does not have an approval review.")
    if artifact.kind != "requirement_baseline":
        try:
            await require_approved_artifacts(session, system_id, version_id, [artifact])
        except ConflictError as error:
            raise ConflictError(
                "Complete the approval review before submitting follow-up changes."
            ) from error
    row = ArtifactChangeRequest(
        id=payload.id,
        artifact_id=artifact_id,
        requested_by_id=principal.user_id,
        comment=payload.comment,
    )
    session.add(row)
    session.add(
        AuditEvent(
            workspace_id=principal.workspace_id,
            system_id=system_id,
            user_id=principal.user_id,
            event_type="artifact.change_requested",
            subject_type="artifact",
            subject_id=artifact_id,
            correlation_id=get_request_correlation_id(request),
        )
    )
    await session.flush()
    response = ChangeRequestResponse.model_validate(row)
    await session.commit()
    return response


@router.post(
    "/{system_id}/requirements/{artifact_id}/items/{requirement_id}/revisions",
    response_model=RequirementsArtifactResponse,
    status_code=201,
)
async def revise_requirement_item(
    system_id: UUID,
    artifact_id: UUID,
    requirement_id: str,
    payload: RequirementEdit,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[ArtifactStorage, Depends(get_artifact_storage)],
    request: Request,
) -> RequirementsArtifactResponse:
    """Save a reviewer's changes as a new draft requirements baseline."""
    return await edit_requirement(
        session,
        principal,
        system_id,
        artifact_id,
        requirement_id,
        payload,
        storage,
        get_request_correlation_id(request),
    )


@router.post(
    "/{system_id}/artifacts/{artifact_id}/change-requests/{request_id}/draft",
    response_model=AgentRunSubmissionResponse,
    status_code=202,
)
async def draft_saved_requirement_change(
    system_id: UUID,
    artifact_id: UUID,
    request_id: UUID,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
    request: Request,
) -> AgentRunSubmissionResponse:
    """Start a reviewable Requirements revision from an exact saved request."""
    artifact = await _visible_artifact(session, principal, system_id, artifact_id)
    if artifact.kind != "requirement_baseline":
        raise ConflictError("Draft changes to approved requirements from Requirements.")
    try:
        return await queue_requirement_change(
            session,
            principal,
            system_id,
            artifact_id,
            request_id,
            get_request_correlation_id(request),
        )
    except BaseException:
        await session.rollback()
        raise
