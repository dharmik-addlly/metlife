"""Execute durable agent commands through the existing governed workflow.

The worker owns no AI business logic. It revalidates the submitting identity, consumes
the normal workflow event stream, persists every event, and maintains crash leases.
"""

import asyncio
import logging
from collections import OrderedDict
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager, nullcontext
from copy import copy
from datetime import datetime
from functools import partial
from uuid import UUID

from pydantic import TypeAdapter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.agent_run_config import agent_run_config
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.claim import current_claim, require_session_claim
from core.v1.services.agents.graph import AgentGraphManager
from core.v1.services.agents.jobs.build_runs import (
    is_build_execution,
    latest_build_run,
    recorded_build_revision,
)
from core.v1.services.agents.jobs.queue import AgentRunQueue
from core.v1.services.agents.jobs.worker_state import (
    AgentRunCancellationRequested,
    AgentRunLeaseLost,
    AgentRunWorkerState,
)
from core.v1.services.agents.runtime.contract_work import (
    ContractWorkers,
    contract_workers,
)
from core.v1.services.agents.runtime.contracts import AIProvider
from core.v1.services.agents.runtime.model_work import (
    PendingPreparations,
    pending_preparations,
)
from core.v1.services.agents.runtime.preparation import (
    ModelSlots,
    PrivateDrafts,
    SpareCapacity,
    compose_private,
    private_drafts,
)
from core.v1.services.agents.runtime.review_work import (
    ReviewCommand,
    ReviewWorkers,
    review_command,
    review_workers,
    revoke_on_revision,
)
from core.v1.services.agents.runtime.state import BuildRetryOrigin
from core.v1.services.agents.workflow import AgentWorkflowService
from core.v1.services.auth.auth_service import AuthService
from core.v1.services.build.container_process import check_slots, image_inspections
from core.v1.services.context.early_draft import (
    EarlyDrafts,
    compose_early,
    early_drafts,
)
from core.v1.services.system.version_lock_service import SystemVersionLockService
from core.v1.services.telemetry.observations import workflow_slots
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.agent_run import DurableAgentRequest
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.context import RetryCurrentStepAction
from model.database.v1 import AgentRun, AgentRunEvent, System
from utils.v1.connections import DatabaseManager
from utils.v1.connections.signals import PostgresSignals
from utils.v1.enum import ContextDecision
from utils.v1.errors import ConflictError
from utils.v1.section_access import require_command_editor

logger = logging.getLogger(__name__)
_REQUEST_ADAPTER = TypeAdapter(DurableAgentRequest)
_WAITING_EVENTS = {
    "waiting_for_final_tests_approval",
    "waiting_for_architecture_approval",
    "waiting_for_synthetic_data_approval",
    "waiting_for_answers",
    "waiting_for_approval",
    "waiting_for_requirements_approval",
    "waiting_for_test_case_approval",
    "waiting_for_planning_approval",
    "waiting_for_prototype_approval",
    "waiting_for_build_approval",
    "waiting_for_data_sources",
    "waiting_for_data_mapping_approval",
    "waiting_for_data_flow_approval",
    "waiting_for_data_model_approval",
    "revision_discussion",
}


