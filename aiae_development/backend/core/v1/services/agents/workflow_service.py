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
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.context import (
    AgentStreamRequest,
    ContextResponseGenerateRequest,
    DecideContextPackageAction,
    RetryCurrentStepAction,
    ReviseContextPackageAction,
    StartContextAction,
    SubmitAnswersAction,
)
from model.api.v1.conversation import MessageResponse

_SAFE_UPDATE_KEYS = {
    "question_batch_id",
    "understanding_artifact_id",
    "context_package_artifact_id",
    "approval_id",
    "error_code",
}


@dataclass(frozen=True, slots=True)
class AgentStreamEvent:
    name: str
    data: Mapping[str, object]


@dataclass(slots=True)
class PreparedAgentStream:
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
        conversation_id: UUID,
        payload: AgentStreamRequest,
        provider: AIProvider,
        storage: ArtifactStorage,
        graph: AgentGraphManager,
        correlation_id: UUID,
    ) -> PreparedAgentStream:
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
        events = AgentWorkflowService._events(
            payload.action,
            updates,
            system_id,
            conversation_id,
        )
        return PreparedAgentStream(events=events, updates=updates)

    @staticmethod
    async def chat(
        *,
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        payload: ContextResponseGenerateRequest,
        provider: AIProvider,
        storage: ArtifactStorage,
        graph: AgentGraphManager,
        correlation_id: UUID,
    ) -> MessageResponse:
        invocation = await AgentWorkflowService._create_invocation(
            operation="chat",
            session=session,
            principal=principal,
            system_id=system_id,
            conversation_id=conversation_id,
            provider=provider,
            storage=storage,
            correlation_id=correlation_id,
            artifact_ids=payload.artifact_ids,
        )
        run = await graph.invoke(invocation.state, invocation.runtime)
        return run.results.require("chat", MessageResponse)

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
        return "lifecycle", None

    @staticmethod
    async def _events(
        action: str,
        updates: AsyncIterator[dict[str, object]],
        system_id: UUID,
        conversation_id: UUID,
    ) -> AsyncIterator[AgentStreamEvent]:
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
