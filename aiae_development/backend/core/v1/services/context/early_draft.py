"""Prepare supported Context rules during the first human clarification wait.

The worker owns a short-lived copy. Only the Context service can apply replies
and validate the complete candidate against the original evidence.
"""

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager, suppress
from contextvars import Context, ContextVar
from dataclasses import dataclass, field, replace
from time import time
from uuid import UUID

from config.v1.agent_run_config import agent_run_config
from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
    request_digest,
)
from core.v1.services.agents.runtime.draft_groups import read_draft, save_draft
from core.v1.services.agents.runtime.preparation import Key, SpareCapacity, _eligible
from core.v1.services.agents.runtime.structured_response import StructuredResponseError
from core.v1.services.context.context_records import context_fingerprint
from core.v1.services.context.package_draft import generate_draft
from core.v1.services.context.source_context_builder import SourceContext
from core.v1.storage.artifact_storage import ArtifactStorage
from model.database.v1 import Message
from utils.v1.connections import DatabaseManager
from utils.v1.enum import MessageKind
from utils.v1.errors import DomainError

logger = logging.getLogger(__name__)
_LIFETIME_SECONDS = 1800


@dataclass(frozen=True)
class AnswerRevision:
    """A private edit bound to the exact submitted answers and source snapshot."""

    draft: AIResult
    sources: SourceContext
    storage: ArtifactStorage | None


@dataclass(frozen=True)
class Brief:
    """Bind unpublished work to one conversation, exact files and question batch."""

    key: Key
    correlation_id: UUID
    fingerprint: str
    questions: dict[UUID, str]
    request: AIRequest
    revision: AnswerRevision | None = None
    starters: dict[str, tuple[str, str]] = field(
        default_factory=dict, compare=False, repr=False
    )


def _checkpoint(
    key: Key, fingerprint: str, questions: dict[UUID, str], request: AIRequest
) -> str:
    """Bind private work to the exact request, including ordered question IDs."""
    digest = request_digest(
        request,
        None,
        scope=[str(value) for value in key],
        fingerprint=fingerprint,
        question_ids=[str(value) for value in questions],
        primary_provider=agent_run_config.AIAE_AGENT_PROVIDER,
        model=agent_run_config.AIAE_AGENT_MODEL,
        fallback=agent_run_config.AIAE_FALLBACK_PROVIDER,
        fallback_model=agent_run_config.AIAE_FALLBACK_MODEL,
    )
    return f"evidence/early-context/{digest}.json"


def _provisional_request(
    key: Key, sources: SourceContext, questions: dict[UUID, str]
) -> AIRequest | None:
    """Use the same eligibility and prompt for preparation and restart recovery."""
    if not questions or sources.sources_skipped or not _eligible(key[1]):
        return None
    if (
        any(not isinstance(s.content, str) for s in sources.sources)
        or sum(len(s.content) for s in sources.sources) <= 12000
    ):
        return None
    from core.v1.services.context.context_package_service import ContextPackageService

    request = ContextPackageService.provisional_request(sources)
    guidance = render_prompt(
        "context/context_package_service_messages",
        "provisional_rules",
        questions=json.dumps(list(questions.values()), ensure_ascii=False),
    )
    return replace(request, messages=(AIMessage("user", guidance),))


