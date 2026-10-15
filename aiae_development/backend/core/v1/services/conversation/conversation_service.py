"""Governed conversation creation, reads, and status changes."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.conversation.scope_service import ConversationScopeService
from model.api.v1 import Page
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.conversation import (
    ConversationCreateRequest,
    ConversationResponse,
    ConversationStatusUpdateRequest,
)
from model.database.v1 import AuditEvent, Conversation
from utils.v1.constant import (
    EVENT_CONVERSATION_CREATED,
    EVENT_CONVERSATION_REOPENED,
    EVENT_CONVERSATION_RESOLVED,
)
from utils.v1.enum import ConversationStatus, LifecycleStage, RoleKey
from utils.v1.errors import AuthorizationError, BadRequestError, ConflictError

_STATUS_ROLES = {
    RoleKey.BUSINESS_OWNER,
    RoleKey.DATA_OWNER,
    RoleKey.TECHNICAL_OWNER,
}


class ConversationService:
    @staticmethod
    async def create(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        version_id: UUID,
        request: ConversationCreateRequest,
        correlation_id: UUID,
    ) -> ConversationResponse:
        try:
            scope = await ConversationScopeService.load_visible(
                session,
                principal,
                system_id,
                version_id=version_id,
            )
            if LifecycleStage(scope.system.current_stage) is not request.stage_key:
                raise BadRequestError(
                    "A conversation must belong to the system's current stage."
                )
            conversation = Conversation(
                system_id=scope.system.id,
                system_version_id=version_id,
                created_by_id=principal.user_id,
                stage_key=request.stage_key,
                view_key=request.view_key,
                status=ConversationStatus.OPEN,
                resolution_summary=None,
                resolved_at=None,
            )
            session.add(conversation)
            await session.flush()
            ConversationService._add_audit(
                session,
                principal,
                system_id,
                conversation.id,
                EVENT_CONVERSATION_CREATED,
                correlation_id,
            )
            response = ConversationService._response(conversation)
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
        version_id: UUID,
        *,
        limit: int,
        offset: int,
    ) -> Page[ConversationResponse]:
        await ConversationScopeService.load_visible(
            session,
            principal,
            system_id,
            version_id=version_id,
        )
        conditions = (
            Conversation.system_id == system_id,
            Conversation.system_version_id == version_id,
        )
        total = int(
            await session.scalar(
                select(func.count(Conversation.id)).where(*conditions)
            )
            or 0
        )
        created_at = (
            select(AuditEvent.occurred_at)
            .where(
                AuditEvent.subject_id == Conversation.id,
                AuditEvent.event_type == EVENT_CONVERSATION_CREATED,
            )
            .order_by(AuditEvent.occurred_at.desc())
            .limit(1)
            .correlate(Conversation)
            .scalar_subquery()
        )
        conversations = list(
            (
                await session.scalars(
                    select(Conversation)
                    .where(*conditions)
                    .order_by(
                        created_at.desc().nullslast(),
                        Conversation.id.desc(),
                    )
                    .limit(limit)
                    .offset(offset)
                )
            ).all()
        )
        return Page(
            items=[ConversationService._response(item) for item in conversations],
            total=total,
            limit=limit,
            offset=offset,
        )

    @staticmethod
    async def get_visible(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
    ) -> ConversationResponse:
        scope = await ConversationScopeService.load_visible(
            session,
            principal,
            system_id,
            conversation_id=conversation_id,
        )
        assert scope.conversation is not None
        return ConversationService._response(scope.conversation)

    @staticmethod
    async def change_status(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        request: ConversationStatusUpdateRequest,
        correlation_id: UUID,
    ) -> ConversationResponse:
        try:
            scope = await ConversationScopeService.load_visible(
                session,
                principal,
                system_id,
                conversation_id=conversation_id,
                for_update=True,
            )
            conversation = scope.conversation
            assert conversation is not None
            if not principal.is_workspace_admin and not (
                scope.system_roles & _STATUS_ROLES
            ):
                raise AuthorizationError(
                    "Business, data, or technical owner access is required."
                )
            if scope.system.current_stage != conversation.stage_key:
                raise ConflictError(
                    "Conversation status can change only in its lifecycle stage."
                )
            current_status = ConversationStatus(conversation.status)
            if current_status is request.status:
                raise BadRequestError(
                    "The requested conversation status transition is not allowed."
                )

            if request.status is ConversationStatus.RESOLVED:
                conversation.status = ConversationStatus.RESOLVED
                conversation.resolution_summary = request.resolution_summary
                conversation.resolved_at = datetime.now(UTC)
                event_type = EVENT_CONVERSATION_RESOLVED
            else:
                conversation.status = ConversationStatus.OPEN
                conversation.resolution_summary = None
                conversation.resolved_at = None
                event_type = EVENT_CONVERSATION_REOPENED
            ConversationService._add_audit(
                session,
                principal,
                system_id,
                conversation.id,
                event_type,
                correlation_id,
            )
            response = ConversationService._response(conversation)
            await session.commit()
            return response
        except BaseException:
            await session.rollback()
            raise

    @staticmethod
    def _response(conversation: Conversation) -> ConversationResponse:
        return ConversationResponse.model_validate(conversation)

    @staticmethod
    def _add_audit(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        subject_id: UUID,
        event_type: str,
        correlation_id: UUID,
    ) -> None:
        session.add(
            AuditEvent(
                workspace_id=principal.workspace_id,
                system_id=system_id,
                user_id=principal.user_id,
                event_type=event_type,
                subject_type="conversation",
                subject_id=subject_id,
                correlation_id=correlation_id,
            )
        )
