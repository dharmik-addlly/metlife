"""Governed conversation creation, reads, and status changes.

The service creates conversations against an exact working version and controls reads,
status changes and audit events. Visibility and role rules are applied before any
conversation is returned or changed.
"""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.conversation.scope_service import (
    ConversationScope,
    ConversationScopeService,
)
from core.v1.services.system import SystemService
from core.v1.services.system.version_lock_service import SystemVersionLockService
from model.api.v1 import Page
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.conversation import (
    ConversationCreateRequest,
    ConversationDetailResponse,
    ConversationResponse,
    ConversationStatusUpdateRequest,
)
from model.database.v1 import AuditEvent, Conversation
from utils.v1.constant import (
    EVENT_CONVERSATION_CREATED,
    EVENT_CONVERSATION_REOPENED,
    EVENT_CONVERSATION_RESOLVED,
    PROJECT_CONVERSATION_VIEW_KEY,
)
from utils.v1.enum import ConversationStatus, LifecycleStage, RoleKey
from utils.v1.errors import (
    AuthorizationError,
    BadRequestError,
    ConflictError,
    NotFoundError,
)
from utils.v1.section_access import is_project_conversation

_STATUS_ROLES = {
    RoleKey.BUSINESS_OWNER,
    RoleKey.DATA_OWNER,
    RoleKey.TECHNICAL_OWNER,
    RoleKey.QA_LEAD,
}


