"""Own speculative Build verification independently of the Planning command.

The worker supplies a private provider, shared capacity and a project-scoped
journal so an admitted review can finish after the durable Plan gate opens.
"""

import asyncio
import logging
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from contextvars import Context, ContextVar
from dataclasses import dataclass
from uuid import UUID

from core.v1.services.agents.runtime.contracts import AIProvider
from core.v1.services.agents.runtime.model_work import (
    PendingPreparations,
    pending_preparations,
    preparation_scope,
)
from core.v1.services.agents.runtime.preparation import SpareCapacity
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence
from core.v1.services.telemetry.observations import (
    ObservedProvider,
    WorkflowObservations,
    workflow_slots,
)
from utils.v1.connections import DatabaseManager

logger = logging.getLogger(__name__)


@dataclass
class ContractWorkers:
    """Keep the model client and journal alive while an admitted contract finishes."""

    group: asyncio.TaskGroup
    slots: SpareCapacity
    database: DatabaseManager
    provider_factory: Callable[[], AbstractAsyncContextManager[AIProvider]]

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
        journal = WorkflowObservations()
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
                    await prepare_build_contract(
                        BuildProvider(ObservedProvider(provider, journal), []), evidence
                    )
        except Exception as error:
            logger.warning("Build contract deferred: %s", type(error).__name__)
        finally:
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
