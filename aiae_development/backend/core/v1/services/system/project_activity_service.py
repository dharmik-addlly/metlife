"""Human activity for project owners and workspace administrators.

Query approvals, change requests and replies for one workspace project.
"""

import re
from typing import Literal
from uuid import UUID

from sqlalchemy import ColumnElement, and_, case, func, literal, or_, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute, aliased

from model.api.v1 import Page
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.project_activity import ProjectActivityEntry, ProjectActivityMessage
from model.database.v1 import (
    Approval,
    Artifact,
    ArtifactChangeRequest,
    AuditEvent,
    Conversation,
    Message,
    System,
    User,
)
from utils.v1.enum import MessageKind, MessageSenderType, SystemStatus
from utils.v1.errors import AuthorizationError, NotFoundError
from utils.v1.project_access import project_owner_condition

ActivitySection = Literal["approvals", "conversations", "other"]


def human_message(message: type[Message] = Message) -> ColumnElement[bool]:
    """Select user-authored comments and clarification answers."""
    return and_(
        message.sender_type == MessageSenderType.USER,
        message.sender_id.is_not(None),
        message.message_kind.in_(
            [MessageKind.COMMENT, MessageKind.CLARIFICATION_ANSWER]
        ),
    )


def interaction_message() -> ColumnElement[bool]:
    """Keep people, direct replies and answered clarification questions."""
    parent = aliased(Message)
    answer = aliased(Message)
    direct_reply = (
        select(parent.id)
        .where(
            parent.id == Message.reply_to_message_id,
            parent.conversation_id == Message.conversation_id,
            human_message(parent),
        )
        .correlate(Message)
        .exists()
    )
    answered_question = (
        select(answer.id)
        .where(
            answer.reply_to_message_id == Message.id,
            answer.conversation_id == Message.conversation_id,
            human_message(answer),
            answer.message_kind == MessageKind.CLARIFICATION_ANSWER,
        )
        .correlate(Message)
        .exists()
    )
    return or_(
        human_message(),
        and_(
            Message.sender_type == MessageSenderType.AGENT,
            Message.message_kind == MessageKind.AGENT_RESPONSE,
            direct_reply,
        ),
        and_(
            Message.message_kind == MessageKind.CLARIFICATION_QUESTION,
            answered_question,
        ),
    )


RESPONSE_SEPARATOR = "\n\nResponse:\n"
REVIEW_HEADER = re.compile(
    r"(?:^|\n\n| · )(?:Question|Assumption|Unmapped field|"
    r"Clarification|Scope note|Decision) [0-9]+ · "
    r"(Requirements|Field mapping|Data flow|ER diagram|Implementation plan) "
    r"(?:version|working draft based on version) ([0-9]+)\n"
)


def structured_answer(column: InstrumentedAttribute) -> ColumnElement[bool]:
    """Match saved review replies with both a question header and a response."""
    return and_(
        column.contains(RESPONSE_SEPARATOR), column.op("~")(REVIEW_HEADER.pattern)
    )


def answer_parts(body: str) -> tuple[str, str | None, str | None, int | None]:
    """Extract the answer, question text, stage and revision from a saved reply."""
    context, separator, answer = body.partition(RESPONSE_SEPARATOR)
    headers = list(REVIEW_HEADER.finditer(context)) if separator else []
    if not headers:
        return body, None, None, None
    questions = [
        context[
            item.end() : headers[index + 1].start()
            if index + 1 < len(headers)
            else len(context)
        ].strip()
        for index, item in enumerate(headers)
    ]
    return answer.strip(), "\n\n".join(questions), headers[0][1], int(headers[0][2])