class ConversationService:
    """Coordinate conversation business operations."""

    @staticmethod
    async def create_current(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        *,
        stage_key: LifecycleStage | None,
        view_key: str | None,
        correlation_id: UUID,
        start_context: bool = False,
        reuse_project: bool = False,
        commit: bool = True,
    ) -> ConversationResponse:
        """Create a conversation against the system's current working version."""

        try:
            scope = await ConversationScopeService.load_visible(
                session,
                principal,
                system_id,
            )
            if scope.version is None:
                raise NotFoundError("The system has no working version.")
            version_id = scope.version.id
            await SystemVersionLockService.lock_exact(
                session,
                system_id,
                version_id,
            )
            locked_scope = await ConversationScopeService.load_visible(
                session,
                principal,
                system_id,
                version_id=version_id,
                for_update=True,
            )
            if locked_scope.system.working_version_id != version_id:
                raise ConflictError(
                    "The working system version changed. Please try again."
                )
            if start_context:
                # Refresh under the version and project locks before changing
                # stage. A worker has autoflush disabled until the thread is saved.
                SystemService.start_context(
                    session,
                    principal,
                    locked_scope.system,
                    locked_scope.system_roles,
                    correlation_id,
                )
            current_stage = LifecycleStage(locked_scope.system.current_stage)
            if reuse_project:
                conversation = await ConversationService.default_project(
                    session,
                    principal,
                    locked_scope,
                    correlation_id,
                    stage_key=stage_key,
                )
                if commit:
                    await session.commit()
                return conversation
            return await ConversationService._create_in_scope(
                session,
                principal,
                locked_scope,
                ConversationCreateRequest(
                    stage_key=stage_key or current_stage,
                    view_key=view_key,
                ),
                correlation_id,
                commit=commit,
            )
        except BaseException:
            await session.rollback()
            raise

    @staticmethod
    async def default_project(
        session: AsyncSession,
        principal: CurrentPrincipal,
        scope: ConversationScope,
        correlation_id: UUID,
        *,
        stage_key: LifecycleStage | None,
    ) -> ConversationResponse:
        """Reuse the default chat while the caller holds the working-version lock."""
        assert scope.version is not None
        conversation = await session.scalar(
            select(Conversation)
            .where(
                Conversation.system_id == scope.system.id,
                Conversation.system_version_id == scope.version.id,
                Conversation.view_key == PROJECT_CONVERSATION_VIEW_KEY,
                Conversation.status == ConversationStatus.OPEN,
            )
            .order_by(Conversation.created_at, Conversation.id)
            .limit(1)
        )
        if conversation is not None:
            return ConversationService._response(conversation)
        return await ConversationService._create_in_scope(
            session,
            principal,
            scope,
            ConversationCreateRequest(
                stage_key=stage_key or LifecycleStage(scope.system.current_stage),
                view_key=PROJECT_CONVERSATION_VIEW_KEY,
            ),
            correlation_id,
            commit=False,
        )

    @staticmethod
    async def create(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        version_id: UUID,
        request: ConversationCreateRequest,
        correlation_id: UUID,
        *,
        commit: bool = True,
    ) -> ConversationResponse:
        """Create and persist conversation."""
        try:
            scope = await ConversationScopeService.load_visible(
                session,
                principal,
                system_id,
                version_id=version_id,
            )
            return await ConversationService._create_in_scope(
                session, principal, scope, request, correlation_id, commit=commit
            )
        except BaseException:
            await session.rollback()
            raise

    @staticmethod
    async def _create_in_scope(
        session: AsyncSession,
        principal: CurrentPrincipal,
        scope: ConversationScope,
        request: ConversationCreateRequest,
        correlation_id: UUID,
        *,
        commit: bool,
    ) -> ConversationResponse:
        """Validate and save using the same project state as the caller."""
        assert scope.version is not None
        version_id = scope.version.id
        current_stage = LifecycleStage(scope.system.current_stage)
        project_chat = (
            is_project_conversation(request.view_key)
            and version_id == scope.system.working_version_id
        )
        if current_stage is not request.stage_key and not project_chat:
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
            scope.system.id,
            conversation.id,
            EVENT_CONVERSATION_CREATED,
            correlation_id,
        )
        response = ConversationService._response(conversation)
        if commit:
            await session.commit()
        return response

    @staticmethod
    async def list_visible(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        *,
        limit: int,
        offset: int,
        stage_key: LifecycleStage | None = None,
        status: ConversationStatus | None = None,
        version_id: UUID | None = None,
        view_key: str | None = None,
    ) -> Page[ConversationResponse]:
        """Return the visible visible collection."""
        await ConversationScopeService.load_visible(
            session,
            principal,
            system_id,
        )
        conditions = [Conversation.system_id == system_id]
        if version_id is not None:
            conditions.append(Conversation.system_version_id == version_id)
        if view_key is not None:
            conditions.append(Conversation.view_key == view_key)
        if stage_key is not None:
            conditions.append(Conversation.stage_key == stage_key)
        if status is not None:
            conditions.append(Conversation.status == status)
        total = int(
            await session.scalar(select(func.count(Conversation.id)).where(*conditions))
            or 0
        )
        conversations = list(
            (
                await session.scalars(
                    select(Conversation)
                    .where(*conditions)
                    .order_by(
                        Conversation.created_at.desc(),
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
        """Return visible."""
        scope = await ConversationScopeService.load_visible(
            session,
            principal,
            system_id,
            conversation_id=conversation_id,
        )
        assert scope.conversation is not None
        return ConversationService._response(scope.conversation)

    @staticmethod
    async def get_detail(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        *,
        message_limit: int,
        message_offset: int,
    ) -> ConversationDetailResponse:
        """Return one visible conversation with its ordered messages."""

        from core.v1.services.conversation.message_service import MessageService

        conversation = await ConversationService.get_visible(
            session,
            principal,
            system_id,
            conversation_id,
        )
        messages = await MessageService.list_visible(
            session,
            principal,
            system_id,
            conversation_id,
            limit=message_limit,
            offset=message_offset,
        )
        return ConversationDetailResponse(
            **conversation.model_dump(),
            messages=messages,
        )

    @staticmethod
    async def change_status(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        request: ConversationStatusUpdateRequest,
        correlation_id: UUID,
    ) -> ConversationResponse:
        """Serialize status changes with message and approval writes."""
        try:
            current = await ConversationScopeService.load_visible(
                session, principal, system_id, conversation_id=conversation_id
            )
            assert current.conversation is not None
            await SystemVersionLockService.lock_exact(
                session, system_id, current.conversation.system_version_id
            )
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
        """Build the API response for conversation."""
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
        """Record audit in the authoritative store."""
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
