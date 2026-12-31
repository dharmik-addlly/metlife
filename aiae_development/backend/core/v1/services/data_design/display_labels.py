"""Store revision-specific diagram captions as audit events outside signed evidence.

Read captions against the current artifact checksum and lock its revision when
applying an owner edit.
"""

import json
import re
from contextlib import suppress
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.data_design.schemas import (
    DataSourceCatalog,
    MappingFeasibilityDesign,
)
from core.v1.services.lifecycle.evidence_queries import latest_artifact_object
from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
from core.v1.services.source.artifact_service import ArtifactService
from core.v1.services.system.version_lock_service import SystemVersionLockService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import (
    Approval,
    ApprovalInput,
    ArtifactObject,
    AuditEvent,
    Execution,
)
from utils.v1.constant import EVENT_DATA_DESIGN_ARTIFACT_CREATED
from utils.v1.enum import ArtifactStorageStatus
from utils.v1.errors import ConflictError, NotFoundError
from utils.v1.section_access import require_section_editor

_EVENT = "data_flow_label_changed"


class FlowLabelEdit(BaseModel):
    """Validate the selected diagram item, expected caption and new display text."""

    model_config = ConfigDict(extra="forbid")
    key: str = Field(pattern=r"^(STEP-[0-9]{3}|workflow-[0-9]{1,6})$")
    expected: str = Field(max_length=200)
    label: str = Field(min_length=1, max_length=160)

    @field_validator("label")
    @classmethod
    def caption(cls, value: str) -> str:
        """Trim a printable single-line label before persisting it."""
        if not value.strip() or not value.isprintable():
            raise ValueError("Enter a single-line diagram label.")
        return value.strip()


def caption_request(text: str) -> tuple[str, str] | None:
    """Recognize a standalone, quoted diagram rename."""
    match = re.fullmatch(
        r"""(?:please +)?rename +(?:the +)?(?:(?:data +flow|diagram) +)?"""
        r"""(?:(?:label|step|workflow) +)?["“]([^"“”\r\n]+)["”] +to +"""
        r"""["“]([^"“”\r\n]+)["”](?: +without modifying any existing business """
        r"""logic or workflow connections)?[.!]?""",
        text.strip(),
        re.IGNORECASE,
    )
    if match and 0 < len(match[2].strip()) <= 160 and match[2].isprintable():
        return match[1], match[2].strip()
    return None


def caption_names(graph: dict) -> dict[str, str]:
    """Resolve stored labels by immutable step ID or exact-version workflow index."""
    names = {s["step_id"]: s["name"] for s in graph["steps"]}
    names.update(
        {
            f"workflow-{i}": w["label"]
            for i, w in enumerate(graph.get("workflows") or [])
        }
    )
    names.update(graph.get("display_labels", {}))
    return names


async def flow_for_display(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
    storage: ArtifactStorage,
) -> dict:
    """Read the governed graph and apply the labels for its exact stored bytes."""
    row = await ArtifactService._visible_artifact_row(
        session, principal, system_id, artifact_id
    )
    if (
        not row
        or row[0].kind != "data_flow_design"
        or row[2].storage_status != ArtifactStorageStatus.AVAILABLE
    ):
        raise NotFoundError("Data flow not found.")
    graph = json.loads(await ArtifactEvidenceService.read_verified(storage, row[2]))
    rows = await session.scalars(
        select(AuditEvent.details)
        .where(
            AuditEvent.system_id == system_id,
            AuditEvent.subject_id == artifact_id,
            AuditEvent.event_type == _EVENT,
        )
        .order_by(AuditEvent.occurred_at, AuditEvent.id)
    )
    graph["display_labels"] = {
        item["key"]: item["label"]
        for item in rows
        if item["sha256"] == row[2].checksum_sha256
    }
    return graph


async def rename_flow_label(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
    payload: FlowLabelEdit,
    correlation_id: UUID,
    storage: ArtifactStorage,
    *,
    commit: bool = True,
) -> dict[str, str]:
    """Serialize a caption change against the current version and record the editor."""
    scope = await ConversationScopeService.load_visible(session, principal, system_id)
    require_section_editor(scope, principal, "data_flow_design")
    await SystemVersionLockService.lock_exact(session, system_id, scope.version.id)
    latest = await latest_artifact_object(
        session, system_id, scope.version.id, "data_flow_design"
    )
    if not latest or latest[0].id != artifact_id:
        raise ConflictError("Open the latest data flow to rename a label.")
    graph = await flow_for_display(session, principal, system_id, artifact_id, storage)
    names = caption_names(graph)
    if payload.key not in names:
        raise NotFoundError("The selected diagram item no longer exists.")
    current = names[payload.key]
    if current != payload.label:
        if current != payload.expected:
            raise ConflictError("The diagram label changed. Reopen it before renaming.")
        session.add(
            AuditEvent(
                workspace_id=principal.workspace_id,
                system_id=system_id,
                user_id=principal.user_id,
                subject_id=artifact_id,
                subject_type="data_flow_design",
                correlation_id=correlation_id,
                event_type=_EVENT,
                details={
                    "key": payload.key,
                    "before": current,
                    "label": payload.label,
                    "sha256": latest[1].checksum_sha256,
                },
            )
        )
        if commit:
            await session.commit()
        else:
            await session.flush()
    return {"key": payload.key, "label": payload.label}


