"""Prepare the next stage's first writer while its upstream artifact awaits approval.

One worker-owned job can use spare model capacity. The consuming stage joins it
by artifact identity and checks the exact writer inputs in its private cache.
"""

import asyncio
import hashlib
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from contextvars import Context, ContextVar
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

import asyncpg
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.agent_run_config import agent_run_config
from config.v1.database_config import db_config
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AIProvider
from core.v1.services.agents.runtime.model_work import (
    PendingPreparations,
    preparation_scope,
)
from core.v1.services.agents.runtime.preparation import SpareCapacity, _eligible
from core.v1.services.lifecycle.decision_records import latest_artifact
from core.v1.services.telemetry.observations import (
    ObservedProvider,
    WorkflowObservations,
    workflow_slots,
)
from utils.v1.connections import DatabaseManager
from utils.v1.errors import NotFoundError

logger = logging.getLogger(__name__)
type DraftStage = Literal["test_cases", "prototype"]
type CandidateStage = DraftStage | Literal["synthetic_data"]
type ComposeDraft = Callable[[AIProvider, DatabaseManager], Awaitable[object]]


@dataclass(frozen=True)
class ReviewCommand:
    """Carry immutable ownership and cache configuration across the review gate."""

    system_id: UUID
    version_id: UUID
    correlation_id: UUID
    configure_provider: Callable[[AIProvider], None] | None = None


@dataclass
class _Job:
    """Track one unpublished candidate and the review window that owns it."""

    system_id: UUID
    version_id: UUID
    stage: DraftStage
    key: str
    task: asyncio.Task

    def belongs_to(self, command: ReviewCommand, stage: DraftStage) -> bool:
        """Match the project version and stage before waiting on the draft."""
        return (
            self.system_id == command.system_id
            and self.version_id == command.version_id
            and self.stage == stage
        )


def _channel(command: ReviewCommand, stage: CandidateStage) -> str:
    """Derive a project-scoped PostgreSQL notification channel."""
    scope = f"{command.system_id}:{command.version_id}:{stage}".encode()
    return "aiae_review_" + hashlib.sha256(scope).hexdigest()[:32]


def _review_seconds() -> float:
    """Allow one ordinary provider deadline plus local evidence and cache I/O."""
    return (
        agent_run_config.AIAE_MODEL_TIMEOUT_SECONDS
        or gemini_config.GEMINI_REQUEST_TIMEOUT_SECONDS
    ) + 15


@asynccontextmanager
async def _candidate_lock(
    command: ReviewCommand, stage: CandidateStage, key: str, *, wait: bool
) -> AsyncIterator[bool]:
    """Serialize a candidate across workers without an idle database transaction."""
    channel = _channel(command, stage)
    digest = hashlib.sha256(f"{channel}:{key}".encode()).digest()
    identity = int.from_bytes(digest[:8], "big", signed=True)
    connection = await asyncpg.connect(
        db_config.get_psycopg_connection_string(), **db_config.asyncpg_connect_args
    )
    owner = asyncio.current_task()

    def revoke(
        _connection: asyncpg.Connection, _pid: int, _channel: str, target: str
    ) -> None:
        """Cancel speculative work superseded by this exact candidate."""
        if target == key:
            owner.cancel()

    def lost(_connection: asyncpg.Connection) -> None:
        """Stop the local work when its database lock disappears."""
        owner.cancel()

    listener_added = False
    try:
        if wait:
            # The model's deadline governs private work. The driver's usual 30s
            # query timeout would incorrectly end a join on a healthy writer.
            synthetic = stage == "synthetic_data"
            await connection.execute(
                "SELECT pg_advisory_lock($1)",
                identity,
                timeout=PendingPreparations.grace_seconds + 5
                if synthetic
                else _review_seconds(),
            )
            if synthetic:
                connection.add_termination_listener(lost)
            yield True
        elif await connection.fetchval("SELECT pg_try_advisory_lock($1)", identity):
            connection.add_termination_listener(lost)
            await connection.add_listener(channel, revoke)
            listener_added = True
            yield True
        else:
            yield False
    finally:
        terminated = False
        if listener_added:
            try:
                await connection.remove_listener(channel, revoke)
            except OSError, asyncpg.PostgresError, asyncpg.InterfaceError:
                connection.terminate()
                terminated = True
            except BaseException:
                connection.terminate()
                raise
        connection.remove_termination_listener(lost)
        if not terminated:
            try:
                await connection.close(timeout=5)
            except OSError, asyncpg.PostgresError, asyncpg.InterfaceError:
                connection.terminate()
            except BaseException:
                connection.terminate()
                raise


def synthetic_preparation_lock(
    command: ReviewCommand, run_id: UUID
) -> AbstractAsyncContextManager[bool]:
    """Resume the last worker's exact checkpoints after its retry grace ends."""
    return _candidate_lock(command, "synthetic_data", str(run_id), wait=True)


