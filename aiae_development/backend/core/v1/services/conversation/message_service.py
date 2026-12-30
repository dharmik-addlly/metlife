"""Ordered human messages and exact-version artifact links.

The service writes ordered human or agent messages and lists messages visible to the
caller. Linked artifacts must belong to the same authorized system version before the
message is committed.
"""

from collections import defaultdict
from uuid import UUID, uuid4

from sqlalchemy import String, cast, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.conversation.review_reply import (
    RESPONSE_SEPARATOR,
    is_attached_review_turn,
)
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.system.version_lock_service import SystemVersionLockService
from model.api.v1 import Page
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.conversation import (
    MessageCreateRequest,
    MessageOutput,
    MessageResponse,
)
from model.database.v1 import Artifact, AuditEvent, Execution, Message
from utils.v1.constant import (
    EVENT_CONVERSATION_MESSAGE_CREATED,
)
from utils.v1.enum import ConversationStatus, MessageKind, MessageSenderType
from utils.v1.errors import BadRequestError, ConflictError, NotFoundError
from utils.v1.section_access import is_project_conversation


class MessageService:
    """Coordinate message business operations."""

    @staticmethod
    async def create(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        request: MessageCreateRequest,
        correlation_id: UUID,
        *,
        commit: bool = True,
        revision_scope: dict | None = None,
    ) -> MessageResponse:
        """Create and persist message."""
        try:
            if len(request.artifact_ids) != len(set(request.artifact_ids)):
                raise BadRequestError("Each source artifact may be linked once.")
            scope = await ConversationScopeService.load_visible(
                session,
                principal,
                system_id,
                conversation_id=conversation_id,
            )
            conversation = scope.conversation
            assert conversation is not None
            await MessageService._validate_artifacts(
                session,
                system_id,
                conversation.system_version_id,
                request.artifact_ids,
            )

            await SystemVersionLockService.lock_exact(
                session,
                system_id,
                conversation.system_version_id,
            )
            locked_scope = await ConversationScopeService.load_visible(
                session,
                principal,
                system_id,
                conversation_id=conversation_id,
                for_update=True,
            )
            conversation = locked_scope.conversation
            assert conversation is not None
            if ConversationStatus(conversation.status) is not ConversationStatus.OPEN:
                raise ConflictError("Messages require an open conversation.")
            if is_project_conversation(conversation.view_key):
                if (
                    conversation.system_version_id
                    != locked_scope.system.working_version_id
                ):
                    raise ConflictError(
                        "Start a conversation for the current project version."
                    )
            elif locked_scope.system.current_stage != conversation.stage_key:
                raise ConflictError(
                    "Messages can be added only in the conversation's lifecycle stage."
                )
            await MessageService._validate_artifacts(
                session,
                system_id,
                conversation.system_version_id,
                request.artifact_ids,
            )
            latest_sequence = int(
                await session.scalar(
                    select(func.max(Message.sequence_no)).where(
                        Message.conversation_id == conversation.id
                    )
                )
                or 0
            )
            message = Message(
                id=uuid4(),
                conversation_id=conversation.id,
                sender_id=principal.user_id,
                reply_to_message_id=None,
                generated_by_execution_id=None,
                sender_type=MessageSenderType.USER,
                sequence_no=latest_sequence + 1,
                body=request.body,
                revision_scope=revision_scope,
                message_kind=MessageKind.COMMENT,
                question_batch_id=None,
                question_topic=None,
                question_reason=None,
                question_answer_mode=None,
                question_source_references_text=None,
                suggested_answers_text=None,
                is_required=None,
            )
            if (
                is_project_conversation(conversation.view_key)
                and RESPONSE_SEPARATOR in request.body
                and is_attached_review_turn(request.body)
            ):
                # Keep a pending legacy reply out of the saved answers.
                message.review_answer_body = ""
            session.add(message)
            if request.artifact_ids:
                linked_ids = set(
                    (
                        await session.scalars(
                            update(Artifact)
                            .where(
                                Artifact.id.in_(request.artifact_ids),
                                Artifact.origin_message_id.is_(None),
                            )
                            .values(origin_message_id=message.id)
                            .returning(Artifact.id)
                        )
                    ).all()
                )
                if linked_ids != set(request.artifact_ids):
                    raise ConflictError(
                        "A source artifact is already linked to another message."
                    )
            session.add(
                AuditEvent(
                    workspace_id=principal.workspace_id,
                    system_id=system_id,
                    user_id=principal.user_id,
                    event_type=EVENT_CONVERSATION_MESSAGE_CREATED,
                    subject_type="message",
                    subject_id=message.id,
                    correlation_id=correlation_id,
                )
            )
            await session.flush()
            response = MessageService._response(message, request.artifact_ids)
            if commit:
                await session.commit()
            return response
        except BaseException:
            await session.rollback()
            raise

    @staticmethod
    async def list_visible(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        *,
        limit: int,
        offset: int,
    ) -> Page[MessageResponse]:
        """Return the visible visible collection."""
        scope = await ConversationScopeService.load_visible(
            session,
            principal,
            system_id,
            conversation_id=conversation_id,
        )
        assert scope.conversation is not None
        total = int(
            await session.scalar(
                select(func.count(Message.id)).where(
                    Message.conversation_id == conversation_id
                )
            )
            or 0
        )
        messages = list(
            (
                await session.scalars(
                    select(Message)
                    .where(Message.conversation_id == conversation_id)
                    .order_by(Message.sequence_no, Message.id)
                    .limit(limit)
                    .offset(offset)
                )
            ).all()
        )
        artifact_rows = (
            await session.execute(
                select(Artifact.origin_message_id, Artifact.id)
                .where(Artifact.origin_message_id.in_([item.id for item in messages]))
                .order_by(Artifact.id)
            )
        ).all()
        artifact_ids: defaultdict[UUID, list[UUID]] = defaultdict(list)
        for message_id, artifact_id in artifact_rows:
            artifact_ids[message_id].append(artifact_id)
        outputs = {}
        output_messages = [
            item.id
            for item in messages
            if item.generated_by_execution_id
            and item.message_kind == MessageKind.AGENT_RESPONSE
        ]
        if output_messages:
            output_rows = await session.execute(
                select(
                    Message.id, Artifact.id, Artifact.kind, Artifact.artifact_revision
                )
                .join(Execution, Execution.id == Message.generated_by_execution_id)
                .join(Artifact, Artifact.id == Execution.output_artifact_id)
                .where(
                    Message.id.in_(output_messages),
                    Execution.checkpoint_id == cast(Message.id, String),
                    Execution.system_id == system_id,
                    Artifact.system_id == system_id,
                    Artifact.introduced_in_version_id
                    == scope.conversation.system_version_id,
                )
            )
            outputs = {
                message_id: MessageOutput(
                    artifact_id=artifact_id, kind=kind, revision=revision
                )
                for message_id, artifact_id, kind, revision in output_rows
            }
        return Page(
            items=[
                MessageService._response(
                    message, artifact_ids[message.id], outputs.get(message.id)
                )
                for message in messages
            ],
            total=total,
            limit=limit,
            offset=offset,
        )

    @staticmethod
    async def _validate_artifacts(
        session: AsyncSession,
        system_id: UUID,
        version_id: UUID,
        artifact_ids: list[UUID],
    ) -> None:
        """Validate artifacts and raise a clear error when it is invalid."""
        if not artifact_ids:
            return
        artifacts = list(
            (
                await session.scalars(
                    select(Artifact).where(
                        Artifact.id.in_(artifact_ids),
                        Artifact.system_id == system_id,
                        Artifact.introduced_in_version_id == version_id,
                    )
                )
            ).all()
        )
        if len(artifacts) != len(artifact_ids):
            raise NotFoundError("Source artifact not found.")
        if any(item.origin_message_id is not None for item in artifacts):
            raise ConflictError(
                "A source artifact is already linked to another message."
            )

    @staticmethod
    def _response(
        message: Message, artifact_ids: list[UUID], output: MessageOutput | None = None
    ) -> MessageResponse:
        """Build the API response for message."""
        return MessageResponse.model_validate(message).model_copy(
            update={"artifact_ids": artifact_ids, "output": output},
        )