async def _legacy_field_references(
    session: AsyncSession,
    storage: ArtifactStorage,
    system_id: UUID,
    artifact_id: UUID,
    kind: str,
    obj: ArtifactObject,
) -> dict:
    """Derive an older index from the selected revision and its pinned catalog only."""
    raw = await ArtifactEvidenceService.read_verified(storage, obj)
    if kind == "data_source_catalog":
        return (
            DataSourceCatalog.model_validate_json(raw).field_references().model_dump()
        )
    pins = (
        await session.execute(
            select(ApprovalInput.artifact_id, ApprovalInput.input_hash, ArtifactObject)
            .select_from(ApprovalInput)
            .join(Approval, Approval.id == ApprovalInput.approval_id)
            .outerjoin(
                ArtifactObject, ArtifactObject.id == ApprovalInput.artifact_object_id
            )
            .where(
                Approval.system_id == system_id,
                Approval.subject_id == artifact_id,
                ApprovalInput.input_role == "data_source_catalog",
            )
            .distinct()
        )
    ).all()
    catalog = None
    if len({(artifact, digest) for artifact, digest, _ in pins}) == 1 and all(
        obj is not None
        and obj.artifact_id == artifact
        and obj.checksum_sha256 == digest
        and obj.storage_status == ArtifactStorageStatus.AVAILABLE
        for artifact, digest, obj in pins
    ):
        content = await ArtifactEvidenceService.read_verified(storage, pins[0][2])
        with suppress(ValidationError):
            catalog = DataSourceCatalog.model_validate_json(content)
    return (
        MappingFeasibilityDesign.model_validate_json(raw)
        .field_references(catalog)
        .model_dump()
    )


async def design_checks(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
    storage: ArtifactStorage,
) -> dict:
    """Return the saved check groups for the artifact the caller may currently read."""
    row = await ArtifactService._visible_artifact_row(
        session, principal, system_id, artifact_id
    )
    if (
        not row
        or row[0].kind
        not in {
            "data_source_catalog",
            "data_mapping_feasibility",
            "data_flow_design",
            "entity_relationship_design",
            "architecture_design",
        }
        or row[2].storage_status != ArtifactStorageStatus.AVAILABLE
    ):
        raise NotFoundError("Design artifact not found.")
    references = {}
    if row[0].kind == "architecture_design":
        from core.v1.services.delivery_stages.architecture_review import (
            architecture_check_summary,
        )

        input_hash = await session.scalar(
            select(Execution.input_hash).where(
                Execution.system_id == system_id,
                Execution.output_artifact_id == artifact_id,
            )
        )
        groups = (
            await architecture_check_summary(
                storage,
                row[0].introduced_in_version_id,
                input_hash,
                row[2].checksum_sha256,
            )
            if input_hash
            else []
        )
    else:
        details = await session.scalar(
            select(AuditEvent.details).where(
                AuditEvent.system_id == system_id,
                AuditEvent.subject_id == artifact_id,
                AuditEvent.event_type == EVENT_DATA_DESIGN_ARTIFACT_CREATED,
            )
        )
        groups = (
            details.get("design_check_groups", [])
            if details and details.get("artifact_sha256") == row[2].checksum_sha256
            else []
        )
        if row[0].kind in {"data_source_catalog", "data_mapping_feasibility"}:
            saved = None
            if details and details.get("artifact_sha256") == row[2].checksum_sha256:
                saved = details.get("field_references")
            if saved is None:
                # Unknown historical schemas still have their original check groups.
                with suppress(ValidationError):
                    saved = await _legacy_field_references(
                        session, storage, system_id, artifact_id, row[0].kind, row[2]
                    )
            references = {"field_references": saved}
    return {
        **references,
        "groups": [
            {"items": g["items"], "check": g["check"], "reused": g["reused"]}
            for g in groups
        ],
    }
