"""Load the exact approved artifact used by a Requirements-stage agent.

The service assembles the approved Context Package, prior baseline and correction
feedback used for generation. It rejects missing, stale or mismatched evidence before a
provider request is made.
"""

import hashlib
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.runtime.contracts import AIMessage, AISource
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.requirements.evidence_queries import (
    approved_input,
    deliverable_stage,
    latest_artifact_object,
    review_comments,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import ArtifactObject, Conversation, Message, System
from utils.v1.constant import DEFAULT_MAX_ARTIFACT_SIZE_BYTES
from utils.v1.enum import (
    ArtifactClassification,
    ConversationStatus,
    LifecycleStage,
)
from utils.v1.errors import ConflictError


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


@dataclass(frozen=True, slots=True)
class PriorEvidence:
    """Define the data and behavior for prior evidence."""

    artifact_id: UUID
    object_id: UUID
    checksum_sha256: str
    classification: ArtifactClassification
    source: AISource


class RequirementsEvidenceService:
    """Coordinate requirements evidence business operations."""

    @staticmethod
    async def load(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        storage: ArtifactStorage,
        *,
        artifact_kind: str,
        output_kind: str,
        supplemental_kinds: tuple[str, ...] = (),
    ) -> ApprovedEvidence:
        """Load and return requirements evidence."""
        scope = await ConversationScopeService.load_visible(
            session, principal, system_id, conversation_id=conversation_id
        )
        conversation = scope.conversation
        assert conversation is not None
        RequirementsEvidenceService._require_stage(
            scope.system, conversation, output_kind
        )
        artifact, artifact_object = await approved_input(
            session,
            system_id,
            conversation.system_version_id,
            artifact_kind,
        )
        comments = await review_comments(session, conversation_id)
        additional_rows = [
            await approved_input(
                session,
                system_id,
                conversation.system_version_id,
                kind,
            )
            for kind in supplemental_kinds
        ]
        fingerprint = RequirementsEvidenceService._fingerprint(
            conversation.system_version_id,
            artifact_object,
            comments,
            tuple(item[1] for item in additional_rows),
        )
        prior_row = await latest_artifact_object(
            session,
            system_id,
            conversation.system_version_id,
            output_kind,
        )
        await session.commit()
        data = await RequirementsEvidenceService._read(storage, artifact_object)
        additional_items: list[PriorEvidence] = []
        for item, item_object in additional_rows:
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
                        content=(
                            await RequirementsEvidenceService._read(
                                storage, item_object
                            )
                        ).decode("utf-8"),
                    ),
                )
            )
        additional = tuple(additional_items)
        prior = None
        if prior_row is not None:
            prior_artifact, prior_object = prior_row
            prior_data = await RequirementsEvidenceService._read(storage, prior_object)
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
                    content=prior_data.decode("utf-8"),
                ),
            )
        return ApprovedEvidence(
            system_version_id=conversation.system_version_id,
            artifact_id=artifact.id,
            object_id=artifact_object.id,
            checksum_sha256=artifact_object.checksum_sha256,
            classification=RequirementsEvidenceService._classification(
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
            source=AISource(
                artifact_id=artifact.id,
                display_name=artifact.original_filename or f"artifact-{artifact.id}",
                category=artifact_kind,
                media_type=artifact.media_type or "text/markdown",
                content=data.decode("utf-8"),
            ),
            review_messages=tuple(
                AIMessage(
                    role="user",
                    text=f"REVIEW COMMENT [{message.id}]\n{message.body}",
                )
                for message in comments
            ),
            prior=prior,
            additional=additional,
        )

    @staticmethod
    async def _read(
        storage: ArtifactStorage,
        artifact_object: ArtifactObject,
    ) -> bytes:
        """Read and return requirements evidence."""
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
        rank = {
            ArtifactClassification.INTERNAL: 0,
            ArtifactClassification.CONFIDENTIAL: 1,
            ArtifactClassification.RESTRICTED: 2,
        }
        return max(
            (primary, *(item.classification for item in additional)),
            key=rank.__getitem__,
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
        _, artifact_object = await approved_input(
            session, system_id, version_id, artifact_kind
        )
        comments = await review_comments(session, conversation_id)
        supplemental_objects: list[ArtifactObject] = []
        for kind in supplemental_kinds:
            supplemental_objects.append(
                (await approved_input(session, system_id, version_id, kind))[1]
            )
        return RequirementsEvidenceService._fingerprint(
            version_id, artifact_object, comments, tuple(supplemental_objects)
        )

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
