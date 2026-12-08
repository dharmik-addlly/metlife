"""Record owner replies to open decisions for an exact approved plan and prototype.

Keep answers bound to the exact input revisions so they cannot silently carry over to
an unrelated Build.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.build.validation import build_decision_id, plan_decisions
from core.v1.services.conversation.conversation_service import ConversationService
from core.v1.services.conversation.message_service import MessageService
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.lifecycle.evidence_queries import approved_input
from core.v1.services.lifecycle.evidence_service import (
    ApprovedEvidence,
    ArtifactEvidenceService,
)
from core.v1.services.planning.schemas import PlanningBundle
from core.v1.services.prototype.schemas import PrototypeBundle
from core.v1.services.system.version_lock_service import SystemVersionLockService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.conversation import MessageCreateRequest
from model.database.v1 import Conversation, Message
from utils.v1.enum import LifecycleStage, MessageKind, MessageSenderType, RoleKey
from utils.v1.errors import AuthorizationError, ConflictError, NotFoundError

_INPUT_KINDS = ("implementation_plan", "html_prototype")


def _view_key(object_ids: tuple[UUID, ...]) -> str:
    """Give each exact plan and prototype revision pair its own decision thread."""
    return "build-decisions-" + build_decision_id(":".join(map(str, object_ids)))[4:]


async def _answer_messages(
    session: AsyncSession, system_id: UUID, version_id: UUID, view_key: str
) -> list[Message]:
    """Load owner replies for the matching Build decision thread in order."""
    return list(
        await session.scalars(
            select(Message)
            .join(Conversation, Conversation.id == Message.conversation_id)
            .where(
                Conversation.system_id == system_id,
                Conversation.system_version_id == version_id,
                Conversation.stage_key == LifecycleStage.BUILD,
                Conversation.view_key == view_key,
                Message.sender_type == MessageSenderType.USER,
                Message.message_kind == MessageKind.COMMENT,
                Message.question_topic.is_not(None),
            )
            .order_by(Message.created_at, Message.sequence_no, Message.id)
        )
    )


async def build_decision_answers(
    session: AsyncSession, system_id: UUID, evidence: ApprovedEvidence
) -> tuple[tuple[str, str], ...]:
    """Load a snapshot of the latest replies for this Build's approved inputs."""
    by_kind = {row.source.category: row.object_id for row in evidence.additional}
    messages = await _answer_messages(
        session,
        system_id,
        evidence.system_version_id,
        _view_key(tuple(by_kind[kind] for kind in _INPUT_KINDS)),
    )
    return tuple(
        sorted({message.question_topic: message.body for message in messages}.items())
    )


async def project_build_decisions(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    storage: ArtifactStorage,
    *,
    reply: tuple[str, str, str, UUID] | None = None,
) -> dict:
    """Read the questions, or append an authorized reply to their Build conversation."""
    scope = await ConversationScopeService.load_visible(session, principal, system_id)
    if scope.version is None:
        raise NotFoundError("Project version not found.")
    version_id = scope.version.id
    if reply:
        await SystemVersionLockService.lock_exact(session, system_id, version_id)
        scope = await ConversationScopeService.load_visible(
            session, principal, system_id, version_id=version_id, for_update=True
        )
        if scope.system.working_version_id != version_id:
            raise ConflictError("The project version changed. Reopen the question.")
    can_answer = scope.system.current_stage == LifecycleStage.BUILD and (
        principal.is_workspace_admin
        or bool(scope.system_roles & {RoleKey.BUSINESS_OWNER, RoleKey.TECHNICAL_OWNER})
    )
    if reply and not can_answer:
        raise AuthorizationError(
            "A project owner can answer open decisions during Build."
        )
    objects = [
        (await approved_input(session, system_id, version_id, kind))[1]
        for kind in _INPUT_KINDS
    ]
    plan_bytes, prototype_bytes = [
        await ArtifactEvidenceService.read_verified(storage, item) for item in objects
    ]
    notes = plan_decisions(
        PlanningBundle.model_validate_json(plan_bytes),
        PrototypeBundle.model_validate_json(prototype_bytes),
    )
    questions = {build_decision_id(note): note for note in sorted(notes)}
    view_key = _view_key(tuple(item.id for item in objects))
    messages = await _answer_messages(session, system_id, version_id, view_key)
    answers = {item.question_topic: item for item in messages}
    if reply:
        seen_key, decision_id, body, correlation_id = reply
        if seen_key != view_key or decision_id not in questions:
            raise ConflictError(
                "The approved plan or question changed. Reopen the question."
            )
        latest = answers.get(decision_id)
        if latest is None or latest.body != body:
            conversation_id = (
                messages[-1].conversation_id
                if messages
                else (
                    await ConversationService.create_current(
                        session,
                        principal,
                        system_id,
                        stage_key=LifecycleStage.BUILD,
                        view_key=view_key,
                        correlation_id=correlation_id,
                        commit=False,
                    )
                ).id
            )
            message = await MessageService.create(
                session,
                principal,
                system_id,
                conversation_id,
                MessageCreateRequest(body=body),
                correlation_id,
                commit=False,
            )
            saved = await session.get(Message, message.id)
            assert saved is not None
            saved.question_topic = decision_id
            saved.question_reason = questions[decision_id]
            answers[decision_id] = saved
            await session.commit()
    return {
        "scope_key": view_key,
        "can_answer": can_answer,
        "decisions": [
            {
                "id": key,
                "question": question,
                "answer": answers[key].body if key in answers else None,
            }
            for key, question in questions.items()
        ],
    }
