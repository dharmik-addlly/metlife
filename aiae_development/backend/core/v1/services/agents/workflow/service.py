"""Dispatch governed agent, chat, and code requests.

The service resolves workflow scope, selects a validated preparer, owns request-level
transactions, and returns the public event-stream boundary."""

from collections.abc import AsyncIterator, Callable
from contextlib import AsyncExitStack
from dataclasses import replace
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.agent_run_config import agent_run_config
from core.v1.services.agents.claim import require_session_claim
from core.v1.services.agents.graph import AgentGraphManager
from core.v1.services.agents.runtime.budget import ProjectBudget
from core.v1.services.agents.runtime.contracts import AIProvider
from core.v1.services.agents.runtime.model_work import pending_preparations
from core.v1.services.agents.runtime.state import BuildRetryOrigin
from core.v1.services.agents.workflow.code_commands import CodeCommandPreparer
from core.v1.services.agents.workflow.code_stream import CodeStreamPreparer
from core.v1.services.agents.workflow.context import ContextInvocation
from core.v1.services.agents.workflow.conversation_lock import ConversationExecutionLock
from core.v1.services.agents.workflow.events import AgentEventFormatter
from core.v1.services.agents.workflow.progress_events import progress_event
from core.v1.services.agents.workflow.types import AgentStreamEvent as AgentStreamEvent
from core.v1.services.agents.workflow.types import PreparedAgentStream
from core.v1.services.context.refresh import prepare_refresh
from core.v1.services.conversation.message_service import MessageService
from core.v1.services.lifecycle.review_draft import RECHECK_FLOW
from core.v1.services.telemetry.observations import (
    ObservedProvider,
    WorkflowObservations,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.build import DecideBuildAction, ReviseBuildAction, StartBuildAction
from model.api.v1.context import (
    AgentStreamRequest,
    BuildCodeAction,
    ChatAction,
    CodeRunControlAction,
    DecideCodePlanAction,
    DecideCodeReviewAction,
    DecideContextPackageAction,
    RefreshContextAction,
    RetryCurrentStepAction,
    StartCodeAction,
    SubmitAnswersAction,
)
from model.api.v1.conversation import MessageCreateRequest
from model.api.v1.data_design import DecideDataDesignAction, StartDataDesignAction
from model.api.v1.delivery_stage import (
    DecideArchitectureAction,
    DecideFinalTestsAction,
    DecideSyntheticDataAction,
    StartFinalTestsAction,
)
from model.api.v1.planning import DecidePlanningAction
from model.api.v1.prototype import DecidePrototypeAction
from model.api.v1.requirements import (
    DecideRequirementsAction,
    DecideTestCasesAction,
)
from utils.v1.errors import ProviderUnavailableError


class AgentWorkflowService(
    CodeCommandPreparer, CodeStreamPreparer, ContextInvocation, AgentEventFormatter
):
    """Coordinate agent workflow business operations."""

    @classmethod
    async def prepare_stream(
        cls,
        *,
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        payload: AgentStreamRequest,
        provider: AIProvider | None,
        storage: ArtifactStorage,
        graph: AgentGraphManager,
        correlation_id: UUID,
        conversation_resolved: Callable[[UUID], None] | None = None,
        approved_plan_id: UUID | None = None,
        agent_run_id: UUID | None = None,
        recovery_checkpoint_id: str | None = None,
        recovery_origin: tuple[str, str, str] | None = None,
        recovery_observations: tuple[dict, ...] = (),
        resume_interrupted_build: bool = False,
        reclaim_handoff: bool = False,
        reclaim_generation: bool = False,
        revision_approval_id: UUID | None = None,
        build_retry_origin: BuildRetryOrigin | None = None,
    ) -> PreparedAgentStream:
        """Prepare stream for the next backend operation."""
        if isinstance(
            payload,
            (
                StartCodeAction,
                DecideCodePlanAction,
                DecideCodeReviewAction,
                CodeRunControlAction,
            ),
        ):
            return await cls._prepare_code_command(
                session=session,
                principal=principal,
                system_id=system_id,
                payload=payload,
                provider=provider,
                storage=storage,
                correlation_id=correlation_id,
            )
        if isinstance(payload, BuildCodeAction):
            if provider is None:
                raise ProviderUnavailableError("provider_not_configured")
            return await cls._prepare_code_stream(
                session=session,
                principal=principal,
                system_id=system_id,
                payload=payload,
                provider=provider,
                correlation_id=correlation_id,
            )
        if provider is None and not isinstance(
            payload, (StartFinalTestsAction, DecideFinalTestsAction)
        ):
            raise ProviderUnavailableError("provider_not_configured")
        observations = WorkflowObservations(recovery_observations)
        provider = (
            ObservedProvider(provider, observations) if provider is not None else None
        )
        conversation_created = False
        accepted_message_id: UUID | None = None
        owns_mutation = (
            payload.conversation_id is None
            or isinstance(payload, (ChatAction, RefreshContextAction))
            or isinstance(payload, (StartBuildAction, ReviseBuildAction))
            and payload.comment is not None
        )
        execution_lock: ConversationExecutionLock | None = None
        try:
            refresh = None
            if isinstance(payload, RefreshContextAction):
                refresh = await prepare_refresh(session, principal, system_id, payload)
                conversation_id = refresh.conversation_id
            else:
                conversation_id, conversation_created = await cls._resolve_conversation(
                    session=session,
                    principal=principal,
                    system_id=system_id,
                    payload=payload,
                    correlation_id=correlation_id,
                    commit=False,
                )
            if conversation_resolved is not None:
                conversation_resolved(conversation_id)
            if refresh and refresh.unchanged:
                await require_session_claim(session, system_id)
                await session.commit()

                async def unchanged() -> AsyncIterator[AgentStreamEvent]:
                    """Report a duplicate source without opening a generation run."""
                    yield AgentStreamEvent(
                        "context_refresh_unchanged",
                        {
                            "system_id": str(system_id),
                            "conversation_id": str(conversation_id),
                            "step": "source_already_covered",
                            "message": "This source is already covered by Context.",
                        },
                    )

                return PreparedAgentStream(conversation_id, unchanged(), None)
            execution_lock = ConversationExecutionLock(conversation_id)
            await execution_lock.acquire()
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
                    revision_scope=payload.selection_for(
                        payload.change_artifact_id, payload.section_kind
                    )
                    if payload.change_artifact_id
                    else None,
                )
                accepted_message_id = accepted.id
            elif (
                isinstance(payload, (StartBuildAction, ReviseBuildAction))
                and payload.comment
            ):
                accepted = await MessageService.create(
                    session,
                    principal,
                    system_id,
                    conversation_id,
                    MessageCreateRequest(body=payload.comment),
                    correlation_id,
                    commit=False,
                )
                accepted_message_id = accepted.id
            operation, artifact_ids = (
                ("context_refresh", refresh.artifact_ids)
                if refresh
                else cls._operation(payload)
            )
            invocation = await cls._create_invocation(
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
            runtime = invocation.runtime
            if agent_run_id is not None and provider is not None:
                await observations.load_timings(
                    session, system_id, UUID(invocation.state["system_version_id"])
                )
                if isinstance(payload, RetryCurrentStepAction) or (
                    isinstance(payload, DecideDataDesignAction)
                    and payload.step == "flow"
                    and payload.revise_after_request
                    and payload.comment == RECHECK_FLOW
                ):
                    observations.resume_silent_requests()
            if agent_run_config.AIAE_SMALL_BUDGET_VERSION_IDS and operation != "chat":
                version = UUID(invocation.state["system_version_id"])
                if version in agent_run_config.AIAE_SMALL_BUDGET_VERSION_IDS:
                    observations.budget = ProjectBudget(
                        system_id,
                        version,
                        version in agent_run_config.AIAE_BUDGET_EXTENSION_VERSION_IDS,
                    )
                    runtime = replace(runtime, budget=observations.budget)
            if agent_run_id is not None:
                runtime = replace(runtime, agent_run_id=agent_run_id)
            if isinstance(payload, ChatAction):
                invocation.state["review_intent"] = payload.review_intent
                invocation.state["review_section_kind"] = payload.section_kind
                invocation.state["review_artifact_id"] = (
                    str(payload.review_artifact_id)
                    if payload.review_artifact_id
                    else None
                )
            if approved_plan_id is not None and isinstance(
                payload, (StartBuildAction, RetryCurrentStepAction)
            ):
                runtime = replace(runtime, approved_plan_id=approved_plan_id)
            if refresh and isinstance(payload, RefreshContextAction):
                invocation.state["refresh_base_artifact_id"] = str(
                    refresh.base_artifact_id
                )
                invocation.state["refresh_feedback_id"] = (
                    str(payload.feedback_id) if payload.feedback_id else None
                )
                retired = payload.replaces_artifact_id or payload.removes_artifact_id
                invocation.state["refresh_replaced_source_id"] = (
                    str(retired) if retired else None
                )
                invocation.state["refresh_source_artifact_id"] = (
                    str(payload.source_artifact_id)
                    if payload.source_artifact_id is not None
                    else None
                )
            restored = (
                await graph.prepare_generation_reclaim(
                    invocation.state,
                    runtime,
                    payload if isinstance(payload, SubmitAnswersAction) else None,
                )
                if reclaim_generation and agent_run_id is not None
                else None
            )
            if restored is not None:
                updates = restored
            elif isinstance(payload, SubmitAnswersAction):
                updates = await graph.prepare_answers_stream(
                    invocation.state, payload, runtime
                )
            elif isinstance(payload, DecideContextPackageAction):
                updates = await graph.prepare_decision_stream(
                    invocation.state,
                    payload,
                    runtime,
                    **({"reclaim_approval": True} if reclaim_handoff else {}),
                )
            elif isinstance(
                payload,
                (
                    DecideRequirementsAction,
                    DecideTestCasesAction,
                    DecidePrototypeAction,
                    DecidePlanningAction,
                    DecideBuildAction,
                    DecideArchitectureAction,
                    DecideFinalTestsAction,
                    DecideSyntheticDataAction,
                ),
            ):
                updates = await graph.prepare_requirements_decision_stream(
                    invocation.state,
                    payload,
                    runtime,
                    **({"reclaim_approval": True} if reclaim_handoff else {}),
                )
            elif isinstance(payload, DecideDataDesignAction):
                updates = await graph.prepare_data_design_decision_stream(
                    invocation.state,
                    payload,
                    runtime,
                    **({"reclaim_revision": True} if reclaim_handoff else {}),
                )
            elif isinstance(payload, StartDataDesignAction):
                updates = await graph.prepare_data_sources_stream(
                    invocation.state,
                    payload,
                    runtime,
                    **({"reclaim": True} if reclaim_handoff else {}),
                )
            elif isinstance(payload, RetryCurrentStepAction):
                updates = await graph.prepare_retry_stream(
                    invocation.state,
                    runtime,
                    recovery_checkpoint_id=recovery_checkpoint_id,
                    **(
                        {"recovery_origin": recovery_origin}
                        if recovery_origin is not None
                        else {}
                    ),
                    **(
                        {"build_retry_origin": build_retry_origin}
                        if build_retry_origin
                        else {}
                    ),
                    **(
                        {"revision_approval_id": revision_approval_id}
                        if revision_approval_id
                        else {}
                    ),
                    **(
                        {"resume_interrupted_build": True}
                        if resume_interrupted_build
                        else {}
                    ),
                )
            else:
                updates = await graph.prepare_stream(invocation.state, runtime)
            # End the worker's preparation transaction before any long model
            # calls. The conversation lock still protects the workflow.
            if (
                agent_run_id is not None
                or refresh
                or conversation_created
                or accepted_message_id is not None
            ):
                if agent_run_id is not None:
                    await require_session_claim(session, system_id)
                await session.commit()
        except BaseException:
            try:
                if owns_mutation or agent_run_id is not None:
                    await session.rollback()
            finally:
                if execution_lock is not None:
                    await execution_lock.release()
            raise
        events = cls._events(
            payload.action,
            updates,
            system_id,
            conversation_id,
            conversation_created=conversation_created,
            accepted_message_id=accepted_message_id,
            resumed=restored is not None,
            checking_answers=(
                agent_run_id is not None
                and isinstance(payload, SubmitAnswersAction)
                and payload.replaces_package_id is None
            ),
        )

        async def observed_events() -> AsyncIterator[AgentStreamEvent]:
            """Persist request observations even when generation raises or is
            cancelled.
            """
            pending = pending_preparations.get() if agent_run_id is not None else None
            plan_ready = False
            try:
                async with AsyncExitStack() as cleanup:
                    close_updates = getattr(updates, "aclose", None)
                    if close_updates is not None:
                        cleanup.push_async_callback(close_updates)
                    cleanup.push_async_callback(events.aclose)
                    async for event in events:
                        if agent_run_id is None and "draft_checkpoint" in event.data:
                            event = AgentStreamEvent(
                                name=event.name,
                                data={
                                    key: value
                                    for key, value in event.data.items()
                                    if key != "draft_checkpoint"
                                },
                            )
                        if event.name in {"workflow_progress", "workflow_observation"}:
                            observations.progress(event.data)
                        if event.name == "waiting_for_planning_approval":
                            plan_ready = True
                        yield event
                if pending:
                    if plan_ready:
                        pending.release_planning()
                    await observations.drain(pending, completed=True)
                    for data in pending.events:
                        if late := progress_event(
                            {"__progress__": data}, system_id, conversation_id
                        ):
                            yield late
            except BaseException:
                if pending:
                    await observations.drain(pending, completed=False)
                # The graph can still be running a node when an event is yielded.
                # Close it before touching the transaction it shares with this stream.
                await session.rollback()
                raise
            finally:
                if observations.rows or observations.steps:
                    await observations.persist(
                        session,
                        system_id,
                        UUID(invocation.state["system_version_id"]),
                        correlation_id,
                    )

        return PreparedAgentStream(
            conversation_id=conversation_id,
            events=observed_events(),
            updates=updates,
            on_close=execution_lock.release,
        )