class AgentRunWorker(AgentRunWorkerState):
    """Claim and execute durable runs with renewable worker ownership."""

    def __init__(
        self,
        database: DatabaseManager,
        graph: AgentGraphManager,
        provider_factory: Callable[[], AbstractAsyncContextManager[AIProvider]],
        storage: ArtifactStorage,
        *,
        worker_id: str,
        lease_seconds: int,
        poll_seconds: float,
    ) -> None:
        """Initialize a worker with process-owned infrastructure dependencies."""
        self._database = database
        self._graph = graph
        self._provider_factory = provider_factory
        self._prefix_handles: OrderedDict[str, tuple[str, datetime]] = OrderedDict()
        self._storage = storage
        self._worker_id = worker_id
        self._lease_seconds = lease_seconds
        self._poll_seconds = poll_seconds
        self._signals = PostgresSignals("aiae_agent_work")

    async def run_forever(self) -> None:
        """Keep chat responsive while unrelated project versions progress."""
        async with asyncio.TaskGroup() as lanes:
            lanes.create_task(self._signals.listen())
            lanes.create_task(self._poll_lane(chat_only=True))
            lanes.create_task(self._poll_notifications())
            capacity = gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY
            shared = ModelSlots(capacity)
            spare = SpareCapacity(shared, capacity)
            prepare_context = partial(
                compose_early,
                slots=spare,
                database=self._database,
                provider_factory=self._provider_factory,
            )
            prepare = partial(
                compose_private,
                slots=spare,
                database=self._database,
                provider_factory=self._provider_factory,
                storage=self._storage,
            )
            with (
                workflow_slots.set(shared),
                review_workers.set(
                    ReviewWorkers(lanes, spare, self._database, self._provider_factory)
                ),
                contract_workers.set(
                    ContractWorkers(
                        lanes, spare, self._database, self._provider_factory
                    )
                ),
                private_drafts.set(PrivateDrafts(lanes, prepare)),
                early_drafts.set(
                    EarlyDrafts(lanes, prepare_context, capacity, self._storage)
                ),
                check_slots.set(
                    asyncio.Semaphore(agent_run_config.AIAE_BUILD_CHECK_SLOTS)
                ),
                image_inspections.set({}),
            ):
                lanes.create_task(self._poll_lane(chat_only=False))
                for index in range(1, agent_run_config.AIAE_AGENT_WORKFLOW_LANES):
                    # Service handles are process-owned. Each claim must have
                    # its own lease identity, session and heartbeat.
                    lane = copy(self)
                    lane._worker_id = f"{self._worker_id[:120]}:{index}"
                    lanes.create_task(lane._poll_lane(chat_only=False))

    async def _poll_notifications(self) -> None:
        """Deliver committed outbox facts independently of the agent lanes."""
        from core.v1.services.notifications.service import drain

        while True:
            try:
                async with self._database.session() as session:
                    await drain(session)
                    await session.commit()
            except Exception:
                logger.exception("Notification outbox delivery failed; retrying")
            await asyncio.sleep(max(self._poll_seconds, 3))

    async def _poll_lane(self, *, chat_only: bool) -> None:
        """Process queued commands in order within one lane."""
        with self._signals.subscribe("chat" if chat_only else "workflow") as ready:
            while True:
                # Arm before scanning so a concurrent commit cannot be missed.
                ready.clear()
                try:
                    if await self.run_once(chat_only=chat_only):
                        continue
                except Exception:
                    logger.exception("Durable agent worker iteration failed.")
                    await asyncio.sleep(self._poll_seconds)
                    continue
                # Delayed retries and abandoned leases become eligible without a write.
                try:
                    await asyncio.wait_for(ready.wait(), self._poll_seconds)
                except TimeoutError:
                    continue

    async def run_once(self, *, chat_only: bool | None = None) -> bool:
        """Claim and execute at most one durable command."""
        async with self._database.session() as session:
            run = await AgentRunQueue.claim(
                session, self._worker_id, self._lease_seconds, chat_only=chat_only
            )
        if run is None:
            return False
        run_id = run.id
        sponsor = contract_workers.get()
        completed = retry = False
        # A cancelled transaction can expire the ORM object before release.
        claim = (run_id, self._worker_id, run.attempt_count)
        with current_claim.set(claim):
            try:
                await self._run_owned(run)
                completed = True
            except asyncio.CancelledError:
                # _run_owned has already drained the execution and heartbeat.
                # A crash still uses the ordinary lease expiry for recovery.
                try:
                    async with self._database.session() as session:
                        await AgentRunQueue.release(session, claim)
                except Exception:
                    logger.exception("Could not release worker lease for %s", run_id)
                raise
            except AgentRunCancellationRequested:
                await self._cancel(run_id)
            except AgentRunLeaseLost:
                logger.info("Released lost agent run lease: run_id=%s", run_id)
            except Exception as error:
                # Only a committed stage retry can retain the same preparation.
                retry = bool(await self._fail(run_id, error))
            finally:
                if sponsor:
                    await sponsor.finish_synthetic(
                        run_id, completed=completed, retry=retry
                    )
        return True

    async def _run_owned(self, run: AgentRun) -> None:
        """Stop execution immediately when its renewable ownership is lost."""
        execution = asyncio.create_task(self._execute_owned(run))
        heartbeat = asyncio.create_task(self._heartbeat(run.id))
        try:
            done, _ = await asyncio.wait(
                {execution, heartbeat}, return_when=asyncio.FIRST_COMPLETED
            )
            if execution in done:
                await execution
                return
            await heartbeat
        finally:
            for task in (execution, heartbeat):
                task.cancel()
            # Re-awaiting the failed task here overwrites its original traceback.
            await asyncio.gather(execution, heartbeat, return_exceptions=True)

    async def _execute_owned(self, run: AgentRun) -> None:
        """Resolve the claimed identity and execute its workflow."""
        async with self._database.session() as session:
            claimed = await session.scalar(
                select(AgentRun)
                .where(AgentRun.id == run.id)
                .execution_options(populate_existing=True)
            )
            self._require_live_lease(claimed)
            assert claimed is not None
            if claimed.attempt_count != run.attempt_count:
                raise AgentRunLeaseLost("Worker claim superseded before execution.")
            principal = await AuthService.resolve_worker_principal(
                session, claimed.created_by_id, claimed.system_id
            )
            provider_context = (
                nullcontext(None)
                if claimed.action in {"start_final_tests", "decide_final_tests"}
                else self._provider_factory()
            )
            async with provider_context as provider:
                session.info["agent_run_claim"] = (
                    claimed.id,
                    self._worker_id,
                    claimed.attempt_count,
                )
                try:
                    with current_claim.set(session.info["agent_run_claim"]):
                        await self.execute_claimed(
                            session, claimed, principal, provider
                        )
                finally:
                    session.info.pop("agent_run_claim", None)

    async def execute_claimed(
        self,
        session: AsyncSession,
        run: AgentRun,
        principal: CurrentPrincipal,
        provider: AIProvider | None,
    ) -> None:
        """Execute one claimed command and persist its complete public event stream."""

        # A workflow rollback expires the ORM instance before buffered events drain.
        run_id = run.id

        def bind_conversation(conversation_id: UUID) -> None:
            """Bind conversation creation to the workflow transaction."""
            if run.conversation_id not in {None, conversation_id}:
                raise RuntimeError("Agent run conversation identity changed.")
            if run.conversation_id is None:
                run.conversation_id = conversation_id

        payload = dict(run.request_payload)
        approved_plan_id = payload.pop("_approved_plan_id", None)
        approved_handoff_id = payload.pop("_approved_handoff_id", None)
        recovery_checkpoint_id = payload.pop("_recovery_checkpoint_id", None)
        recovery_origin = payload.pop("_recovery_origin", None)
        admitted_checkpoint = payload.pop("_build_retry_checkpoint_id", None)
        origin = (
            BuildRetryOrigin(admitted_checkpoint)
            if run.action == "retry_current_step" and is_build_execution(run)
            else None
        )
        request = _REQUEST_ADAPTER.validate_python(payload)
        if approved_handoff_id is not None:
            from core.v1.services.lifecycle.artifact_decision_service import (
                require_approved_handoff,
            )

            await require_approved_handoff(
                session, run, approved_handoff_id, request.action
            )
        elif approved_plan_id is None:
            await require_command_editor(session, principal, run.system_id, request)
        build_replay = run.attempt_count > 1 and is_build_execution(run)
        reclaim_handoff = (
            run.attempt_count > 1
            and (
                run.action
                in {
                    "decide_context_package",
                    "decide_requirements",
                    "start_data_design",
                }
                or (
                    run.action == "decide_data_design"
                    and (
                        request.revise_after_request
                        or request.decision is ContextDecision.APPROVE
                    )
                )
            )
            and recovery_checkpoint_id is None
        )
        reclaim_generation = (
            run.attempt_count > 1
            and recovery_checkpoint_id is None
            and not build_replay
            and not reclaim_handoff
            and (
                run.action == "submit_answers"
                or run.action.startswith(("start_", "revise_"))
            )
        )
        if (
            run.conversation_id is None
            or run.action in {"refresh_context", "retry_current_step"}
            or build_replay
            or recovery_checkpoint_id
            or reclaim_handoff
            or reclaim_generation
        ):
            working = select(System.working_version_id).where(
                System.id == run.system_id
            )
            if run.conversation_id is None:
                # New threads resolve the current version. Pin the submitted
                # version through thread creation using the normal save lock order.
                await SystemVersionLockService.lock_exact(
                    session, run.system_id, run.system_version_id
                )
                working = working.with_for_update()
            if await session.scalar(working) != run.system_version_id:
                raise ConflictError(
                    "This change belongs to an earlier project version."
                )
        if recovery_checkpoint_id:
            request = RetryCurrentStepAction(
                action="retry_current_step", conversation_id=run.conversation_id
            )
        resume_interrupted_build = False
        revision_approval_id = None
        if build_replay:
            latest_id = await session.scalar(
                latest_build_run(
                    run.system_id, run.system_version_id
                ).with_only_columns(AgentRun.id)
            )
            if latest_id != run.id:
                raise ConflictError("A newer build has superseded this request.")
            # The compound action signs first and has no build_started event.
            # Its committed audit also survives a worker lost before event delivery.
            revision_approval_id = await recorded_build_revision(session, run)
            if revision_approval_id:
                request = RetryCurrentStepAction(
                    action="retry_current_step", conversation_id=run.conversation_id
                )
                resume_interrupted_build = True
            elif origin and run.current_step in {
                "build_retry_scheduled",
                "build_resumed",
            }:
                resume_interrupted_build = True
                if not admitted_checkpoint:
                    # Older retries have no admission pointer. Only their immediate
                    # failed predecessor on the same thread can stand in for it.
                    previous = await session.scalar(
                        latest_build_run(run.system_id, run.system_version_id).where(
                            AgentRun.created_at < run.created_at,
                            AgentRun.conversation_id == run.conversation_id,
                        )
                    )
                    if previous and previous.status == "failed":
                        origin.prior_command = str(previous.correlation_id)
            # Resume the failed graph node with its original feedback and inputs.
            elif (
                run.action != "decide_build"
                and run.current_step in {"build_retry_scheduled", "build_resumed"}
                and run.conversation_id
                and await session.scalar(
                    select(AgentRunEvent.id)
                    .where(
                        AgentRunEvent.run_id == run.id,
                        AgentRunEvent.event_type.in_(
                            ("build_started", "build_revision_started")
                        ),
                    )
                    .limit(1)
                )
            ):
                request = RetryCurrentStepAction(
                    action="retry_current_step", conversation_id=run.conversation_id
                )
                resume_interrupted_build = run.current_step == "build_resumed"
        if run.conversation_id is not None and request.conversation_id is None:
            request = request.model_copy(
                update={"conversation_id": run.conversation_id}
            )
        configure_provider = None
        if run.action != "chat" and (
            bind_cache := getattr(type(provider), "bind_worker_cache", None)
        ):
            scope = repr(
                (
                    principal.tenant_id,
                    principal.workspace_id,
                    principal.user_id,
                    run.system_id,
                    run.system_version_id,
                )
            )

            def configure_provider(client: AIProvider) -> None:
                """Bind foreground and private clients to the same authorized cache."""
                bind_cache(client, self._prefix_handles, scope, storage=self._storage)

            configure_provider(provider)
        recovery_observations = ()
        if provider is not None and run.attempt_count > 1:
            # The start event is durable even if the old worker lost its lease
            # before completing the request or flushing its observation journal.
            rows = await session.scalars(
                select(AgentRunEvent.payload)
                .where(
                    AgentRunEvent.run_id == run_id,
                    AgentRunEvent.event_type == "workflow_observation",
                )
                .order_by(AgentRunEvent.sequence)
            )
            # Completion has usage. Keep the start when a worker died mid-call.
            by_id = {}
            for index, row in enumerate(rows):
                observation = row.get("observation")
                if isinstance(observation, dict):
                    by_id[observation.get("id", index)] = observation
            recovery_observations = tuple(by_id.values())
        prepared = await AgentWorkflowService.prepare_stream(
            session=session,
            principal=principal,
            system_id=run.system_id,
            payload=request,
            provider=provider,
            storage=self._storage,
            graph=self._graph,
            correlation_id=run.correlation_id,
            agent_run_id=run.id,
            conversation_resolved=bind_conversation,
            approved_plan_id=UUID(approved_plan_id) if approved_plan_id else None,
            **(
                {"revision_approval_id": revision_approval_id}
                if revision_approval_id
                else {}
            ),
            recovery_checkpoint_id=recovery_checkpoint_id,
            recovery_origin=tuple(recovery_origin)
            if recovery_origin is not None
            else None,
            recovery_observations=recovery_observations,
            **({"build_retry_origin": origin} if origin else {}),
            resume_interrupted_build=resume_interrupted_build,
            **({"reclaim_handoff": True} if reclaim_handoff else {}),
            **({"reclaim_generation": True} if reclaim_generation else {}),
        )
        waiting = False
        try:
            if origin and origin.checkpoint_id and not admitted_checkpoint:
                await require_session_claim(session, run.system_id)
                run.request_payload = {
                    **run.request_payload,
                    "_build_retry_checkpoint_id": origin.checkpoint_id,
                }
                await session.commit()
            sponsor = contract_workers.get()
            pending = PendingPreparations(
                partial(
                    sponsor.start,
                    run.system_id,
                    run.correlation_id,
                    configure_provider=configure_provider,
                )
                if sponsor
                else None,
                start_synthetic=partial(
                    sponsor.start_synthetic,
                    run.id,
                    run.system_id,
                    run.correlation_id,
                    configure_provider=configure_provider,
                )
                if sponsor and provider is not None
                else None,
            )
            with (
                pending_preparations.set(pending),
                review_command.set(
                    ReviewCommand(
                        run.system_id,
                        run.system_version_id,
                        run.correlation_id,
                        configure_provider,
                    )
                ),
            ):
                await revoke_on_revision(
                    session,
                    request.action,
                    getattr(request, "decision", None),
                    getattr(request, "artifact_id", None),
                )
                async with self._progress_scope():
                    async for event in prepared.events:
                        await self._record_event(run_id, event.name, event.data)
                        waiting = waiting or event.name in _WAITING_EVENTS
        finally:
            await prepared.aclose()
        await self._complete(run_id, waiting=waiting)
