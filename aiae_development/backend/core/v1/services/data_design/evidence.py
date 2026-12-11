"""Assemble exact evidence for Data Design generation.

The service binds every generation to approved lifecycle artifacts, the generated
source inventory, immutable uploaded objects, review feedback and an input fingerprint.
"""

import hashlib
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AISource
from core.v1.services.agents.runtime.progress import ProgressReporter
from core.v1.services.context.source_context_builder import (
    SourceContext,
    SourceContextBuilder,
    SourceFingerprintState,
)
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.lifecycle.decision_context import load_decision_messages
from core.v1.services.lifecycle.evidence_queries import (
    latest_artifact_object,
    require_approved_artifacts,
)
from core.v1.services.lifecycle.execution_service import ExecutionService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.data_design import DataDesignStep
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
    MessageKind,
    MessageSenderType,
)
from utils.v1.errors import ConflictError


@dataclass(frozen=True, slots=True)
class EvidenceItem:
    """Identify and expose one immutable artifact used for generation."""

    artifact_id: UUID
    object_id: UUID
    checksum_sha256: str
    source: AISource


@dataclass(frozen=True, slots=True)
class DataDesignEvidence:
    """Hold exact artifacts, uploaded sources and reviewer feedback."""

    system_version_id: UUID
    classification: ArtifactClassification
    fingerprint: str
    inputs: tuple[EvidenceItem, ...]
    raw_context: SourceContext | None
    review_messages: tuple[AIMessage, ...]
    prior: EvidenceItem | None
    source_artifact_ids: list[UUID] | None = None
    decision_messages: tuple[AIMessage, ...] = ()

    @property
    def generation_messages(self) -> tuple[AIMessage, ...]:
        """Supply prior decisions separately from feedback on this artifact."""
        return (*self.decision_messages, *self.review_messages)


