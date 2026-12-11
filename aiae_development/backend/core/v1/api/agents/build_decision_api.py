"""Read and answer open Build decisions for the approved project inputs.

The route validates the decision key and passes the reply to the Build service.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import Field
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.auth import get_current_principal
from core.v1.services.build import project_build_decisions
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.dependencies import get_artifact_storage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.conversation import StrictRequest
from utils.v1.connections import get_db
from utils.v1.errors import BadRequestError
from utils.v1.request_context import get_request_correlation_id

router = APIRouter()
_BUILD_DECISIONS = "/{system_id}/build/decisions"

Principal = Annotated[CurrentPrincipal, Depends(get_current_principal)]
Session = Annotated[AsyncSession, Depends(get_db)]
Storage = Annotated[ArtifactStorage, Depends(get_artifact_storage)]


class BuildDecisionReply(StrictRequest):
    """Reply to the exact decision and approved inputs shown in Conversation."""

    scope_key: str = Field(pattern=r"^build-decisions-[0-9a-f]{16}$")
    decision_id: str = Field(pattern=r"^DEC-[0-9a-f]{16}$")
    answer: str = Field(min_length=1, max_length=2000)


class BuildChatReply(StrictRequest):
    """Send a natural-language reply against the displayed decision inventory."""

    scope_key: str = Field(pattern=r"^build-decisions-[0-9a-f]{16}$")
    message: str = Field(min_length=1, max_length=2000)


@router.get(_BUILD_DECISIONS)
async def read_build_decisions(
    system_id: UUID,
    principal: Principal,
    session: Session,
    storage: Storage,
) -> dict:
    """Return the current Build questions and recorded owner answers."""
    return await project_build_decisions(session, principal, system_id, storage)


@router.post(_BUILD_DECISIONS)
async def answer_build_decision(
    system_id: UUID,
    payload: BuildDecisionReply,
    request: Request,
    principal: Principal,
    session: Session,
    storage: Storage,
) -> dict:
    """Save a stakeholder answer for the decision and approved inputs shown."""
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


@router.post(_BUILD_DECISIONS + "/reply")
async def answer_build_decisions_from_chat(
    system_id: UUID,
    payload: BuildChatReply,
    request: Request,
    principal: Principal,
    session: Session,
    storage: Storage,
) -> dict:
    """Save unambiguous Build answers together, or leave ordinary chat untouched."""
    return await project_build_decisions(
        session,
        principal,
        system_id,
        storage,
        chat_reply=(
            payload.scope_key,
            payload.message.strip(),
            get_request_correlation_id(request),
        ),
    )
