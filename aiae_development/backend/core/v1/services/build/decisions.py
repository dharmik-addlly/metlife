"""Read and group open or previously answered decisions before Build begins,

keeping reviewer responses available to the execution workflow.
"""

import re
from uuid import UUID

from sqlalchemy import or_, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.jobs.build_runs import latest_build_run
from core.v1.services.agents.jobs.store import AgentRunStore
from core.v1.services.build.validation import build_decision_id, plan_decisions
from core.v1.services.conversation.conversation_service import ConversationService
from core.v1.services.conversation.message_service import MessageService
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.lifecycle.evidence_queries import approved_input
from core.v1.services.lifecycle.evidence_service import (
    ApprovedEvidence,
    ArtifactEvidenceService,
    PriorOwnerReply,
)
from core.v1.services.planning.schemas import PlanningBundle
from core.v1.services.prototype.schemas import PrototypeBundle
from core.v1.services.system.version_lock_service import SystemVersionLockService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.conversation import MessageCreateRequest
from model.database.v1 import (
    AccessAssignment,
    AgentRunEvent,
    Artifact,
    ArtifactChangeRequest,
    Conversation,
    Message,
    User,
)
from utils.v1.enum import (
    AssignmentStatus,
    LifecycleStage,
    MessageKind,
    MessageSenderType,
    RoleKey,
    UserStatus,
)
from utils.v1.errors import AuthorizationError, ConflictError, NotFoundError

_INPUT_KINDS = ("implementation_plan", "html_prototype")
_RESPONSE = "\n\nResponse:\n"
_REVIEW_HEADER = re.compile(
    r"^(?:Question|Assumption|Unmapped field|Clarification|Scope note|Decision) \d+ · "
    r"(?:Requirements|Field mapping|Data flow|ER diagram|Implementation plan) "
    r"(?:version|working draft based on version) \d+\n"
)


def decision_scope_key(*object_ids: UUID) -> str:
    """Give each exact plan and prototype revision pair its own decision thread."""
    return "build-decisions-" + build_decision_id(":".join(map(str, object_ids)))[4:]


async def build_answer_messages(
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
    messages = await build_answer_messages(
        session,
        system_id,
        evidence.system_version_id,
        decision_scope_key(*(by_kind[kind] for kind in _INPUT_KINDS)),
    )
    return tuple(
        sorted({message.question_topic: message.body for message in messages}.items())
    )


async def prior_owner_replies(
    session: AsyncSession, system_id: UUID, version_id: UUID, workspace_id: UUID
) -> tuple[PriorOwnerReply, ...]:
    """Find earlier attached replies by current owners in this exact project version."""
    owners = (
        select(AccessAssignment.user_id)
        .join(User, User.id == AccessAssignment.user_id)
        .where(
            User.status == UserStatus.ACTIVE,
            AccessAssignment.status == AssignmentStatus.ACTIVE,
            or_(
                (AccessAssignment.system_id == system_id)
                & AccessAssignment.role_key.in_(
                    (RoleKey.BUSINESS_OWNER, RoleKey.TECHNICAL_OWNER)
                ),
                (AccessAssignment.workspace_id == workspace_id)
                & (AccessAssignment.role_key == RoleKey.WORKSPACE_ADMIN),
            ),
        )
    )
    responses = union_all(
        select(Message.id, Message.body, Message.created_at)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(
            Conversation.system_id == system_id,
            Conversation.system_version_id == version_id,
            Conversation.view_key == "project-conversation",
            Conversation.stage_key != LifecycleStage.BUILD,
            Message.sender_type == MessageSenderType.USER,
            Message.message_kind == MessageKind.COMMENT,
            Message.sender_id.in_(owners),
            Message.body.contains(_RESPONSE),
        ),
        select(
            ArtifactChangeRequest.id,
            ArtifactChangeRequest.comment,
            ArtifactChangeRequest.created_at,
        )
        .join(Artifact, Artifact.id == ArtifactChangeRequest.artifact_id)
        .where(
            Artifact.system_id == system_id,
            Artifact.introduced_in_version_id == version_id,
            ArtifactChangeRequest.requested_by_id.in_(owners),
            ArtifactChangeRequest.comment.contains(_RESPONSE),
        ),
    ).subquery()
    replies = []
    for row in await session.execute(
        select(responses).order_by(responses.c.created_at, responses.c.id)
    ):
        context, _, answer = row.body.partition(_RESPONSE)
        header = _REVIEW_HEADER.match(context)
        if header and context[header.end() :].strip() and answer.strip():
            replies.append(PriorOwnerReply(row.id, context, answer.strip()))
    return tuple(replies)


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
    view_key = decision_scope_key(*(item.id for item in objects))
    run_query = latest_build_run(system_id, version_id)
    run = await session.scalar(run_query.with_for_update() if reply else run_query)
    messages = await build_answer_messages(session, system_id, version_id, view_key)
    answers = {item.question_topic: item for item in messages}
    blocker = None
    if (
        run
        and run.status == "waiting_human"
        and run.error_code == "build_decision_required"
    ):
        event = await session.scalar(
            select(AgentRunEvent)
            .where(
                AgentRunEvent.run_id == run.id,
                AgentRunEvent.event_type == "build_decision_required",
            )
            .order_by(AgentRunEvent.sequence.desc())
            .limit(1)
        )
        if event and event.payload.get("scope_key") == view_key:
            blocker = event
    pending = set(blocker.payload["decision_ids"]) if blocker else set()
    if blocker:
        previous = blocker.payload.get("previous_answer_ids", {})
        pending -= {
            key
            for key, answer in answers.items()
            if str(answer.id) != previous.get(key)
        }
    resumed = False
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
            if decision_id in pending:
                pending.remove(decision_id)
                if not pending:
                    await AgentRunStore.requeue(
                        session,
                        run,
                        "build_resumed",
                        "Answer saved. Build is queued to continue.",
                    )
                    resumed = True
            await session.commit()
    return {
        "blocking_decision_ids": sorted(pending),
        "resumed": resumed,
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