class EarlyDrafts:
    """Own at most one in-flight or completed draft per version and conversation."""

    def __init__(
        self,
        group: asyncio.TaskGroup,
        compose: Callable[[Brief], Awaitable[AIResult]],
        capacity: int,
        storage: ArtifactStorage | None = None,
    ) -> None:
        """Use the worker's task group and bounded provider slots."""
        self.group = group
        self.compose = compose
        self.capacity = capacity
        self.storage = storage
        self.jobs: dict[
            Key,
            tuple[
                Brief,
                asyncio.Task[AIResult | StructuredResponseError | None],
                asyncio.TimerHandle,
            ],
        ] = {}

        self.revisions: dict[Key, tuple[str, asyncio.Task[AIResult | None]]] = {}

    def prepare_answers(
        self,
        key: Key,
        correlation_id: UUID,
        sources: SourceContext,
        batch_id: UUID,
        messages: list[Message],
    ) -> bool:
        """Overlap a private answer edit with verification for the initial batch."""
        job = self.jobs.get(key)
        if not job or not _eligible(key[1]) or key in self.revisions:
            return False
        brief, draft, _ = job
        questions = {
            m.id: m.body
            for m in messages
            if m.message_kind == MessageKind.CLARIFICATION_QUESTION
        }
        answers = tuple(
            m for m in messages if m.message_kind == MessageKind.CLARIFICATION_ANSWER
        )
        if (
            not questions
            or questions != brief.questions
            or context_fingerprint(sources) != brief.fingerprint
            or any(m.question_batch_id != batch_id for m in messages)
            or len(answers) != len(questions)
            or {m.reply_to_message_id for m in answers} != questions.keys()
            or any(m.answer_not_sure is not False for m in answers)
        ):
            return False
        from core.v1.services.context.clarification_follow_up import ATTACHED_ANSWER
        from core.v1.services.context.context_evidence import ContextEvidence
        from core.v1.services.context.context_package_service import (
            ContextPackageService,
            draft_with_cases,
        )
        from core.v1.services.context.package_revision import acceptance_cases

        if any(m.body == ATTACHED_ANSWER for m in answers):
            return False
        grounding = tuple(
            ContextEvidence._answer_record(m, questions[m.reply_to_message_id])
            for m in answers
        )
        try:
            request = ContextPackageService.provider_request(
                sources, answers, grounding
            )
            request = draft_with_cases(request, acceptance_cases(request.sources))
        except DomainError, ValueError:
            return False

        async def revise() -> AIResult | None:
            """Keep failed speculative edits independent of the original draft."""
            try:
                original = await draft
                if not isinstance(original, AIResult):
                    return None
                return await self.compose(
                    replace(
                        brief,
                        correlation_id=correlation_id,
                        request=request,
                        revision=AnswerRevision(original, sources, self.storage),
                    )
                )
            except Exception as exc:
                logger.info("Early answer revision deferred (%s)", type(exc).__name__)
                return None

        self.revisions[key] = (
            request_digest(request, None),
            self.group.create_task(
                revise(), name="prepare_context_answers", context=Context()
            ),
        )
        return True

    def start(self, brief: Brief) -> None:
        """Replace superseded work without inheriting the request's claim or session."""
        if previous := self.jobs.get(brief.key):
            if previous[0] == brief:
                return
            self.discard(brief.key)
        if len(self.jobs) >= self.capacity or not _eligible(brief.key[1]):
            return
        created_at = int(time())
        checkpoint = _checkpoint(
            brief.key, brief.fingerprint, brief.questions, brief.request
        )

        async def run() -> AIResult | StructuredResponseError | None:
            """Keep an unavailable preview from failing the worker's task group."""
            try:
                result = await self.compose(brief)
                if brief.questions and self.storage is not None:
                    with suppress(DomainError, RuntimeError, OSError, ValueError):
                        await save_draft(
                            self.storage,
                            checkpoint,
                            brief.request.response_schema.model_validate(result.output),
                            created_at=created_at,
                        )
                return result
            except StructuredResponseError as exc:
                # Carry only the schema failure to the matching answer batch.
                return StructuredResponseError(
                    brief.request.response_schema,
                    exc.diagnostics["category"],
                    "Provisional draft failed validation.",
                )
            except Exception as exc:
                logger.info(
                    "Early Context preparation deferred (%s)", type(exc).__name__
                )
                return None

        task = self.group.create_task(run(), name="prepare_context", context=Context())
        timer = asyncio.get_running_loop().call_later(
            _LIFETIME_SECONDS, self.discard, brief.key, context=Context()
        )
        self.jobs[brief.key] = brief, task, timer

    def discard(self, key: Key) -> None:
        """Revoke one version on expiry or replacement."""
        if revision := self.revisions.pop(key, None):
            revision[1].cancel()
        if entry := self.jobs.pop(key, None):
            entry[2].cancel()
            entry[1].cancel()

    async def take(
        self,
        key: Key,
        sources: SourceContext,
        questions: dict[UUID, str],
        *,
        starters: dict[str, tuple[str, str]] | None = None,
        expected: AIRequest | None = None,
        revised: list[AIResult] | None = None,
    ) -> AIResult | None:
        """Reject changed sources, questions and budgets on consumption."""
        entry = self.jobs.pop(key, None)
        if entry is None:
            if self.storage is None:
                return None
            # A restarted worker has no in-memory task. Only the expanded
            # draft is portable. Optional story proposals remain worker-local.
            with suppress(DomainError, RuntimeError, OSError, ValueError):
                request = _provisional_request(key, sources, questions)
                if request is not None:
                    checkpoint = _checkpoint(
                        key, context_fingerprint(sources), questions, request
                    )
                    saved = await read_draft(
                        self.storage,
                        checkpoint,
                        request,
                        maximum_age_seconds=_LIFETIME_SECONDS,
                    )
                    if saved is not None:
                        await self.storage.delete(checkpoint)
                    return saved
            return None
        revision = self.revisions.pop(key, None)
        brief, task, timer = entry
        timer.cancel()
        if (
            not _eligible(key[1])
            or questions != brief.questions
            or (
                not questions
                and (
                    expected is None
                    or request_digest(expected, None)
                    != request_digest(brief.request, None)
                )
            )
            or context_fingerprint(sources) != brief.fingerprint
        ):
            if revision:
                revision[1].cancel()
            task.cancel()
            return None
        if revision and (
            revised is None
            or expected is None
            or revision[0] != request_digest(expected, None)
        ):
            revision[1].cancel()
            revision = None
        try:
            result = await task
            if isinstance(result, StructuredResponseError):
                if not questions:
                    return None
                raise result
            if result is not None and starters is not None:
                starters.update(brief.starters)
            if questions and result is not None and self.storage is not None:
                with suppress(DomainError, RuntimeError, OSError):
                    await self.storage.delete(
                        _checkpoint(
                            key, brief.fingerprint, brief.questions, brief.request
                        )
                    )
            if revision and revised is not None:
                candidate = await revision[1]
                if candidate is not None:
                    revised.append(candidate)
            return result
        except asyncio.CancelledError:
            if asyncio.current_task().cancelling():
                raise
            return None