class DataDesignEvidenceService:
    """Load and fingerprint the complete evidence for one Data Design step."""

    @staticmethod
    async def load(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        storage: ArtifactStorage,
        *,
        step: DataDesignStep,
        input_kinds: tuple[str, ...],
        output_kind: str,
        progress: ProgressReporter | None = None,
        source_artifact_ids: list[UUID] | None = None,
    ) -> DataDesignEvidence:
        """Load stage inputs and original documents for a generation attempt."""
        scope = await ConversationScopeService.load_visible(
            session, principal, system_id, conversation_id=conversation_id
        )
        conversation = scope.conversation
        assert conversation is not None
        DataDesignEvidenceService.require_current(scope.system, conversation)
        from core.v1.services.data_design.specs import SPECS

        order = tuple(SPECS)
        prior_kinds = tuple(
            dict.fromkeys(
                kind
                for prior_step in order[: order.index(step)]
                for kind in (*SPECS[prior_step].input_kinds, SPECS[prior_step].kind)
            )
        )
        required_kinds = tuple(dict.fromkeys((*prior_kinds, *input_kinds)))
        rows_by_kind = await DataDesignEvidenceService._input_rows(
            session,
            system_id,
            conversation.system_version_id,
            conversation_id,
            required_kinds,
        )
        await DataDesignEvidenceService._require_lineage_fresh(
            session,
            system_id,
            conversation.system_version_id,
            conversation_id,
            step,
            rows_by_kind,
        )
        rows = [rows_by_kind[kind] for kind in input_kinds]
        comments = await DataDesignEvidenceService._comments(
            session, conversation_id, step
        )
        prior_row = await latest_artifact_object(
            session, system_id, conversation.system_version_id, output_kind
        )
        catalog = (
            prior_row
            if step is DataDesignStep.SOURCES
            else rows_by_kind.get("data_source_catalog")
        )
        if source_artifact_ids is None and catalog is not None:
            source_artifact_ids = await DataDesignEvidenceService.selected_source_ids(
                session, system_id, conversation.system_version_id, catalog[0].id
            )
        # Snapshot answers for this run without invalidating prior approval lineage.
        decision_messages = await load_decision_messages(
            session, system_id, conversation.system_version_id
        )
        await session.commit()
        raw_context = await SourceContextBuilder().build(
            session,
            principal,
            system_id,
            conversation.system_version_id,
            storage,
            source_artifact_ids,
            large_corpus=True,
            include_message_sources=False,
            progress=progress,
            progress_stage="data_mapping"
            if step is DataDesignStep.SOURCES
            else f"data_{step.value}",
        )
        inputs = tuple(
            [await DataDesignEvidenceService._item(storage, *row) for row in rows]
        )
        prior = (
            await DataDesignEvidenceService._item(storage, *prior_row)
            if prior_row is not None
            else None
        )
        classification = ArtifactClassification.most_restrictive(
            *(ArtifactClassification(row[0].classification) for row in rows),
            *((raw_context.classification,) if raw_context is not None else ()),
        )
        fingerprint = DataDesignEvidenceService._fingerprint(
            conversation.system_version_id,
            step,
            inputs,
            raw_context,
            comments,
        )
        return DataDesignEvidence(
            system_version_id=conversation.system_version_id,
            classification=classification,
            fingerprint=fingerprint,
            inputs=inputs,
            raw_context=raw_context,
            review_messages=tuple(
                AIMessage(
                    role="user",
                    text=render_prompt(
                        "data_design/evidence_messages",
                        "review_comment",
                        id=f"{item.id}",
                        body=f"{item.body}",
                    ),
                )
                for item in comments
            ),
            prior=prior,
            source_artifact_ids=source_artifact_ids,
            decision_messages=decision_messages,
        )

    @staticmethod
    async def selected_source_ids(
        session: AsyncSession,
        system_id: UUID,
        version_id: UUID,
        catalog_id: UUID,
    ) -> list[UUID] | None:
        """Read the selection used by the exact saved source inventory."""
        selection = await session.scalar(
            select(Execution.source_selection_text).where(
                Execution.system_id == system_id,
                Execution.system_version_id == version_id,
                Execution.output_artifact_id == catalog_id,
                Execution.run_type == "data_source_catalog",
                Execution.status == "succeeded",
            )
        )
        # Older inventory runs recorded a comma-separated list of all evidence.
        if selection is None or "," in selection:
            return None
        return ExecutionService.decode_source_selection(selection)

    @staticmethod
    async def current_fingerprint(
        session: AsyncSession,
        system_id: UUID,
        version_id: UUID,
        conversation_id: UUID,
        *,
        step: DataDesignStep,
        input_kinds: tuple[str, ...],
        rows_by_kind: dict[str, tuple[Artifact, ArtifactObject]] | None = None,
        source_state: SourceFingerprintState | None = None,
        source_artifact_ids: list[UUID] | None = None,
    ) -> str:
        """Recalculate the fingerprint while persistence holds the version lock."""
        if rows_by_kind is None:
            rows_by_kind = await DataDesignEvidenceService._input_rows(
                session, system_id, version_id, conversation_id, input_kinds
            )
        rows = [rows_by_kind[kind] for kind in input_kinds]
        inputs = tuple(
            EvidenceItem(
                artifact_id=artifact.id,
                object_id=obj.id,
                checksum_sha256=obj.checksum_sha256,
                source=AISource(
                    artifact_id=artifact.id,
                    display_name="fingerprint-only",
                    category=kind,
                    media_type="application/octet-stream",
                    content="",
                ),
            )
            for kind, (artifact, obj) in zip(input_kinds, rows, strict=True)
        )
        comments = await DataDesignEvidenceService._comments(
            session, conversation_id, step
        )
        if source_state is None:
            if source_artifact_ids is None and step is not DataDesignStep.SOURCES:
                catalog = rows_by_kind.get(
                    "data_source_catalog"
                ) or await latest_artifact_object(
                    session, system_id, version_id, "data_source_catalog"
                )
                if catalog is not None:
                    source_artifact_ids = (
                        await DataDesignEvidenceService.selected_source_ids(
                            session, system_id, version_id, catalog[0].id
                        )
                    )
            source_state = await SourceContextBuilder().load_fingerprint_state(
                session,
                system_id,
                version_id,
                source_artifact_ids,
                include_message_sources=False,
            )
        raw_context = SourceContext(
            system_version_id=version_id,
            state_hash=source_state.state_hash,
            selected_artifact_ids=source_state.selected_artifact_ids,
            sources=(),
            sources_used=(),
            sources_skipped=(),
            classification=ArtifactClassification.INTERNAL,
            object_identities=(),
        )
        return DataDesignEvidenceService._fingerprint(
            version_id, step, inputs, raw_context, comments
        )

    @staticmethod
    async def _item(
        storage: ArtifactStorage,
        artifact: Artifact,
        artifact_object: ArtifactObject,
    ) -> EvidenceItem:
        """Read and verify one artifact object before exposing it to the provider."""
        data = bytearray()
        async for chunk in storage.stream(artifact_object.object_key):
            data.extend(chunk)
            if len(data) > DEFAULT_MAX_ARTIFACT_SIZE_BYTES:
                raise ConflictError("Data Design evidence exceeds the allowed size.")
        if (
            len(data) != artifact_object.size_bytes
            or hashlib.sha256(data).hexdigest() != artifact_object.checksum_sha256
        ):
            raise ConflictError("Data Design evidence does not match its record.")
        return EvidenceItem(
            artifact_id=artifact.id,
            object_id=artifact_object.id,
            checksum_sha256=artifact_object.checksum_sha256,
            source=AISource(
                artifact_id=artifact.id,
                display_name=artifact.original_filename or f"artifact-{artifact.id}",
                category=artifact.kind,
                media_type=artifact.media_type or "application/octet-stream",
                content=data.decode("utf-8"),
            ),
        )

    @staticmethod
    async def _input_rows(
        session: AsyncSession,
        system_id: UUID,
        version_id: UUID,
        conversation_id: UUID,
        kinds: tuple[str, ...],
    ) -> dict[str, tuple[Artifact, ArtifactObject]]:
        """Fetch latest exact-version inputs and approvals in bounded queries."""
        if not kinds:
            return {}
        latest_object_id = (
            select(ArtifactObject.id)
            .where(ArtifactObject.artifact_id == Artifact.id)
            .order_by(ArtifactObject.created_at.desc(), ArtifactObject.id.desc())
            .limit(1)
            .correlate(Artifact)
            .scalar_subquery()
        )
        ranked = (
            select(
                Artifact.id.label("artifact_id"),
                ArtifactObject.id.label("object_id"),
                func.row_number()
                .over(
                    partition_by=Artifact.kind,
                    order_by=(Artifact.artifact_revision.desc(), Artifact.id.desc()),
                )
                .label("rank"),
            )
            .join(ArtifactObject, ArtifactObject.id == latest_object_id)
            .where(
                Artifact.system_id == system_id,
                Artifact.introduced_in_version_id == version_id,
                Artifact.kind.in_(kinds),
            )
            .subquery()
        )
        rows = {
            artifact.kind: (artifact, obj)
            for artifact, obj in (
                await session.execute(
                    select(Artifact, ArtifactObject)
                    .join(ranked, ranked.c.artifact_id == Artifact.id)
                    .join(ArtifactObject, ArtifactObject.id == ranked.c.object_id)
                    .where(ranked.c.rank == 1)
                )
            )
        }
        for kind in kinds:
            if kind not in rows:
                raise ConflictError(f"No {kind.replace('_', ' ')} is available.")
        await require_approved_artifacts(
            session,
            system_id,
            version_id,
            [
                artifact
                for kind, (artifact, _) in rows.items()
                if kind != "data_source_catalog"
            ],
        )
        for kind, (artifact, _) in rows.items():
            if kind == "data_source_catalog":
                execution = await session.scalar(
                    select(Execution.id).where(
                        Execution.system_id == system_id,
                        Execution.system_version_id == version_id,
                        Execution.thread_id == str(conversation_id),
                        Execution.run_type == kind,
                        Execution.output_artifact_id == artifact.id,
                        Execution.status == "succeeded",
                    )
                )
                if execution is None:
                    raise ConflictError(
                        "The source catalog is not a completed generation."
                    )
        return rows

    @staticmethod
    async def _comments(
        session: AsyncSession,
        conversation_id: UUID,
        step: DataDesignStep,
    ) -> tuple[Message, ...]:
        """Load only review feedback addressed to the current Data Design step."""
        prefix = f"[data_design:{step.value}] "
        return tuple(
            await session.scalars(
                select(Message)
                .where(
                    Message.conversation_id == conversation_id,
                    Message.sender_type == MessageSenderType.USER,
                    Message.message_kind == MessageKind.COMMENT,
                    Message.body.startswith(prefix),
                )
                .order_by(Message.sequence_no)
            )
        )

    @staticmethod
    async def _require_lineage_fresh(
        session: AsyncSession,
        system_id: UUID,
        version_id: UUID,
        conversation_id: UUID,
        current_step: DataDesignStep,
        rows_by_kind: dict[str, tuple[Artifact, ArtifactObject]],
    ) -> None:
        """Reject any stale approved Data Design input in the dependency chain."""
        from core.v1.services.data_design.specs import SPECS

        order = (
            DataDesignStep.SOURCES,
            DataDesignStep.MAPPING,
            DataDesignStep.FLOW,
            DataDesignStep.MODEL,
        )
        prior_steps = order[: order.index(current_step)]
        source_state = None
        if prior_steps:
            catalog = rows_by_kind["data_source_catalog"][0]
            selected_ids = await DataDesignEvidenceService.selected_source_ids(
                session, system_id, version_id, catalog.id
            )
            source_state = await SourceContextBuilder().load_fingerprint_state(
                session,
                system_id,
                version_id,
                selected_ids,
                include_message_sources=False,
            )
        for prior_step in prior_steps:
            spec = SPECS[prior_step]
            artifact, _ = rows_by_kind[spec.kind]
            if prior_step is DataDesignStep.SOURCES:
                stored = set(
                    await session.scalars(
                        select(Execution.input_hash).where(
                            Execution.system_id == system_id,
                            Execution.system_version_id == version_id,
                            Execution.thread_id == str(conversation_id),
                            Execution.run_type == spec.kind,
                            Execution.output_artifact_id == artifact.id,
                            Execution.status == "succeeded",
                        )
                    )
                )
            else:
                stored = set(
                    await session.scalars(
                        select(Approval.input_fingerprint).where(
                            Approval.system_id == system_id,
                            Approval.system_version_id == version_id,
                            Approval.subject_id == artifact.id,
                            Approval.status == "approved",
                            Approval.invalidated_at.is_(None),
                            Approval.superseded_by_id.is_(None),
                        )
                    )
                )
            current = await DataDesignEvidenceService.current_fingerprint(
                session,
                system_id,
                version_id,
                conversation_id,
                step=prior_step,
                input_kinds=spec.input_kinds,
                rows_by_kind=rows_by_kind,
                source_state=source_state,
            )
            if stored != {current}:
                raise ConflictError(
                    f"{spec.progress_name.title()} inputs have changed."
                )

    @staticmethod
    def _fingerprint(
        version_id: UUID,
        step: DataDesignStep,
        inputs: tuple[EvidenceItem, ...],
        raw_context: SourceContext | None,
        comments: tuple[Message, ...],
    ) -> str:
        """Hash all exact artifact, source and feedback identities deterministically."""
        digest = hashlib.sha256(f"data-design-v1:{version_id}:{step.value}".encode())
        for item in inputs:
            digest.update(f":{item.object_id}:{item.checksum_sha256}".encode())
        if raw_context is not None:
            digest.update(f":sources:{raw_context.state_hash}".encode())
        for item in comments:
            digest.update(
                f":{item.id}:{hashlib.sha256(item.body.encode()).hexdigest()}".encode()
            )
        return digest.hexdigest()

    @staticmethod
    def require_current(system: System, conversation: Conversation) -> None:
        """Reject stale versions, stages and resolved Data Design conversations."""
        if (
            system.working_version_id != conversation.system_version_id
            or LifecycleStage(system.current_stage) is not LifecycleStage.DATA_DESIGN
            or LifecycleStage(conversation.stage_key) is not LifecycleStage.DATA_DESIGN
            or ConversationStatus(conversation.status) is not ConversationStatus.OPEN
        ):
            raise ConflictError("Data Design work is no longer current.")


__all__ = ["DataDesignEvidence", "DataDesignEvidenceService", "EvidenceItem"]
