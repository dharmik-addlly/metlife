"""Own speculative Build verification independently of the Planning command.

The worker supplies a private provider, shared capacity and a project-scoped
journal so an admitted review can finish after the durable Plan gate opens.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from contextvars import Context, ContextVar
from dataclasses import dataclass, field
from uuid import UUID

from core.v1.services.agents.runtime.contracts import AIProvider
from core.v1.services.agents.runtime.model_work import (
    PendingPreparations,
    pending_preparations,
    preparation_scope,
)
from core.v1.services.agents.runtime.preparation import SpareCapacity
from core.v1.services.agents.runtime.review_work import (
    ReviewCommand,
    synthetic_preparation_lock,
)
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence
from core.v1.services.telemetry.observations import (
    ObservedProvider,
    WorkflowObservations,
    workflow_slots,
)
from utils.v1.connections import DatabaseManager

logger = logging.getLogger(__name__)


@dataclass
class _SyntheticPreparation:
    """Track one exact, unpublished fixture draft across retrying worker claims."""

    identity: tuple
    task: asyncio.Task
    admission: PendingPreparations
    expiry: asyncio.TimerHandle | None = None


@dataclass
class ContractWorkers:
    """Keep private model clients and journals alive across foreground claims."""

    group: asyncio.TaskGroup
    slots: SpareCapacity
    database: DatabaseManager
    provider_factory: Callable[[], AbstractAsyncContextManager[AIProvider]]
    synthetic: dict[UUID, _SyntheticPreparation] = field(default_factory=dict)

    async def start_synthetic(
        self,
        run_id: UUID,
        system_id: UUID,
        correlation_id: UUID,
        identity: tuple,
        version_id: UUID,
        compose: Callable[[AIProvider], Awaitable[object]],
        *,
        capacity: int,
        configure_provider: Callable[[AIProvider], None] | None = None,
    ) -> asyncio.Task | None:
        """Join matching inputs or stop superseded work before a new draft."""
        previous = self.synthetic.get(run_id)
        if previous:
            if previous.expiry:
                previous.expiry.cancel()
                previous.expiry = None
            if (
                previous.identity == identity
                and not previous.task.cancelled()
                and (not previous.task.done() or previous.task.result() is not None)
            ):
                return previous.task
            await self.finish_synthetic(run_id, completed=False, retry=False)
        if not self.slots.available():
            return None
        admission = PendingPreparations()
        task = self.group.create_task(
            self._prepare_synthetic(
                run_id,
                system_id,
                version_id,
                correlation_id,
                compose,
                admission,
                configure_provider,
                capacity,
            ),
            name="prepare_synthetic_data",
            context=Context(),
        )
        self.synthetic[run_id] = _SyntheticPreparation(identity, task, admission)
        return task

    async def finish_synthetic(
        self, run_id: UUID, *, completed: bool, retry: bool
    ) -> None:
        """Retain only admitted work on success or a bounded automatic retry."""
        job = self.synthetic.get(run_id)
        if not job:
            return
        if job.expiry:
            job.expiry.cancel()
        if not retry and (not completed or job.task.done()):
            self.synthetic.pop(run_id)
            job.task.cancel()
            await asyncio.gather(job.task, return_exceptions=True)
            return
        if completed:
            # Stop new dispatches once the prototype has left the active gate.
            job.admission.tasks[job.task.get_name()] = job.task

        def expire() -> None:
            """Release a detached claim if no matching retry returns to this worker."""
            if self.synthetic.get(run_id) is job:
                self.synthetic.pop(run_id)
                job.task.cancel()

        job.expiry = asyncio.get_running_loop().call_later(
            job.admission.grace_seconds, expire, context=Context()
        )

    async def _prepare_synthetic(
        self,
        run_id: UUID,
        system_id: UUID,
        version_id: UUID,
        correlation_id: UUID,
        compose: Callable[[AIProvider], Awaitable[object]],
        admission: PendingPreparations,
        configure_provider: Callable[[AIProvider], None] | None,
        capacity: int,
    ) -> object | None:
        """Use an isolated provider and journal so a failed claim can close safely."""
        journal = WorkflowObservations()
        try:
            # A durable retry can move to another process while this process
            # retains the original draft. Only the background task waits, before
            # opening its model client or claiming any provider capacity.
            command = ReviewCommand(system_id, version_id, correlation_id)
            async with (
                synthetic_preparation_lock(command, run_id),
                self.provider_factory() as provider,
            ):
                limit = getattr(provider, "concurrency_limit", None)
                if isinstance(limit, int):
                    if limit < 2:
                        return None
                    capacity = min(capacity, limit - 1)
                if configure_provider:
                    configure_provider(provider)
                with (
                    workflow_slots.set(self.slots),
                    preparation_scope.set("prepare_synthetic_data"),
                    pending_preparations.set(admission),
                ):
                    return await compose(
                        ObservedProvider(provider, journal, capacity=capacity)
                    )
        except Exception as error:
            diagnostic = getattr(error, "fixture_diagnostic", None) or {}
            logger.log(
                logging.WARNING if isinstance(error, TimeoutError) else logging.INFO,
                "Synthetic preparation deferred: run_id=%s error_type=%s "
                "error_code=%s phase=%s attempt=%s",
                run_id,
                type(error).__name__,
                getattr(error, "error_code", None),
                diagnostic.get("phase"),
                diagnostic.get("attempt"),
            )
            return None
        finally:
            if journal.rows:
                for row in journal.rows:
                    row["execution_stage"] = "interactive_prototype"
                try:
                    async with self.database.session() as session:
                        await journal.persist(
                            session, system_id, version_id, correlation_id
                        )
                except Exception:
                    logger.exception("Could not persist synthetic observations")

    def start(
        self,
        system_id: UUID,
        correlation_id: UUID,
        evidence: ApprovedEvidence,
        admission: PendingPreparations,
        *,
        configure_provider: Callable[[AIProvider], None] | None = None,
    ) -> asyncio.Task:
        """Keep the graph writer, request session and lease out of private work."""
        return self.group.create_task(
            self._prepare(
                system_id, correlation_id, evidence, admission, configure_provider
            ),
            name="prepare_build_contract",
            context=Context(),
        )

    async def _prepare(
        self,
        system_id: UUID,
        correlation_id: UUID,
        evidence: ApprovedEvidence,
        admission: PendingPreparations,
        configure_provider: Callable[[AIProvider], None] | None,
    ) -> None:
        """Prepare the pinned verification contract using admitted spare capacity."""
        journal = WorkflowObservations()
        prepared = False
        try:
            from core.v1.services.build import prepare_build_contract
            from core.v1.services.build.structured_generation import BuildProvider

            async with self.provider_factory() as provider:
                if configure_provider is not None:
                    configure_provider(provider)
                with (
                    workflow_slots.set(self.slots),
                    preparation_scope.set("prepare_build_contract"),
                    pending_preparations.set(admission),
                ):
                    prepared = await prepare_build_contract(
                        BuildProvider(ObservedProvider(provider, journal), []), evidence
                    )
        except Exception as error:
            if (
                getattr(error, "error_code", None)
                in {
                    "provider_invalid_response",
                    "provider_timeout",
                    "provider_unavailable",
                }
                or type(error).__name__ == "ProviderUnavailableError"
            ):
                logger.info("Build contract deferred: %s", type(error).__name__)
            else:
                logger.warning("Build contract deferred: %s", type(error).__name__)
        finally:
            if not prepared:
                journal.discard_preparation()
            if journal.rows:
                for row in journal.rows:
                    row["execution_stage"] = "planning"
                try:
                    async with self.database.session() as session:
                        await journal.persist(
                            session,
                            system_id,
                            evidence.system_version_id,
                            correlation_id,
                        )
                except Exception:
                    logger.exception("Could not persist Build preparation observations")


contract_workers: ContextVar[ContractWorkers | None] = ContextVar(
    "contract_workers", default=None
)
