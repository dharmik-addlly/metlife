"""Prepare private Requirements while Context is under review.

Discard speculative results on changed evidence and publish only at the normal
approval gate after the worker has verified the approved inputs.
"""

import asyncio
import hashlib
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from contextvars import Context, ContextVar
from dataclasses import dataclass, field, replace
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.agent_run_config import agent_run_config
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIResult,
    AISource,
)
from core.v1.services.agents.runtime.progress import ProgressReporter, WorkflowProgress
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence
from core.v1.storage.artifact_storage import ArtifactStorage
from utils.v1.connections import DatabaseManager
from utils.v1.enum import ArtifactClassification
from utils.v1.errors import ProviderUnavailableError

logger = logging.getLogger(__name__)
Key = tuple[UUID, UUID, UUID]


def preparation_joined() -> bool:
    """Identify requests dispatched after approval joined this preparation."""
    package = preparing_package.get()
    return package is not None and package.approval.is_set()


def _eligible(version: UUID) -> bool:
    """Reserve two review slots and avoid spending capped project budgets."""
    return (
        gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY > 2
        and agent_run_config.AIAE_AGENT_TOKEN_LIMIT is None
        and version not in agent_run_config.AIAE_SMALL_BUDGET_VERSION_IDS
    )


@dataclass(frozen=True)
class ProvisionalPackage:
    """Bind an unpublished Context candidate to its project and conversation."""

    system_id: UUID
    conversation_id: UUID
    correlation_id: UUID
    evidence: ApprovedEvidence
    stories: tuple[tuple[str, str, str], ...] = ()
    hold_writers: bool = False
    approval: asyncio.Event = field(
        default_factory=asyncio.Event, compare=False, repr=False
    )
    milestones: asyncio.Queue[WorkflowProgress | None] = field(
        default_factory=lambda: asyncio.Queue(maxsize=1), compare=False, repr=False
    )

    def milestone(self, update: WorkflowProgress | None) -> None:
        """Keep only the latest progress marker for an authorized foreground join."""
        if update is not None and (
            update["stage"] != "requirements" or "draft_checkpoint" in update
        ):
            return
        if self.milestones.full():
            self.milestones.get_nowait()
        self.milestones.put_nowait(update)

    @property
    def key(self) -> Key:
        """Keep waiting work isolated by project, version and conversation."""
        return self.system_id, self.evidence.system_version_id, self.conversation_id

    def matches(self, evidence: ApprovedEvidence) -> bool:
        """Require an exact initial approval with unchanged decisions and content."""
        prior = self.evidence
        return (
            evidence.prior is None
            and not evidence.review_messages
            and not evidence.additional
            and not evidence.revalidate_prior
            and not evidence.prior_owner_replies
            and not evidence.build_decision_answers
            and evidence.execution_plan is None
            and evidence.execution_fixture is None
            and evidence.system_version_id == prior.system_version_id
            and evidence.artifact_id == prior.artifact_id
            and evidence.source == prior.source
            and evidence.classification == prior.classification
            and evidence.decision_messages == prior.decision_messages
            and evidence.checksum_sha256 == prior.checksum_sha256
        )


@dataclass
class _Pending:
    """Own one revocable job until Context commit, rejection or expiry."""

    package: ProvisionalPackage
    task: asyncio.Task[AIResult | None]
    expiry: asyncio.TimerHandle | None = None
    committed: bool = False
    failure: ProviderUnavailableError | None = None


preparing_package: ContextVar[ProvisionalPackage | None] = ContextVar(
    "preparing_package", default=None
)


