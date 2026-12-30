"""Edit requirements and test cases through their governed review services.

These routes keep working drafts separate from approved artifact revisions.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.integrations.gemini.dependency import get_ai_provider
from core.v1.services.agents.runtime.contracts import AIProvider
from core.v1.services.auth import get_current_principal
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
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.dependencies import get_artifact_storage
from model.api.v1.agent_run import AgentRunSubmissionResponse
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.requirements import (
    RequirementsArtifactResponse,
    RequirementTitlesResponse,
    SubmitWorkingDraft,
)
from utils.v1.connections import get_db
from utils.v1.request_context import get_request_correlation_id

router = APIRouter()
_TEST_CASE_ITEM = "/{system_id}/test-cases/{artifact_id}/items/{case_id}"
_WORKING_DRAFT = "/{system_id}/requirements/{artifact_id}/working-draft"

Principal = Annotated[CurrentPrincipal, Depends(get_current_principal)]
Session = Annotated[AsyncSession, Depends(get_db)]
Storage = Annotated[ArtifactStorage, Depends(get_artifact_storage)]


@router.put(
    _TEST_CASE_ITEM, response_model=RequirementsArtifactResponse, status_code=201
)
async def edit_test_case(
    system_id: UUID,
    artifact_id: UUID,
    case_id: str,
    payload: TestCaseEdit,
    request: Request,
    principal: Principal,
    session: Session,
    storage: Storage,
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
    principal: Principal,
    session: Session,
    storage: Storage,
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


class WorkingRequirementEdit(RequirementEdit):
    """An edit and the staged item revision the reviewer saw."""

    draft_change_id: UUID | None = None


@router.get(_WORKING_DRAFT)
async def read_requirement_working_draft(
    system_id: UUID,
    artifact_id: UUID,
    principal: Principal,
    session: Session,
    storage: Storage,
) -> dict:
    """Return the staged edits and feedback for a requirements baseline."""
    return await read_working_draft(session, principal, system_id, artifact_id, storage)


@router.put(_WORKING_DRAFT + "/items/{requirement_id}")
async def stage_requirement_edit(
    system_id: UUID,
    artifact_id: UUID,
    requirement_id: str,
    payload: WorkingRequirementEdit,
    principal: Principal,
    session: Session,
    storage: Storage,
) -> dict:
    """Save an edit in the working draft without changing the baseline."""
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
    principal: Principal,
    session: Session,
    storage: Storage,
    provider: Annotated[AIProvider, Depends(get_ai_provider)],
) -> dict:
    """Apply saved stakeholder feedback to the requirements working draft."""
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
    principal: Principal,
    session: Session,
    payload: SubmitWorkingDraft | None = None,
) -> AgentRunSubmissionResponse | RequirementTitlesResponse:
    """Queue review of the current requirements working draft."""
    return await queue_working_draft_review(
        session,
        principal,
        system_id,
        artifact_id,
        get_request_correlation_id(request),
        expected_changes=set(payload.change_ids) if payload else None,
    )


@router.post(
    "/{system_id}/requirements/{artifact_id}/items/{requirement_id}/revisions",
    response_model=RequirementsArtifactResponse | RequirementTitlesResponse,
    status_code=201,
)
async def revise_requirement_item(
    system_id: UUID,
    artifact_id: UUID,
    requirement_id: str,
    payload: RequirementEdit,
    principal: Principal,
    session: Session,
    storage: Storage,
    request: Request,
) -> RequirementsArtifactResponse | RequirementTitlesResponse:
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
