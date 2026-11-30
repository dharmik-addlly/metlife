"""Unified application boundary for governed agent workflows and chat.

This module resolves or creates the correct conversation and builds the initial Context
graph state. It loads exact-version scope, supplies request-scoped dependencies and
keeps those dependencies out of checkpoints.
"""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.runtime.contracts import AIProvider
from core.v1.services.agents.runtime.state import (
    AgentOperation,
    AgentResultSink,
    AgentRuntimeContext,
    create_context_state,
)
from core.v1.services.agents.workflow.types import (
    _AgentInvocation,
)
from core.v1.services.conversation.conversation_service import ConversationService
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.system import SystemService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.build import ReviseBuildAction, StartBuildAction
from model.api.v1.context import (
    AgentStreamRequest,
    ChatAction,
    ReviseContextPackageAction,
    StartContextAction,
)
from model.api.v1.data_design import (
    ReviseDataDesignAction,
    StartDataDesignAction,
)
from model.api.v1.delivery_stage import (
    ReviseArchitectureAction,
    ReviseSyntheticDataAction,
    ReviseUnderstandingAction,
    StartArchitectureAction,
    StartFinalTestsAction,
    StartSyntheticDataAction,
)
from model.api.v1.planning import RevisePlanningAction, StartPlanningAction
from model.api.v1.prototype import RevisePrototypeAction, StartPrototypeAction
from model.api.v1.requirements import (
    ReviseRequirementsAction,
    ReviseTestCasesAction,
    StartRequirementsAction,
    StartTestCasesAction,
)
from utils.v1.enum import LifecycleStage


class ContextInvocation:
    """Define the data and behavior for context invocation."""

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
        """Resolve conversation to the exact value required by the caller."""
        conversation_id = payload.conversation_id
        if conversation_id is not None:
            return conversation_id, False
        if isinstance(payload, StartContextAction):
            await SystemService.start_context(
                session,
                principal,
                system_id,
                correlation_id,
            )
        if isinstance(payload, ChatAction):
            stage_key = payload.stage_key
        elif isinstance(payload, StartTestCasesAction):
            stage_key = LifecycleStage.TEST_CASES
        elif isinstance(payload, StartRequirementsAction):
            stage_key = LifecycleStage.REQUIREMENTS
        elif isinstance(payload, StartDataDesignAction):
            stage_key = LifecycleStage.DATA_DESIGN
        elif isinstance(payload, StartBuildAction):
            stage_key = LifecycleStage.BUILD
        elif isinstance(payload, StartPlanningAction):
            stage_key = LifecycleStage.PLANNING
        elif isinstance(payload, StartFinalTestsAction):
            stage_key = LifecycleStage.TEST
        elif isinstance(payload, StartArchitectureAction):
            stage_key = LifecycleStage.SOLUTION_DESIGN
        elif isinstance(payload, StartSyntheticDataAction):
            stage_key = LifecycleStage.SYNTHETIC_DATA
        elif isinstance(payload, StartPrototypeAction):
            stage_key = LifecycleStage.INTERACTIVE_PROTOTYPE
        else:
            stage_key = LifecycleStage.CONTEXT
        view_key = (
            payload.view_key
            if isinstance(
                payload,
                (
                    ChatAction,
                    StartContextAction,
                    StartRequirementsAction,
                    StartTestCasesAction,
                    StartDataDesignAction,
                    StartPrototypeAction,
                    StartArchitectureAction,
                    StartFinalTestsAction,
                    StartSyntheticDataAction,
                    StartPlanningAction,
                    StartBuildAction,
                ),
            )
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
        provider: AIProvider | None,
        storage: ArtifactStorage,
        correlation_id: UUID,
        artifact_ids: list[UUID] | None = None,
        request_message_id: UUID | None = None,
    ) -> _AgentInvocation:
        """Create invocation and return the resulting value."""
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
        """Build the requested workflow operation for context invocation."""
        if isinstance(payload, StartContextAction):
            return "lifecycle", payload.artifact_ids
        if isinstance(payload, ReviseContextPackageAction):
            return "revision", payload.artifact_ids
        if isinstance(payload, StartTestCasesAction):
            return "test_cases", None
        if isinstance(payload, StartRequirementsAction):
            return "requirements", None
        if isinstance(payload, StartBuildAction):
            return "build", None
        if isinstance(payload, ReviseBuildAction):
            return "build_revision", None
        if isinstance(payload, StartPlanningAction):
            return "planning", None
        if isinstance(payload, RevisePlanningAction):
            return "planning_revision", None
        if isinstance(payload, StartFinalTestsAction):
            return "final_tests", None
        if isinstance(payload, ReviseUnderstandingAction):
            return "understanding_revision", None
        for cls, operation in (
            (StartArchitectureAction, "architecture"),
            (ReviseArchitectureAction, "architecture_revision"),
            (StartSyntheticDataAction, "synthetic_data"),
            (ReviseSyntheticDataAction, "synthetic_data_revision"),
        ):
            if isinstance(payload, cls):
                return operation, None
        if isinstance(payload, StartPrototypeAction):
            return "prototype", None
        if isinstance(payload, RevisePrototypeAction):
            return "prototype_revision", None
        if isinstance(payload, ReviseRequirementsAction):
            return "requirements_revision", None
        if isinstance(payload, ReviseTestCasesAction):
            return "test_cases_revision", None
        if isinstance(payload, StartDataDesignAction):
            return "data_sources", None
        if isinstance(payload, ReviseDataDesignAction):
            return f"data_{payload.step.value}_revision", None
        if isinstance(payload, ChatAction):
            return "chat", payload.artifact_ids
        return "lifecycle", None