class ReviewWorkers:
    """Share one active review preparation across every workflow lane."""

    def __init__(
        self,
        group: asyncio.TaskGroup,
        slots: SpareCapacity,
        database: DatabaseManager,
        provider_factory: Callable[[], AbstractAsyncContextManager[AIProvider]],
    ) -> None:
        """Bind background tasks to the worker group and its spare capacity."""
        self.group = group
        self.slots = slots
        self.database = database
        self.provider_factory = provider_factory
        self.job: _Job | None = None

    def offer(
        self, command: ReviewCommand, stage: DraftStage, key: str, compose: ComposeDraft
    ) -> None:
        """Start a single writer only if the slot is free when the gate opens."""
        if not _eligible(command.version_id):
            return
        current = self.job
        if current and not current.task.done():
            if current.belongs_to(command, stage) and current.key != key:
                current.task.cancel()
            return
        if not self.slots.available():
            return
        task = self.group.create_task(
            self._prepare(command, stage, key, compose),
            name=f"prepare_{stage}",
            context=Context(),
        )
        self.job = _Job(command.system_id, command.version_id, stage, key, task)

        def release(done: asyncio.Task) -> None:
            """Release the slot only if it still belongs to this completed job."""
            if self.job and self.job.task is done:
                self.job = None

        task.add_done_callback(release, context=Context())

    async def join(self, command: ReviewCommand, stage: DraftStage, key: str) -> bool:
        """Wait for this artifact's writer before reading its validated checkpoint."""
        if not _eligible(command.version_id):
            return False
        try:
            async with asyncio.timeout(_review_seconds()):
                job = self.job
                if job and job.belongs_to(command, stage):
                    if job.key == key:
                        try:
                            if await job.task:
                                return True
                        except asyncio.CancelledError:
                            if asyncio.current_task().cancelling():
                                raise
                    else:
                        job.task.cancel()
                # Another process can own the lock even after a local offer exited.
                async with _candidate_lock(command, stage, key, wait=True):
                    pass
        except OSError, TimeoutError, asyncpg.PostgresError, asyncpg.InterfaceError:
            logger.warning("Review preparation lock unavailable for %s", stage)
        return True

    async def _prepare(
        self, command: ReviewCommand, stage: DraftStage, key: str, compose: ComposeDraft
    ) -> bool:
        """Own one draft under its cross-worker lock and record its actual usage."""
        journal = WorkflowObservations()
        prepared = False
        try:
            async with (
                asyncio.timeout(_review_seconds()),
                _candidate_lock(command, stage, key, wait=False) as owned,
            ):
                if owned:
                    async with self.provider_factory() as provider:
                        if command.configure_provider:
                            command.configure_provider(provider)
                        with (
                            workflow_slots.set(self.slots),
                            preparation_scope.set(f"prepare_{stage}"),
                        ):
                            await compose(
                                ObservedProvider(provider, journal, one_dispatch=True),
                                self.database,
                            )
                            prepared = True
                return owned
        except Exception as error:
            logger.info(
                "Review preparation deferred (%s): %s", stage, type(error).__name__
            )
            return False
        finally:
            if not prepared:
                journal.discard_preparation()
            if journal.rows:
                for row in journal.rows:
                    row["execution_stage"] = (
                        "solution_design" if stage == "test_cases" else "test_cases"
                    )
                try:
                    async with asyncio.timeout(5), self.database.session() as session:
                        await journal.persist(
                            session,
                            command.system_id,
                            command.version_id,
                            command.correlation_id,
                        )
                except Exception:
                    logger.exception(
                        "Could not persist review preparation observations"
                    )


review_workers: ContextVar[ReviewWorkers | None] = ContextVar(
    "review_workers", default=None
)
review_command: ContextVar[ReviewCommand | None] = ContextVar(
    "review_command", default=None
)


def offer_review_draft(stage: DraftStage, key: str, compose: ComposeDraft) -> None:
    """Start private work only in an authorized durable workflow."""
    if (pool := review_workers.get()) and (command := review_command.get()):
        pool.offer(command, stage, key, compose)


async def join_review_draft(stage: DraftStage, key: str) -> bool:
    """Join only work owned by the current project and version."""
    if (pool := review_workers.get()) and (command := review_command.get()):
        return await pool.join(command, stage, key)
    return False


def discard_review_draft(stage: DraftStage, key: str | None = None) -> None:
    """Revoke unfinished work when a revision supersedes this review candidate."""
    if (pool := review_workers.get()) and (command := review_command.get()):
        job = pool.job
        if job and job.belongs_to(command, stage) and (key is None or job.key == key):
            job.task.cancel()


async def revoke_on_revision(
    session: AsyncSession, action: str, decision: str | None, artifact_id: UUID | None
) -> None:
    """Cancel this candidate in the local worker and on peer workers at commit."""
    if not review_workers.get() or not (command := review_command.get()):
        return
    stages = {
        "revise_architecture": "test_cases",
        "decide_architecture": "test_cases",
        "revise_test_cases": "prototype",
        "decide_test_cases": "prototype",
    }
    stage = stages.get(action)
    if stage is None or (
        action.startswith("decide_") and decision != "request_changes"
    ):
        return
    if artifact_id is None:
        kind = "architecture_design" if stage == "test_cases" else "test_case_baseline"
        try:
            previous = await latest_artifact(
                session, command.system_id, command.version_id, kind
            )
        except NotFoundError:
            return
        artifact_id = previous.id
    key = str(artifact_id)
    discard_review_draft(stage, key)
    await session.execute(select(func.pg_notify(_channel(command, stage), key)))
