"""Find saved human responses across lifecycle stages and artifact versions

within the same project version without changing artifact approvals.
"""

from functools import partial
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from core.v1.services.agents.runtime.concurrency import run_independent
from core.v1.services.conversation.review_questions import (
    REVIEW_TITLES,
    ReviewQuestion,
    saved_questions,
)
from core.v1.services.conversation.review_reply import (
    REVIEW_BATCH,
    REVIEW_HEADER,
    has_answer,
    review_items,
)
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.lifecycle.change_requests import _visible_artifact
from core.v1.services.lifecycle.evidence_queries import (
    deliverable_stage,
    latest_artifact_objects,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import (
    Approval,
    Artifact,
    ArtifactChangeRequest,
    ArtifactObject,
    Conversation,
    Message,
)
from utils.v1.enum import ArtifactScanStatus, ArtifactStorageStatus
from utils.v1.errors import DomainError, NotFoundError


async def list_project_questions(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    storage: ArtifactStorage,
) -> dict:
    """Read questions across the latest deliverables in the visible working version."""
    from sqlalchemy.orm import aliased

    from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
    from core.v1.services.lifecycle.summary import latest_clarification_batch

    scope = await ConversationScopeService.load_visible(session, principal, system_id)
    if scope.version is None:
        raise NotFoundError("Project version not found.")
    version_id = scope.version.id
    snapshots = []
    unavailable = []
    latest_by_kind = await latest_artifact_objects(
        session, system_id, version_id, REVIEW_TITLES.keys()
    )
    for kind, title in REVIEW_TITLES.items():
        latest = latest_by_kind.get(kind)
        if latest is None:
            continue
        artifact, stored = latest
        if (
            artifact.scan_status == ArtifactScanStatus.CLEAN
            and stored.storage_status == ArtifactStorageStatus.AVAILABLE
        ):
            snapshots.append((artifact, stored, title))
        else:
            unavailable.append(title)
    answers = await load_project_review_answers(session, system_id, version_id)
    answer_ids = [UUID(item["id"]) for item in answers if "conversation_id" in item]
    if answer_ids:
        outcomes = {
            str(parent): body.partition(" saved. ")[2]
            for parent, body in await session.execute(
                select(Message.reply_to_message_id, Message.body).where(
                    Message.reply_to_message_id.in_(answer_ids),
                    Message.sender_type == "agent",
                    or_(
                        Message.body.startswith("Answer saved. "),
                        Message.body.startswith("Answers saved. "),
                    ),
                )
            )
        }
        for answer in answers:
            if answer["id"] in outcomes:
                answer["outcome"] = outcomes[answer["id"]]
    clarification = []
    batch = (
        await session.execute(latest_clarification_batch(system_id, version_id))
    ).first()
    if batch is not None:
        batch_id, conversation_id = batch
        answer = aliased(Message)
        questions = await session.scalars(
            select(Message)
            .where(
                Message.conversation_id == conversation_id,
                Message.question_batch_id == batch_id,
                Message.message_kind == "clarification_question",
                ~select(answer.id)
                .where(
                    answer.conversation_id == conversation_id,
                    answer.question_batch_id == batch_id,
                    answer.reply_to_message_id == Message.id,
                    answer.message_kind == "clarification_answer",
                )
                .exists(),
            )
            .order_by(Message.sequence_no)
        )
        clarification = [
            {
                "id": str(question.id),
                "text": question.body,
                "required": question.is_required is not False,
            }
            for question in questions
        ]
    await session.commit()

    async def load_notes(
        artifact: Artifact, stored: ArtifactObject
    ) -> tuple[ReviewQuestion, ...] | None:
        """Keep one unavailable object from suppressing the other review questions."""
        try:
            raw = await ArtifactEvidenceService.read_verified(storage, stored)
        except DomainError, OSError:
            return None
        return saved_questions(artifact.kind, artifact.artifact_revision, raw)

    results = await run_independent(
        (partial(load_notes, a, obj) for a, obj, _ in snapshots), limit=4
    )
    groups = []
    for (artifact, _, title), notes in zip(snapshots, results, strict=True):
        if notes is None:
            unavailable.append(title)
            continue
        if notes:
            groups.append(
                {
                    "artifact_id": str(artifact.id),
                    "revision": artifact.artifact_revision,
                    "kind": artifact.kind,
                    "stage": deliverable_stage(artifact.kind),
                    "title": title,
                    "notes": [
                        {"id": note.label, "label": note.label, "text": note.text}
                        for note in notes
                    ],
                }
            )
    return {
        "groups": groups,
        "answers": answers,
        "unavailable": unavailable,
        "clarification": clarification,
    }


async def list_review_answers(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
) -> list[dict]:
    """Return only persisted human responses for this project's artifact version.

    Chat already stores the selected item text and version with the user's answer.
    Reading that record also recognizes responses sent before answer-state UI was
    added. Agent replies and queued turns do not count. Reading human feedback
    and decision comments does not change the artifact's approval state.
    """
    artifact = await _visible_artifact(session, principal, system_id, artifact_id)
    if artifact.kind not in REVIEW_TITLES:
        return []
    return await load_project_review_answers(
        session, system_id, artifact.introduced_in_version_id
    )


async def load_project_review_answers(
    session: AsyncSession, system_id: UUID, version_id: UUID
) -> list[dict]:
    """Read accepted responses after the caller has established project access."""
    # A question may be repeated in another deliverable or artifact revision.
    # Read human responses across stages, within the same project version.
    prefixes = [
        f" · {title} {variant} "
        for title in (*REVIEW_TITLES.values(), "Requirements")
        for variant in ("version", "working draft based on version")
    ]

    def has_context(column: ColumnElement[str]) -> ColumnElement[bool]:
        """Match a supported stage and version marker inside a saved response."""
        return or_(*(column.contains(prefix) for prefix in prefixes))

    saved_body = func.coalesce(Message.review_answer_body, Message.body)
    messages = await session.execute(
        select(
            Message.id,
            saved_body,
            Message.created_at,
            Message.conversation_id,
            Conversation.stage_key,
        )
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(
            Conversation.system_id == system_id,
            Conversation.system_version_id == version_id,
            Message.sender_type == "user",
            has_context(saved_body),
            or_(
                saved_body.contains("\n\nResponse:\n"),
                Message.review_answer_body.startswith(REVIEW_BATCH),
            ),
        )
    )
    feedback = await session.execute(
        select(
            ArtifactChangeRequest.id,
            ArtifactChangeRequest.comment,
            ArtifactChangeRequest.created_at,
        )
        .join(Artifact, Artifact.id == ArtifactChangeRequest.artifact_id)
        .where(
            Artifact.system_id == system_id,
            Artifact.introduced_in_version_id == version_id,
            has_context(ArtifactChangeRequest.comment),
            ArtifactChangeRequest.comment.contains("\n\nResponse:\n"),
        )
    )
    decisions = await session.execute(
        select(Approval.id, Approval.comment, Approval.decided_at).where(
            Approval.system_id == system_id,
            Approval.system_version_id == version_id,
            Approval.decided_at.is_not(None),
            has_context(Approval.comment),
            Approval.comment.contains("\n\nResponse:\n"),
        )
    )
    stages_by_title = {
        title: deliverable_stage(kind) for kind, title in REVIEW_TITLES.items()
    }
    stages_by_title["Requirements"] = deliverable_stage("requirement_baseline")
    rows = []
    for row_id, recorded, created_at, conversation_id, stage_key in messages:
        for body in review_items(recorded):
            if not has_answer(body):
                continue
            header = REVIEW_HEADER.match(body)
            rows.append(
                {
                    "id": str(row_id),
                    "body": body,
                    "created_at": created_at.isoformat(),
                    "conversation_id": str(conversation_id),
                    "stage_key": stages_by_title.get(header["artifact"], stage_key)
                    if header
                    else stage_key,
                }
            )
    rows.extend(
        {"id": str(row_id), "body": body, "created_at": created_at.isoformat()}
        for row_id, body, created_at in [*feedback, *decisions]
        if has_answer(body)
    )
    return sorted(rows, key=lambda row: (row["created_at"], row["id"]), reverse=True)
