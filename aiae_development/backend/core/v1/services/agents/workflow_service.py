"""Unified application boundary for governed agent workflows and chat."""

from collections.abc import AsyncIterator, Mapping
from dataclasses import dataclass
from uuid import UUID

from langgraph.types import Interrupt
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.graph import AgentGraphManager
from core.v1.services.agents.provider_contracts import AIProvider
from core.v1.services.agents.state import (
    AgentOperation,
    AgentResultSink,
    AgentRuntimeContext,
    ContextAgentState,
    create_context_state,
)
from core.v1.services.conversation.conversation_service import ConversationService
from core.v1.services.conversation.message_service import MessageService
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.context import (
    AgentStreamRequest,
    ChatAction,
    DecideContextPackageAction,
    RetryCurrentStepAction,
    ReviseContextPackageAction,
    StartContextAction,
    SubmitAnswersAction,
)
from model.api.v1.conversation import MessageCreateRequest
from utils.v1.enum import LifecycleStage

_SAFE_UPDATE_KEYS = {
    "question_batch_id",
    "understanding_artifact_id",
    "context_package_artifact_id",
    "approval_id",
    "chat_message_id",
    "message_id",
    "error_code",
}


@dataclass(frozen=True, slots=True)
class AgentStreamEvent:
    name: str
    data: Mapping[str, object]


@dataclass(slots=True)
class PreparedAgentStream:
    conversation_id: UUID
    events: AsyncIterator[AgentStreamEvent]
    updates: AsyncIterator[dict[str, object]]

    async def aclose(self) -> None:
        close_events = getattr(self.events, "aclose", None)
        if close_events is not None:
            await close_events()
        close_updates = getattr(self.updates, "aclose", None)
        if close_updates is not None:
            await close_updates()


@dataclass(frozen=True, slots=True)
class _AgentInvocation:
    state: ContextAgentState
    runtime: AgentRuntimeContext


