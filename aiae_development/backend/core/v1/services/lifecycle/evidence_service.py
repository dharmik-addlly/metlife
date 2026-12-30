"""Load the exact approved artifacts used to generate a lifecycle deliverable.

The service assembles approved inputs, the prior deliverable, and review feedback.
It verifies artifact bytes and rejects missing or mismatched evidence before generation.
"""

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from functools import partial
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.concurrency import run_independent
from core.v1.services.agents.runtime.contracts import AIMessage, AISource
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.lifecycle.decision_context import load_decision_messages
from core.v1.services.lifecycle.deliverable import (
    PENDING_ARCHITECTURE_DECISIONS,
    PENDING_TEST_DECISIONS,
)
from core.v1.services.lifecycle.evidence_index import index_inputs, index_source
from core.v1.services.lifecycle.evidence_queries import (
    approved_inputs,
    deliverable_inputs,
    deliverable_stage,
    display_titles,
    latest_artifact_object,
    latest_artifact_objects,
    requirement_titles,
    review_comments,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.revision_scope import message_selection
from model.database.v1 import (
    Approval,
    Artifact,
    ArtifactObject,
    Conversation,
    Execution,
    Message,
    System,
)
from utils.v1.constant import DEFAULT_MAX_ARTIFACT_SIZE_BYTES
from utils.v1.enum import (
    ArtifactClassification,
    ConversationStatus,
    LifecycleStage,
)
from utils.v1.errors import ConflictError


@dataclass(frozen=True, slots=True)
class PriorOwnerReply:
    """Keep the original review context and text separate from an approved decision."""

    id: UUID
    context: str
    answer: str


@dataclass(frozen=True, slots=True)
class ApprovedEvidence:
    """Define the data and behavior for approved evidence."""

    system_version_id: UUID
    artifact_id: UUID
    object_id: UUID
    checksum_sha256: str
    classification: ArtifactClassification
    fingerprint: str
    source: AISource
    review_messages: tuple[AIMessage, ...]
    prior: PriorEvidence | None
    additional: tuple[PriorEvidence, ...] = ()
    build_decision_answers: tuple[tuple[str, str], ...] = ()
    prior_owner_replies: tuple[PriorOwnerReply, ...] = ()
    decision_messages: tuple[AIMessage, ...] = ()
    revalidate_prior: bool = False
    # A verified, test-only execution projection never replaces approved inputs.
    execution_plan: AISource | None = None
    execution_fixture: AISource | None = None
    architecture_answer_ids: frozenset[str] = frozenset()

    def execution_sources(self) -> tuple[AISource, ...]:
        """Expose approved sources with the checked Build test schedule, if present."""
        return tuple(
            self.execution_plan
            if self.execution_plan is not None
            and row.source.category == "implementation_plan"
            and row.source.artifact_id == self.execution_plan.artifact_id
            else self.execution_fixture
            if self.execution_fixture is not None
            and row.source.category == "synthetic_dataset"
            and row.source.artifact_id == self.execution_fixture.artifact_id
            else row.source
            for row in (self, *self.additional)
        )

    @property
    def generation_messages(self) -> tuple[AIMessage, ...]:
        """Supply prior decisions separately from feedback on this artifact."""
        return (*self.decision_messages, *self.review_messages)


@dataclass(frozen=True, slots=True)
class PriorEvidence:
    """Define the data and behavior for prior evidence."""

    artifact_id: UUID
    object_id: UUID
    checksum_sha256: str
    classification: ArtifactClassification
    source: AISource


async def comments_since_artifact(
    session: AsyncSession,
    conversation_id: UUID,
    artifact_id: UUID,
    comments: tuple[Message, ...],
) -> tuple[Message, ...]:
    """Scope edit instructions only. Approval fingerprints retain the entire history."""
    if not comments:
        return comments
    saved_at = await session.scalar(
        select(Message.sequence_no)
        .join(Execution, Message.generated_by_execution_id == Execution.id)
        .where(
            Execution.output_artifact_id == artifact_id,
            Message.conversation_id == conversation_id,
            Execution.status == "succeeded",
        )
        .order_by(Message.sequence_no.desc())
        .limit(1)
    )
    if saved_at is None:
        return comments
    return tuple(m for m in comments if m.sequence_no > saved_at)


def review_note(message: Message, prior_id: UUID | None) -> AIMessage:
    """Render an owner comment with its bound artifact selection."""
    return AIMessage(
        role="user",
        text=render_prompt(
            "shared/evidence_service_messages",
            "review_comment",
            id=str(message.id),
            body=message.body,
        ),
        **message_selection(message.revision_scope, prior_id),
    )


class ArtifactEvidenceService:
    """Resolve and verify the evidence for a generated artifact."""

    @staticmethod
    async def load(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID | None,
        storage: ArtifactStorage,
        *,
        artifact_kind: str,
        output_kind: str,
        supplemental_kinds: tuple[str, ...] = (),
        allow_closed_review: bool = False,
        include_decisions: bool = True,
    ) -> ApprovedEvidence:
        """Load approved inputs and relevant review history for generation."""
        scope = await ConversationScopeService.load_visible(
            session, principal, system_id, conversation_id=conversation_id
        )
        conversation = scope.conversation
        if conversation is not None:
            if allow_closed_review:
                if conversation.system_version_id != scope.system.working_version_id:
                    raise ConflictError(
                        "This review belongs to an earlier project version."
                    )
            else:
                ArtifactEvidenceService._require_stage(
                    scope.system, conversation, output_kind
                )
            version_id = conversation.system_version_id
            comments = await review_comments(session, conversation.id)
        else:
            if output_kind != "requirement_baseline":
                raise ConflictError("A review conversation is required.")
            version_id = scope.version.id
            comments = ()
        (artifact, artifact_object), *additional_rows = await approved_inputs(
            session, system_id, version_id, (artifact_kind, *supplemental_kinds)
        )
        fingerprint = ArtifactEvidenceService._fingerprint(
            version_id,
            artifact_object,
            comments,
            tuple(item[1] for item in additional_rows),
        )
        prior_row = await latest_artifact_object(
            session,
            system_id,
            version_id,
            output_kind,
        )
        if (
            prior_row
            and conversation
            and output_kind
            in {
                "html_prototype",
                "test_case_baseline",
                "requirement_baseline",
                "implementation_plan",
                "synthetic_dataset",
                "architecture_design",
            }
        ):
            comments = await comments_since_artifact(
                session, conversation.id, prior_row[0].id, comments
            )
        revalidate_prior = False
        if (
            prior_row
            and not comments
            and output_kind in {"test_case_baseline", "html_prototype"}
        ):
            # An upstream correction can leave the signed content valid. Review
            # its exact bytes against current inputs before asking for a rewrite.
            revalidate_prior = bool(
                await session.scalar(
                    select(Approval.id)
                    .where(
                        Approval.system_id == system_id,
                        Approval.system_version_id == version_id,
                        Approval.subject_id == prior_row[0].id,
                        Approval.status == "approved",
                        Approval.invalidated_at.is_not(None),
                        Approval.superseded_by_id.is_(None),
                        Approval.input_fingerprint != fingerprint,
                    )
                    .limit(1)
                )
            )
        # Snapshot answers for this run without invalidating prior approval lineage.
        architecture_questions = (
            {} if prior_row and output_kind == "architecture_design" else None
        )
        decision_messages = (
            await load_decision_messages(
                session,
                system_id,
                version_id,
                architecture_questions=architecture_questions,
            )
            if include_decisions
            else ()
        )
        titles = {}
        if prior_row and output_kind == "requirement_baseline":
            revision = prior_row[0].artifact_revision
            titles = (await requirement_titles(session, version_id, {revision})).get(
                revision, {}
            )
        await session.commit()
        return await ArtifactEvidenceService._read_snapshot(
            storage,
            version_id,
            (artifact, artifact_object),
            additional_rows,
            output_kind=output_kind,
            prior_titles=titles,
            fingerprint=fingerprint,
            comments=comments,
            prior_row=prior_row,
            decision_messages=decision_messages,
            architecture_answer_ids=frozenset(
                key
                for key, revision in (architecture_questions or {}).items()
                if prior_row is not None and revision <= prior_row[0].artifact_revision
            ),
            revalidate_prior=revalidate_prior,
        )

    @staticmethod
    async def review_candidate_inputs(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        storage: ArtifactStorage,
        *,
        candidate_kind: str,
        candidate_id: UUID,
    ) -> ApprovedEvidence | None:
        """Read a pending input for a private first draft in the following stage."""
        output_kind = {
            "architecture_design": "test_case_baseline",
            "test_case_baseline": "html_prototype",
        }[candidate_kind]
        scope = await ConversationScopeService.load_visible(
            session, principal, system_id, conversation_id=conversation_id
        )
        version_id = scope.conversation.system_version_id
        if (
            version_id != scope.system.working_version_id
            or scope.system.current_stage != deliverable_stage(candidate_kind)
        ):
            return None
        latest = await latest_artifact_objects(
            session,
            system_id,
            version_id,
            (candidate_kind, output_kind),
            artifact_first=True,
        )
        candidate = latest.get(candidate_kind)
        if not candidate or candidate[0].id != candidate_id or output_kind in latest:
            return None
        gate = (
            await session.execute(
                select(
                    Approval.status, Approval.subject_hash, Approval.scope_text
                ).where(
                    Approval.system_id == system_id,
                    Approval.system_version_id == version_id,
                    Approval.subject_id == candidate_id,
                    Approval.invalidated_at.is_(None),
                    Approval.superseded_by_id.is_(None),
                )
            )
        ).all()
        if not any(row.status == "pending" for row in gate) or any(
            row.status not in {"pending", "approved"}
            or row.subject_hash != candidate[1].checksum_sha256
            or row.scope_text
            in {PENDING_TEST_DECISIONS, PENDING_ARCHITECTURE_DECISIONS}
            for row in gate
        ):
            return None
        # Only the last supplement is awaiting its owner. All earlier gates
        # use the same approval checks as foreground generation.
        supplements = deliverable_inputs(output_kind)
        primary, *additional = await approved_inputs(
            session, system_id, version_id, ("requirement_baseline", *supplements[:-1])
        )
        additional.append(candidate)
        fingerprint = ArtifactEvidenceService._fingerprint(
            version_id, primary[1], (), tuple(obj for _, obj in additional)
        )
        decisions = await load_decision_messages(session, system_id, version_id)
        await session.commit()
        return await ArtifactEvidenceService._read_snapshot(
            storage,
            version_id,
            primary,
            additional,
            output_kind=output_kind,
            fingerprint=fingerprint,
            decision_messages=decisions,
        )

    @staticmethod
    async def _read_snapshot(
        storage: ArtifactStorage,
        version_id: UUID,
        primary: tuple[Artifact, ArtifactObject],
        additional_rows: Sequence[tuple[Artifact, ArtifactObject]],
        *,
        output_kind: str,
        fingerprint: str,
        decision_messages: tuple[AIMessage, ...],
        comments: tuple[Message, ...] = (),
        prior_row: tuple[Artifact, ArtifactObject] | None = None,
        revalidate_prior: bool = False,
        prior_titles: dict[str, str] | None = None,
        architecture_answer_ids: frozenset[str] = frozenset(),
    ) -> ApprovedEvidence:
        """Verify and index the selected artifact objects in canonical prompt order."""
        artifact, artifact_object = primary
        objects = [artifact_object, *(obj for _, obj in additional_rows)]
        if prior_row is not None:
            objects.append(prior_row[1])
        data, *supplements = await ArtifactEvidenceService.read_texts(storage, objects)
        prior_text = supplements.pop() if prior_row is not None else None
        additional_items: list[PriorEvidence] = []
        for (item, item_object), text in zip(additional_rows, supplements, strict=True):
            additional_items.append(
                PriorEvidence(
                    artifact_id=item.id,
                    object_id=item_object.id,
                    checksum_sha256=item_object.checksum_sha256,
                    classification=ArtifactClassification(item.classification),
                    source=AISource(
                        artifact_id=item.id,
                        display_name=item.original_filename or f"artifact-{item.id}",
                        category=item.kind,
                        media_type=item.media_type or "application/json",
                        content=text,
                    ),
                )
            )
        additional = await index_inputs(storage, version_id, tuple(additional_items))
        prior = None
        if prior_row is not None and prior_text is not None:
            prior_artifact, prior_object = prior_row
            if prior_titles:
                prior_text = display_titles(prior_text, prior_titles)
            prior = PriorEvidence(
                artifact_id=prior_artifact.id,
                object_id=prior_object.id,
                checksum_sha256=prior_object.checksum_sha256,
                classification=ArtifactClassification(prior_artifact.classification),
                source=AISource(
                    artifact_id=prior_artifact.id,
                    display_name=prior_artifact.original_filename
                    or f"artifact-{prior_artifact.id}",
                    category=f"prior_{output_kind}",
                    media_type=prior_artifact.media_type or "text/markdown",
                    content=prior_text,
                ),
            )
        return ApprovedEvidence(
            system_version_id=version_id,
            artifact_id=artifact.id,
            object_id=artifact_object.id,
            checksum_sha256=artifact_object.checksum_sha256,
            classification=ArtifactEvidenceService._classification(
                ArtifactClassification(artifact.classification),
                (
                    *additional,
                    *(
                        (prior,)
                        if output_kind
                        in {
                            "html_prototype",
                            "implementation_plan",
                            "build_candidate",
                            "architecture_design",
                            "synthetic_dataset",
                            "final_test_report",
                        }
                        and prior
                        else ()
                    ),
                ),
            ),
            fingerprint=fingerprint,
            source=await index_source(
                storage,
                version_id,
                AISource(
                    artifact_id=artifact.id,
                    display_name=artifact.original_filename
                    or f"artifact-{artifact.id}",
                    category=artifact.kind,
                    media_type=artifact.media_type or "text/markdown",
                    content=data,
                ),
                artifact_object.id,
                artifact_object.checksum_sha256,
            ),
            review_messages=tuple(
                review_note(message, prior.artifact_id if prior else None)
                for message in comments
            ),
            prior=prior,
            additional=additional,
            decision_messages=decision_messages,
            architecture_answer_ids=architecture_answer_ids,
            revalidate_prior=revalidate_prior,
        )

    @staticmethod
    async def read_texts(
        storage: ArtifactStorage, objects: list[ArtifactObject]
    ) -> list[str]:
        """Read approved objects in order, with bounded I/O and no session access."""

        async def read(obj: ArtifactObject) -> str:
            """Read and verify one evidence object before including its content."""
            raw = await ArtifactEvidenceService.read_verified(storage, obj)
            return raw.decode("utf-8")

        return await run_independent((partial(read, obj) for obj in objects), limit=4)

    @staticmethod
    async def read_verified(
        storage: ArtifactStorage,
        artifact_object: ArtifactObject,
    ) -> bytes:
        """Read stored bytes and verify their size and checksum."""
        data = bytearray()
        async for chunk in storage.stream(artifact_object.object_key):
            data.extend(chunk)
            if len(data) > DEFAULT_MAX_ARTIFACT_SIZE_BYTES:
                raise ConflictError("Requirements evidence exceeds the allowed size.")
        digest = hashlib.sha256(data).hexdigest()
        if (
            len(data) != artifact_object.size_bytes
            or digest != artifact_object.checksum_sha256
        ):
            raise ConflictError("Requirements evidence does not match its record.")
        return bytes(data)

    @staticmethod
    def _classification(
        primary: ArtifactClassification,
        additional: tuple[PriorEvidence, ...],
    ) -> ArtifactClassification:
        """Return the most restrictive classification across active inputs."""
        return ArtifactClassification.most_restrictive(
            primary, *(item.classification for item in additional)
        )

    @staticmethod
    async def current_fingerprint(
        session: AsyncSession,
        system_id: UUID,
        version_id: UUID,
        conversation_id: UUID,
        artifact_kind: str,
        supplemental_kinds: tuple[str, ...] = (),
    ) -> str:
        """Calculate and return the current fingerprint."""
        fingerprint, _ = await ArtifactEvidenceService.current_inputs(
            session,
            system_id,
            version_id,
            conversation_id,
            artifact_kind,
            supplemental_kinds,
        )
        return fingerprint

    @staticmethod
    async def current_inputs(
        session: AsyncSession,
        system_id: UUID,
        version_id: UUID,
        conversation_id: UUID,
        artifact_kind: str,
        supplemental_kinds: tuple[str, ...],
    ) -> tuple[str, dict[str, ArtifactObject]]:
        """Bind downstream reads to the exact approved objects used for this hash."""
        rows = await approved_inputs(
            session, system_id, version_id, (artifact_kind, *supplemental_kinds)
        )
        comments = await review_comments(session, conversation_id)
        fingerprint = ArtifactEvidenceService._fingerprint(
            version_id, rows[0][1], comments, tuple(obj for _, obj in rows[1:])
        )
        return fingerprint, {artifact.kind: obj for artifact, obj in rows}

    @staticmethod
    def _fingerprint(
        version_id: UUID,
        artifact_object: ArtifactObject,
        comments: tuple[Message, ...],
        supplemental_objects: tuple[ArtifactObject, ...] = (),
    ) -> str:
        """Calculate the deterministic fingerprint for requirements evidence."""
        digest = hashlib.sha256(f"requirements-v1:{version_id}".encode())
        digest.update(
            f":{artifact_object.id}:{artifact_object.checksum_sha256}".encode()
        )
        for message in comments:
            digest.update(f":{message.id}:".encode())
            digest.update(hashlib.sha256(message.body.encode()).digest())
        for item in supplemental_objects:
            digest.update(f":{item.id}:{item.checksum_sha256}".encode())
        return digest.hexdigest()

    @staticmethod
    def _require_stage(
        system: System, conversation: Conversation, output_kind: str
    ) -> None:
        """Require the lifecycle stage that owns the requested deliverable."""
        expected = deliverable_stage(output_kind)
        if (
            system.working_version_id != conversation.system_version_id
            or LifecycleStage(system.current_stage) is not expected
            or LifecycleStage(conversation.stage_key) is not expected
            or ConversationStatus(conversation.status) is not ConversationStatus.OPEN
        ):
            raise ConflictError("The requested lifecycle work is no longer current.")