class PrivateDrafts:
    """One private draft per conversation. Publication belongs to the approval path."""

    def __init__(
        self,
        group: asyncio.TaskGroup,
        compose: Callable[[ProvisionalPackage], Awaitable[AIResult | None]],
    ) -> None:
        """Use the worker task group to supervise cancellation and shutdown."""
        self.group = group
        self.compose = compose
        self.jobs: dict[Key, _Pending] = {}

    def discard(self, key: Key, entry: _Pending) -> None:
        """Cancel only the intended generation, leaving any replacement intact."""
        if self.jobs.get(key) is entry:
            self.jobs.pop(key)
            if entry.expiry:
                entry.expiry.cancel()
            entry.task.cancel()

    def start(self, package: ProvisionalPackage) -> None:
        """Deduplicate exact inputs and replace superseded drafts in this worker."""
        key = package.key
        if old := self.jobs.get(key):
            if old.package == package:
                return
            self.discard(key, old)
        if len(self.jobs) >= gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY:
            return

        async def run() -> AIResult | None:
            """Allow normal foreground generation to recover a failed preview."""
            try:
                with preparing_package.set(package):
                    return await self.compose(package)
            except Exception as exc:
                # Once approved this IS the foreground run. Surface a failed
                # gate to its normal recovery handler instead of starting over.
                if package.approval.is_set() and isinstance(
                    exc, ProviderUnavailableError
                ):
                    entry.failure = exc
                logger.info(
                    "Private Requirements preparation deferred (%s)", type(exc).__name__
                )
                return None

        # Never inherit a graph writer, user session, transaction, or claim.
        task = self.group.create_task(
            run(), name="prepare_requirements", context=Context()
        )
        entry = self.jobs[key] = _Pending(package, task)

        def release_failed(done: asyncio.Task[AIResult | None]) -> None:
            """Free failed or cancelled work even if approval never arrives."""
            package.milestone(None)
            if (
                done.cancelled()
                or done.exception() is not None
                or done.result() is None
            ):
                self.discard(key, entry)

        task.add_done_callback(release_failed, context=Context())
        entry.expiry = asyncio.get_running_loop().call_later(
            1800, self.discard, key, entry, context=Context()
        )

    def finish(self, key: Key, artifact_id: UUID, markdown: str | None = None) -> None:
        """Commit only the preview matching the exact saved Markdown."""
        if (
            item := self.jobs.get(key)
        ) and item.package.evidence.artifact_id == artifact_id:
            if item.package.evidence.source.content != markdown:
                self.discard(key, item)
            else:
                item.committed = True

    async def take(
        self,
        key: Key,
        evidence: ApprovedEvidence,
        progress: ProgressReporter | None = None,
    ) -> AIResult | None:
        """Join an eligible draft once or defer to the regular approval path."""
        item = self.jobs.get(key)
        # Only the first approved join owns the milestone queue. A later
        # claimant must never revoke it or consume its terminal signal.
        if not item or not item.committed or item.package.approval.is_set():
            return None
        if not item.package.matches(evidence):
            self.discard(key, item)
            return None
        try:
            # New calls are now ordinary approved work. Existing calls still
            # release the exact permits they acquired while speculative.
            # The private expiry must never interrupt an approved run.
            if item.expiry:
                item.expiry.cancel()
            item.package.approval.set()
            # The private task never owns the user's stream writer. Only the
            # approved foreground task can forward milestones to this run.
            while progress is not None and not item.task.done():
                event = await item.package.milestones.get()
                if event is None:
                    break
                progress(event)
            result = await item.task
            if item.failure is not None:
                raise item.failure
            return result
        except asyncio.CancelledError:
            if asyncio.current_task().cancelling():
                raise
            return None
        finally:
            self.discard(key, item)


private_drafts: ContextVar[PrivateDrafts | None] = ContextVar(
    "private_requirements", default=None
)


async def take_prepared_requirements(
    system_id: UUID,
    conversation_id: UUID,
    evidence: ApprovedEvidence,
    kind: str,
    progress: ProgressReporter | None = None,
) -> AIResult | None:
    """Look for private work only after loading the approved baseline."""
    pool = private_drafts.get()
    if (
        kind == "requirement_baseline"
        and pool
        and _eligible(evidence.system_version_id)
    ):
        result = await pool.take(
            (system_id, evidence.system_version_id, conversation_id), evidence, progress
        )
        if result is not None:
            from core.v1.services.telemetry.observations import record_preparation_reuse

            record_preparation_reuse("requirements")
        return result
    return None


@dataclass(frozen=True)
class ContextPreview:
    """Reserve an artifact ID before validation, without granting it any authority."""

    key: Key
    artifact_id: UUID
    correlation_id: UUID
    classification: ArtifactClassification
    messages: tuple[AIMessage, ...]

    starters: dict[str, tuple[str, str]] = field(
        default_factory=dict, compare=False, repr=False
    )

    @classmethod
    def reserve(
        cls, key: Key, correlation_id: UUID, classification: ArtifactClassification
    ) -> ContextPreview | None:
        """Reserve a candidate identity only for eligible worker-managed work."""
        if private_drafts.get() is None or not _eligible(key[1]):
            return None
        return cls(key, uuid4(), correlation_id, classification, ())

    def offer(
        self,
        markdown: str,
        *,
        stories: tuple[tuple[str, str, str], ...] = (),
        hold_writers: bool = False,
    ) -> None:
        """Offer a settled candidate while the independent checks are running."""
        from core.v1.services.requirements.baseline_contract import (
            context_has_no_open_items,
        )

        pool = private_drafts.get()
        source = AISource(
            self.artifact_id,
            "context-package.md",
            "context_package",
            "text/markdown",
            markdown,
        )
        if (
            not pool
            or not context_has_no_open_items((source,))
            or "- **Assumption:** " in markdown
        ):
            return
        checksum = hashlib.sha256(markdown.encode()).hexdigest()
        evidence = ApprovedEvidence(
            self.key[1],
            self.artifact_id,
            self.artifact_id,
            checksum,
            self.classification,
            checksum,
            source,
            (),
            None,
            decision_messages=self.messages,
        )
        pool.start(
            ProvisionalPackage(
                self.key[0],
                self.key[2],
                self.correlation_id,
                evidence,
                stories=stories,
                hold_writers=hold_writers,
            )
        )

    def finish(self, markdown: str | None = None) -> None:
        """Discard unverified work when no final document is available."""
        if pool := private_drafts.get():
            pool.finish(self.key, self.artifact_id, markdown)