class ProjectActivityService:
    """Read project activity visible to its owner and workspace administrators."""

    @staticmethod
    async def _require_activity_access(
        session: AsyncSession, principal: CurrentPrincipal, system_id: UUID
    ) -> None:
        """Verify workspace membership and project activity access before querying."""
        project_id = await session.scalar(
            select(System.id).where(
                System.id == system_id,
                System.workspace_id == principal.workspace_id,
                System.status != SystemStatus.DELETED,
            )
        )
        if project_id is None:
            raise NotFoundError("Project not found.")
        if not principal.is_workspace_admin:
            owner_id = await session.scalar(
                select(System.id).where(
                    System.id == system_id,
                    System.workspace_id == principal.workspace_id,
                    project_owner_condition(principal),
                )
            )
            if owner_id is None:
                raise AuthorizationError(
                    "Only a workspace administrator or this project's owner "
                    "can view project activity."
                )

    @staticmethod
    async def list_activity(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        section: ActivitySection,
        *,
        limit: int,
        offset: int,
    ) -> Page[ProjectActivityEntry]:
        """Return a page of activity for the selected project and activity section."""
        await ProjectActivityService._require_activity_access(
            session, principal, system_id
        )
        if section == "approvals":
            conditions = [
                Approval.system_id == system_id,
                Approval.approver_id.is_not(None),
                Approval.decided_at.is_not(None),
                Approval.status.in_(
                    ["approved", "rejected", "changes_requested", "invalidated"]
                ),
            ]
            total = await session.scalar(
                select(func.count(Approval.id)).where(*conditions)
            )
            statement = (
                select(Approval, User.email, Artifact.kind, Artifact.artifact_revision)
                .select_from(Approval)
                .join(User, User.id == Approval.approver_id)
                .outerjoin(Artifact, Artifact.id == Approval.subject_id)
                .where(*conditions)
                .order_by(Approval.decided_at.desc(), Approval.id.desc())
                .limit(limit)
                .offset(offset)
            )
            entries = [
                ProjectActivityEntry(
                    id=row.id,
                    occurred_at=row.decided_at,
                    actor_email=email,
                    action="approval."
                    + ("approved" if row.status == "invalidated" else row.status),
                    subject=kind or row.gate_key,
                    details=row.comment,
                    status="approved" if row.status == "invalidated" else row.status,
                    stage=row.gate_key,
                    section_revision=revision,
                    is_current=row.invalidated_at is None
                    and row.superseded_by_id is None,
                )
                for row, email, kind, revision in (
                    await session.execute(statement)
                ).all()
            ]
        elif section == "other":
            question = aliased(Message)
            decision_answer = and_(
                Message.question_topic.startswith("DEC-"),
                Message.question_reason.is_not(None),
            )
            replies = (
                select(
                    Message.id.label("id"),
                    Message.created_at.label("occurred_at"),
                    User.email.label("actor_email"),
                    case(
                        (decision_answer, "decision.answered"),
                        else_="clarification.answered",
                    ).label("action"),
                    Conversation.stage_key.label("subject"),
                    Message.body.label("details"),
                    func.coalesce(question.body, Message.question_reason).label(
                        "question"
                    ),
                    Conversation.stage_key.label("stage"),
                    literal(None).label("revision"),
                    Message.conversation_id.label("conversation_id"),
                )
                .select_from(Message)
                .join(Conversation, Conversation.id == Message.conversation_id)
                .join(User, User.id == Message.sender_id)
                .outerjoin(
                    question,
                    and_(
                        question.id == Message.reply_to_message_id,
                        question.conversation_id == Message.conversation_id,
                    ),
                )
                .where(
                    Conversation.system_id == system_id,
                    human_message(),
                    or_(
                        Message.message_kind == MessageKind.CLARIFICATION_ANSWER,
                        structured_answer(Message.body),
                        decision_answer,
                    ),
                )
            )
            feedback = (
                select(
                    ArtifactChangeRequest.id,
                    ArtifactChangeRequest.created_at,
                    User.email,
                    literal("clarification.answered"),
                    Artifact.kind,
                    ArtifactChangeRequest.comment,
                    literal(None),
                    literal(None),
                    Artifact.artifact_revision,
                    literal(None),
                )
                .select_from(ArtifactChangeRequest)
                .join(Artifact, Artifact.id == ArtifactChangeRequest.artifact_id)
                .join(User, User.id == ArtifactChangeRequest.requested_by_id)
                .where(
                    Artifact.system_id == system_id,
                    structured_answer(ArtifactChangeRequest.comment),
                )
            )
            decisions = (
                select(
                    Approval.id,
                    Approval.decided_at,
                    User.email,
                    literal("clarification.answered"),
                    Artifact.kind,
                    Approval.comment,
                    literal(None),
                    Approval.gate_key,
                    Artifact.artifact_revision,
                    literal(None),
                )
                .select_from(Approval)
                .join(Artifact, Artifact.id == Approval.subject_id)
                .join(User, User.id == Approval.approver_id)
                .where(
                    Approval.system_id == system_id,
                    Approval.decided_at.is_not(None),
                    structured_answer(Approval.comment),
                )
            )
            saved_changes = (
                select(
                    AuditEvent.id,
                    AuditEvent.occurred_at,
                    User.email,
                    AuditEvent.event_type,
                    case(
                        (
                            AuditEvent.event_type == "artifact.uploaded",
                            Artifact.original_filename,
                        ),
                        else_=Artifact.kind,
                    ),
                    literal(None),
                    literal(None),
                    literal(None),
                    case(
                        (
                            Artifact.kind != "source_document",
                            Artifact.artifact_revision,
                        ),
                        else_=None,
                    ),
                    literal(None),
                )
                .select_from(AuditEvent)
                .join(User, User.id == AuditEvent.user_id)
                .join(
                    Artifact,
                    and_(
                        Artifact.id == AuditEvent.subject_id,
                        Artifact.system_id == AuditEvent.system_id,
                    ),
                )
                .where(
                    AuditEvent.system_id == system_id,
                    AuditEvent.workspace_id == principal.workspace_id,
                    or_(
                        AuditEvent.event_type == "artifact.uploaded",
                        AuditEvent.event_type.endswith(".manually_revised"),
                        AuditEvent.event_type == "requirements.working_draft_edited",
                    ),
                )
            )
            actions = union_all(replies, feedback, decisions, saved_changes).subquery()
            total = await session.scalar(select(func.count()).select_from(actions))
            rows = (
                (
                    await session.execute(
                        select(actions)
                        .order_by(actions.c.occurred_at.desc(), actions.c.id.desc())
                        .limit(limit)
                        .offset(offset)
                    )
                )
                .mappings()
                .all()
            )
            entries = []
            for row in rows:
                details, parsed_question, parsed_subject, revision = answer_parts(
                    row["details"] or ""
                )
                entries.append(
                    ProjectActivityEntry(
                        id=row["id"],
                        occurred_at=row["occurred_at"],
                        actor_email=row["actor_email"],
                        action=row["action"],
                        subject=parsed_subject or row["subject"] or "Project document",
                        details=details or None,
                        question=row["question"] or parsed_question,
                        stage=row["stage"],
                        section_revision=row["revision"] or revision,
                        conversation_id=row["conversation_id"],
                        status="recorded",
                    )
                )
        else:
            latest = aliased(Message)
            last_human_id = (
                select(Message.id)
                .where(Message.conversation_id == Conversation.id, human_message())
                .order_by(Message.sequence_no.desc())
                .limit(1)
                .correlate(Conversation)
                .scalar_subquery()
            )
            message_count = (
                select(func.count(Message.id))
                .where(
                    Message.conversation_id == Conversation.id, interaction_message()
                )
                .correlate(Conversation)
                .scalar_subquery()
            )
            chats = (
                select(
                    Conversation.id.label("id"),
                    latest.created_at.label("occurred_at"),
                    User.email.label("actor_email"),
                    func.coalesce(Conversation.view_key, Conversation.stage_key).label(
                        "subject"
                    ),
                    Conversation.stage_key.label("stage"),
                    latest.body.label("body"),
                    literal(None).label("revision"),
                    Conversation.id.label("conversation_id"),
                    message_count.label("message_count"),
                    literal("conversation").label("action"),
                )
                .select_from(Conversation)
                .join(latest, latest.id == last_human_id)
                .join(User, User.id == latest.sender_id)
                .where(Conversation.system_id == system_id)
            )
            # Item answers may be saved as feedback or decision comments.
            feedback = (
                select(
                    ArtifactChangeRequest.id,
                    ArtifactChangeRequest.created_at,
                    User.email,
                    Artifact.kind,
                    literal(None),
                    ArtifactChangeRequest.comment,
                    Artifact.artifact_revision,
                    literal(None),
                    literal(2),
                    literal("clarification.answered"),
                )
                .select_from(ArtifactChangeRequest)
                .join(Artifact, Artifact.id == ArtifactChangeRequest.artifact_id)
                .join(User, User.id == ArtifactChangeRequest.requested_by_id)
                .where(
                    Artifact.system_id == system_id,
                    structured_answer(ArtifactChangeRequest.comment),
                )
            )
            decisions = (
                select(
                    Approval.id,
                    Approval.decided_at,
                    User.email,
                    Artifact.kind,
                    Approval.gate_key,
                    Approval.comment,
                    Artifact.artifact_revision,
                    literal(None),
                    literal(2),
                    literal("clarification.answered"),
                )
                .select_from(Approval)
                .join(Artifact, Artifact.id == Approval.subject_id)
                .join(User, User.id == Approval.approver_id)
                .where(
                    Approval.system_id == system_id,
                    Approval.decided_at.is_not(None),
                    structured_answer(Approval.comment),
                )
            )
            interactions = union_all(chats, feedback, decisions).subquery()
            total = await session.scalar(select(func.count()).select_from(interactions))
            rows = (
                (
                    await session.execute(
                        select(interactions)
                        .order_by(
                            interactions.c.occurred_at.desc(), interactions.c.id.desc()
                        )
                        .limit(limit)
                        .offset(offset)
                    )
                )
                .mappings()
                .all()
            )
            entries = []
            for row in rows:
                body, question, subject, revision = answer_parts(row["body"])
                entries.append(
                    ProjectActivityEntry(
                        id=row["id"],
                        occurred_at=row["occurred_at"],
                        actor_email=row["actor_email"],
                        action=row["action"],
                        subject=row["subject"] or subject or row["stage"],
                        details=body,
                        question=question,
                        status="participated",
                        stage=row["stage"],
                        section_revision=row["revision"] or revision,
                        conversation_id=row["conversation_id"],
                        message_count=row["message_count"],
                    )
                )
        return Page(items=entries, total=total or 0, limit=limit, offset=offset)

    @staticmethod
    async def messages(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        *,
        limit: int,
        offset: int,
        answer_id: UUID | None = None,
    ) -> Page[ProjectActivityMessage]:
        """List the human conversation and replies for the selected activity."""
        await ProjectActivityService._require_activity_access(
            session, principal, system_id
        )
        conversation = await session.scalar(
            select(Conversation.id).where(
                Conversation.id == conversation_id, Conversation.system_id == system_id
            )
        )
        if conversation is None:
            raise NotFoundError("Conversation not found.")
        conditions = [Message.conversation_id == conversation_id, interaction_message()]
        if answer_id is not None:
            answer = await session.scalar(
                select(Message).where(
                    Message.id == answer_id,
                    Message.conversation_id == conversation_id,
                    human_message(),
                    or_(
                        Message.message_kind == MessageKind.CLARIFICATION_ANSWER,
                        structured_answer(Message.body),
                        and_(
                            Message.question_topic.startswith("DEC-"),
                            Message.question_reason.is_not(None),
                        ),
                    ),
                )
            )
            if answer is None:
                raise NotFoundError("Clarification answer not found.")
            conditions.append(
                or_(
                    Message.id == answer.id,
                    Message.id == answer.reply_to_message_id,
                    Message.reply_to_message_id == answer.id,
                )
            )
        total = await session.scalar(select(func.count(Message.id)).where(*conditions))
        statement = (
            select(Message, User.email)
            .outerjoin(User, User.id == Message.sender_id)
            .where(*conditions)
            .order_by(Message.sequence_no, Message.id)
            .limit(limit)
            .offset(offset)
        )
        entries = []
        for row, email in (await session.execute(statement)).all():
            body, question, _, _ = answer_parts(row.body)
            entries.append(
                ProjectActivityMessage(
                    id=row.id,
                    occurred_at=row.created_at,
                    actor_email=email,
                    sender_type=row.sender_type,
                    body=body,
                    question=question,
                    sequence_no=row.sequence_no,
                    message_kind=row.message_kind,
                )
            )
        return Page(items=entries, total=total or 0, limit=limit, offset=offset)