class AgentWorkflowService:
    """Resolve exact scope and dispatch user-facing actions to LangGraph."""

    @staticmethod
    async def prepare_stream(
        *,
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        payload: AgentStreamRequest,
        provider: AIProvider,
        storage: ArtifactStorage,
        graph: AgentGraphManager,
        correlation_id: UUID,
    ) -> PreparedAgentStream:
        conversation_created = False
        accepted_message_id: UUID | None = None
        owns_mutation = payload.conversation_id is None or isinstance(
            payload,
            ChatAction,
        )
        try:
            conversation_id, conversation_created = (
                await AgentWorkflowService._resolve_conversation(
                    session=session,
                    principal=principal,
                    system_id=system_id,
                    payload=payload,
                    correlation_id=correlation_id,
                    commit=False,
                )
            )
            if isinstance(payload, ChatAction):
                accepted = await MessageService.create(
                    session,
                    principal,
                    system_id,
                    conversation_id,
                    MessageCreateRequest(
                        body=payload.message,
                        artifact_ids=payload.artifact_ids or [],
                    ),
                    correlation_id,
                    commit=False,
                )
                accepted_message_id = accepted.id
            operation, artifact_ids = AgentWorkflowService._operation(payload)
            invocation = await AgentWorkflowService._create_invocation(
                operation=operation,
                session=session,
                principal=principal,
                system_id=system_id,
                conversation_id=conversation_id,
                provider=provider,
                storage=storage,
                correlation_id=correlation_id,
                artifact_ids=artifact_ids,
                request_message_id=accepted_message_id,
            )
            if isinstance(payload, SubmitAnswersAction):
                updates = await graph.prepare_answers_stream(
                    invocation.state,
                    payload,
                    invocation.runtime,
                )
            elif isinstance(payload, DecideContextPackageAction):
                updates = await graph.prepare_decision_stream(
                    invocation.state,
                    payload,
                    invocation.runtime,
                )
            elif isinstance(payload, RetryCurrentStepAction):
                updates = await graph.prepare_retry_stream(
                    invocation.state,
                    invocation.runtime,
                )
            else:
                updates = await graph.prepare_stream(
                    invocation.state,
                    invocation.runtime,
                )
            if conversation_created or accepted_message_id is not None:
                await session.commit()
        except BaseException:
            if owns_mutation:
                await session.rollback()
            raise
        events = AgentWorkflowService._events(
            payload.action,
            updates,
            system_id,
            conversation_id,
            conversation_created=conversation_created,
            accepted_message_id=accepted_message_id,
        )
        return PreparedAgentStream(
            conversation_id=conversation_id,
            events=events,
            updates=updates,
        )

    @staticmethod
    async def _resolve_conversation(
        *,
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        payload: AgentStreamRequest,
        correlation_id: UUID,
        commit: bool,
    ) -> tuple[UUID, bool]:
        conversation_id = payload.conversation_id
        if conversation_id is not None:
            return conversation_id, False
        stage_key = (
            payload.stage_key
            if isinstance(payload, ChatAction)
            else LifecycleStage.CONTEXT
        )
        view_key = (
            payload.view_key
            if isinstance(payload, (ChatAction, StartContextAction))
            else None
        )
        conversation = await ConversationService.create_current(
            session,
            principal,
            system_id,
            stage_key=stage_key,
            view_key=view_key,
            correlation_id=correlation_id,
            commit=commit,
        )
        return conversation.id, True

    @staticmethod
    async def _create_invocation(
        *,
        operation: AgentOperation,
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        provider: AIProvider,
        storage: ArtifactStorage,
        correlation_id: UUID,
        artifact_ids: list[UUID] | None = None,
        request_message_id: UUID | None = None,
    ) -> _AgentInvocation:
        scope = await ConversationScopeService.load_visible(
            session,
            principal,
            system_id,
            conversation_id=conversation_id,
        )
        conversation = scope.conversation
        if conversation is None:
            raise RuntimeError("Conversation scope did not include a conversation.")
        return _AgentInvocation(
            state=create_context_state(
                operation=operation,
                workspace_id=principal.workspace_id,
                system_id=system_id,
                system_version_id=conversation.system_version_id,
                conversation_id=conversation_id,
                actor_id=principal.user_id,
                correlation_id=correlation_id,
                artifact_ids=artifact_ids,
                request_message_id=request_message_id,
            ),
            runtime=AgentRuntimeContext(
                session=session,
                principal=principal,
                provider=provider,
                storage=storage,
                correlation_id=correlation_id,
                results=AgentResultSink(),
            ),
        )

    @staticmethod
    def _operation(
        payload: AgentStreamRequest,
    ) -> tuple[AgentOperation, list[UUID] | None]:
        if isinstance(payload, StartContextAction):
            return "lifecycle", payload.artifact_ids
        if isinstance(payload, ReviseContextPackageAction):
            return "revision", payload.artifact_ids
        if isinstance(payload, ChatAction):
            return "chat", payload.artifact_ids
        return "lifecycle", None

    @staticmethod
    async def _events(
        action: str,
        updates: AsyncIterator[dict[str, object]],
        system_id: UUID,
        conversation_id: UUID,
        *,
        conversation_created: bool,
        accepted_message_id: UUID | None,
    ) -> AsyncIterator[AgentStreamEvent]:
        if conversation_created:
            yield AgentStreamEvent(
                name="conversation_started",
                data=AgentWorkflowService._safe_data(
                    {},
                    system_id,
                    conversation_id,
                ),
            )
        if accepted_message_id is not None:
            yield AgentStreamEvent(
                name="message_accepted",
                data=AgentWorkflowService._safe_data(
                    {"message_id": str(accepted_message_id)},
                    system_id,
                    conversation_id,
                ),
            )
        started = {
            "start_context": "clarification_started",
            "submit_answers": "understanding_started",
            "revise_context_package": "revision_started",
        }.get(action)
        if started is not None:
            yield AgentStreamEvent(
                name=started,
                data=AgentWorkflowService._safe_data(
                    {},
                    system_id,
                    conversation_id,
                ),
            )
        async for update in updates:
            for event in AgentWorkflowService._events_for_update(
                action,
                update,
                system_id,
                conversation_id,
            ):
                yield event

    @staticmethod
    def _events_for_update(
        action: str,
        update: Mapping[str, object],
        system_id: UUID,
        conversation_id: UUID,
    ) -> list[AgentStreamEvent]:
        interrupt_event = AgentWorkflowService._interrupt_event(update)
        if interrupt_event is not None:
            return [
                AgentStreamEvent(
                    name=interrupt_event,
                    data=AgentWorkflowService._safe_data(
                        {},
                        system_id,
                        conversation_id,
                    ),
                )
            ]

        events: list[AgentStreamEvent] = []
        for node, raw_value in update.items():
            value = raw_value if isinstance(raw_value, Mapping) else {}
            phase = value.get("phase")
            names: list[str] = []
            if node == "clarification_agent":
                names.append("clarification_completed")
            elif node == "understanding_agent":
                names.append("understanding_completed")
            elif node == "context_package_agent":
                names.append("context_package_completed")
                if action == "revise_context_package":
                    names.append("revision_completed")
            elif node == "context_chat_agent":
                names.append("chat_completed")
            elif node == "decision_gate" and phase == "revision_discussion":
                names.append("revision_discussion")
            elif node == "decision_gate" and phase == "completed":
                names.append("workflow_completed")
            for name in names:
                events.append(
                    AgentStreamEvent(
                        name=name,
                        data=AgentWorkflowService._safe_data(
                            value,
                            system_id,
                            conversation_id,
                        ),
                    )
                )
        return events

    @staticmethod
    def _interrupt_event(update: Mapping[str, object]) -> str | None:
        raw_interrupts = update.get("__interrupt__")
        if not isinstance(raw_interrupts, (list, tuple)):
            return None
        for item in raw_interrupts:
            value = item.value if isinstance(item, Interrupt) else item
            if not isinstance(value, Mapping):
                continue
            if value.get("kind") == "clarification_answers":
                return "waiting_for_answers"
            if value.get("kind") == "data_owner_decision":
                return "waiting_for_approval"
        return None

    @staticmethod
    def _safe_data(
        update: Mapping[str, object],
        system_id: UUID,
        conversation_id: UUID,
    ) -> dict[str, object]:
        data: dict[str, object] = {
            "system_id": str(system_id),
            "conversation_id": str(conversation_id),
        }
        data.update({key: update[key] for key in _SAFE_UPDATE_KEYS if key in update})
        return data