early_drafts: ContextVar[EarlyDrafts | None] = ContextVar("early_drafts", default=None)


def start_empty_batch_draft(
    key: Key, correlation_id: UUID, sources: SourceContext
) -> None:
    """Overlap the empty-batch check with an exact, worker-local initial draft."""
    pool = early_drafts.get()
    if (
        not pool
        or not _eligible(key[1])
        or sources.sources_skipped
        or not sources.sources
        or any(
            not isinstance(s.content, str) or s.category == "data_sample"
            for s in sources.sources
        )
    ):
        return
    from core.v1.services.context.context_package_service import (
        ContextPackageService,
        draft_with_cases,
    )
    from core.v1.services.context.package_revision import acceptance_cases

    try:
        request = ContextPackageService.provisional_request(sources)
        request = draft_with_cases(request, acceptance_cases(request.sources))
    except DomainError, ValueError:
        # The ordinary Context gate handles a missing or oversized inventory.
        return
    pool.start(Brief(key, correlation_id, context_fingerprint(sources), {}, request))


def start_early_draft(
    key: Key, correlation_id: UUID, sources: SourceContext, questions: dict[UUID, str]
) -> None:
    """Draft only supported behavior with the same authoritative text as Context."""
    pool = early_drafts.get()
    if pool and (request := _provisional_request(key, sources, questions)):
        pool.start(
            Brief(key, correlation_id, context_fingerprint(sources), questions, request)
        )


async def compose_early(
    brief: Brief,
    *,
    slots: SpareCapacity,
    database: DatabaseManager,
    provider_factory: Callable[[], AbstractAsyncContextManager[AIProvider]],
) -> AIResult:
    """Meter usage under the producing run, including discarded work."""
    from core.v1.services.agents.runtime.model_work import preparation_scope
    from core.v1.services.telemetry.observations import (
        ObservedProvider,
        WorkflowObservations,
        workflow_slots,
    )

    journal = WorkflowObservations()
    try:
        async with provider_factory() as provider:
            with workflow_slots.set(slots), preparation_scope.set("prepare_context"):
                observed = ObservedProvider(provider, journal)
                if brief.revision:
                    from core.v1.services.context.context_package_service import (
                        ContextPackageService,
                        _validate_traceability,
                    )
                    from core.v1.services.context.package_revision import (
                        answer_revision_request,
                        revise_package,
                    )

                    original = brief.revision
                    draft = ContextPackageService.expand_draft_references(
                        original.draft, original.sources, (), ()
                    )
                    _validate_traceability(brief.request, draft.output)
                    request = await answer_revision_request(
                        brief.request,
                        draft.output,
                        original.storage,
                        original.sources,
                        brief.questions,
                    )
                    return await revise_package(
                        observed,
                        request,
                        draft.output,
                        render_prompt(
                            "context/context_package_service_messages",
                            "apply_formal_answers",
                        ),
                        lambda result: _validate_traceability(
                            brief.request, result.output
                        ),
                        single_attempt=True,
                    )
                return await generate_draft(
                    observed,
                    brief.request,
                    (),
                    starters=brief.starters if brief.questions else None,
                )
    finally:
        if journal.rows:
            async with database.session() as session:
                await journal.persist(
                    session, brief.key[0], brief.key[1], brief.correlation_id
                )