async def preview_context(
    session: AsyncSession,
    system_id: UUID,
    version_id: UUID,
    conversation_id: UUID,
    correlation_id: UUID,
    classification: ArtifactClassification,
) -> ContextPreview | None:
    """Release the initial Context transaction before either stage uses the provider."""
    preview = ContextPreview.reserve(
        (system_id, version_id, conversation_id), correlation_id, classification
    )
    if preview:
        await session.commit()
    return preview


class ModelSlots:
    """Share a work-conserving limit across foreground and private preparation.

    A running request keeps its slot. When one finishes, waiting foreground
    work goes first. Cancellation releases the queue position immediately.
    """

    def __init__(self, capacity: int) -> None:
        """Use a single event loop for admission and synchronous release."""
        self.limit = capacity
        self.active = 0
        self._waiting = 0
        self._changed = asyncio.Event()

    async def acquire(self) -> None:
        """Give ready workflow work precedence over provisional work."""
        from core.v1.services.agents.runtime.model_work import preparation_scope

        foreground = preparation_scope.get() is None or preparation_joined()
        if foreground:
            self._waiting += 1
        try:
            while self.active >= self.limit or (not foreground and self._waiting):
                self._changed.clear()
                await self._changed.wait()
            self.active += 1
        finally:
            if foreground:
                self._waiting -= 1
                if not self._waiting:
                    self._changed.set()

    def release(self) -> None:
        """Wake eligible callers after a completed or cancelled request."""
        self.active -= 1
        self._changed.set()

    def locked(self) -> bool:
        """Report whether an additional background request would have to wait."""
        return self.active >= self.limit or self._waiting > 0

    async def __aenter__(self) -> None:
        """Acquire a shared model slot."""
        await self.acquire()

    async def __aexit__(self, *args: object) -> None:
        """Return the slot even when the provider fails."""
        self.release()


class SpareCapacity:
    """Leave space for both Context reviews under the shared worker limit."""

    def __init__(self, shared: asyncio.Semaphore | ModelSlots, capacity: int) -> None:
        """Partition the private allowance within the existing worker limit."""
        self.shared = shared
        self.private = asyncio.Semaphore(max(1, capacity - 2))
        self._reserved: set[asyncio.Task] = set()

    def available(self) -> bool:
        """Check the private allowance and ready foreground work without queuing."""
        return not self.private.locked() and not self.shared.locked()

    @asynccontextmanager
    async def immediately(self) -> AsyncIterator[None]:
        """Acquire both permits in this event-loop turn or skip the private call."""
        if not self.available():
            raise ProviderUnavailableError("agent_task_limit")
        async with self:
            yield

    async def __aenter__(self) -> None:
        """Acquire a private permit before competing for a shared one."""
        if preparation_joined():
            await self.shared.acquire()
            return
        await self.private.acquire()
        try:
            await self.shared.acquire()
            self._reserved.add(asyncio.current_task())
        except BaseException:
            self.private.release()
            raise

    async def __aexit__(self, *args: object) -> None:
        """Release both permits on completion, cancellation and failure."""
        self.shared.release()
        task = asyncio.current_task()
        if task in self._reserved:
            self._reserved.remove(task)
            self.private.release()


async def compose_private(
    package: ProvisionalPackage,
    *,
    slots: SpareCapacity,
    database: DatabaseManager,
    provider_factory: Callable[[], AbstractAsyncContextManager[AIProvider]],
    storage: ArtifactStorage,
) -> AIResult | None:
    """Run the production reviewer without an execution, artifact or approval."""
    from core.v1.services.agents.runtime.model_work import preparation_scope
    from core.v1.services.requirements.generation_service import (
        REQUIREMENTS_SPEC,
        RequirementsGenerationService,
    )
    from core.v1.services.requirements.story_generation import EarlyCaseReviews
    from core.v1.services.telemetry.observations import (
        ObservedProvider,
        WorkflowObservations,
        workflow_slots,
    )

    journal = WorkflowObservations()
    early = EarlyCaseReviews()
    prepared = False
    try:
        async with provider_factory() as provider:
            with (
                workflow_slots.set(slots),
                preparation_scope.set("prepare_requirements"),
            ):
                (
                    rendered,
                    result,
                    key,
                    pending,
                ) = await RequirementsGenerationService._compose(
                    package.system_id,
                    package.conversation_id,
                    ObservedProvider(provider, journal),
                    storage,
                    package.correlation_id,
                    package.evidence,
                    REQUIREMENTS_SPEC,
                    package.milestone,
                    early=early,
                )
                if not rendered.approval_blocker:
                    prepared = True
                    return replace(result, prepared_review_key=key if pending else None)
    except asyncio.CancelledError:
        # Attribute known spend to a revoked preview even when a replacement
        # uses the same correlation. Never count the same provider call twice.
        if not package.approval.is_set():
            for row in journal.rows:
                if row.get("kind") == "model_request":
                    row["preparation_cancelled_before_approval"] = True
        raise
    finally:
        await early.aclose()
        if not prepared:
            journal.discard_preparation()
        if journal.rows:
            async with database.session() as session:
                await journal.persist(
                    session,
                    package.system_id,
                    package.evidence.system_version_id,
                    package.correlation_id,
                )
    return None
