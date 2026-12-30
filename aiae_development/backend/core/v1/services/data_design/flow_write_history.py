"""Recover a previously verified ER creation field for subsequent flow revisions."""

import hashlib
import json
from collections.abc import Callable
from dataclasses import replace
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.data_design.evidence import (
    DataDesignEvidence,
    DataDesignEvidenceService,
)
from core.v1.services.data_design.model_integrity import (
    GeneratedCreationField,
    creation_issues,
)
from core.v1.services.data_design.rendering import (
    DataDesignRenderer,
    ModelValidationError,
)
from core.v1.services.data_design.schemas import (
    DataFlowDesign,
    EntityRelationshipDesign,
)
from core.v1.services.data_design.specs import FLOW_SPEC, MODEL_SPEC
from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json
from model.api.v1.data_design import DataDesignStep
from model.database.v1 import Approval, Artifact, ArtifactObject, Execution
from utils.v1.enum import ArtifactStorageStatus
from utils.v1.errors import ConflictError, NotFoundError


def _verified_change(
    model: EntityRelationshipDesign,
    catalog: dict,
    mapping: dict,
    parent: DataFlowDesign,
    corrected: DataFlowDesign,
    current: DataFlowDesign,
) -> GeneratedCreationField | None:
    """Verify the original gap, the recorded correction, and its current owner."""
    approved = {
        e["entity_id"]: {f["name"] for f in e["fields"]}
        for e in mapping["target_entities"]
    }
    for graph in (parent, corrected, current):
        if graph.business_flow() is not graph:
            return None
        DataDesignRenderer.check_application_writes(
            model, catalog, mapping, graph.model_dump()
        )
    gaps = creation_issues(model, parent, approved)
    if len(gaps) != 1 or not (change := gaps[0].generated_write):
        return None
    for graph, published_correction in ((corrected, True), (current, False)):
        probe = graph.model_copy(deep=True)
        writes = [
            w
            for step in probe.steps
            if step.step_id == change.step_id
            for w in step.record_writes
            if w.entity_id == change.entity_id
        ]
        if len(writes) != 1 or writes[0].operation != "create":
            return None
        count = writes[0].fields.count(change.field)
        if count > 1 or (published_correction and count != 1):
            return None
        if count:
            if creation_issues(model, graph, approved):
                return None
            # The key may already be present after a successful correction. Prove
            # that removing this one value recreates the same typed ER diagnostic.
            writes[0].fields.remove(change.field)
        issues = creation_issues(model, probe, approved)
        if len(issues) != 1 or issues[0].generated_write != change:
            return None
    return change


async def recover_generated_write(
    session: AsyncSession,
    system_id: UUID,
    conversation_id: UUID,
    evidence: DataDesignEvidence,
    storage: ArtifactStorage,
    checkpoint_key: Callable[[DataDesignEvidence, UUID], str],
) -> GeneratedCreationField | None:
    """Read the original ER checkpoint only for an exact local flow lineage."""
    if evidence.prior is None or evidence.previous_mapping:
        return None
    scope = (
        Execution.system_id == system_id,
        Execution.system_version_id == evidence.system_version_id,
        Execution.thread_id == str(conversation_id),
        Execution.step_key == "generate",
    )
    # A later ER decision supersedes every earlier diagnostic.
    er = await session.scalar(
        select(Execution)
        .where(*scope, Execution.run_type == MODEL_SPEC.kind)
        .order_by(Execution.started_at.desc(), Execution.id.desc())
        .limit(1)
    )
    if not er or (
        er.status != "failed"
        or er.error_code != "execution_blocked"
        or er.prompt_version != MODEL_SPEC.prompt_version
        or not er.completed_at
        or not er.source_selection_text
    ):
        return None
    try:
        ids = tuple(UUID(i) for i in er.source_selection_text.split(","))
        parent_id = ids[MODEL_SPEC.input_kinds.index(FLOW_SPEC.kind)]
    except IndexError, ValueError:
        return None
    raw_ids = (
        [i.artifact_id for i in evidence.raw_context.object_identities]
        if evidence.raw_context
        else []
    )
    inputs = {i.source.category: i for i in evidence.inputs}
    pinned = {k: i.artifact_id for k, i in inputs.items()} | {FLOW_SPEC.kind: parent_id}
    if list(ids) != [*(pinned.get(k) for k in MODEL_SPEC.input_kinds), *raw_ids]:
        return None
    flow_selection = ",".join(
        map(str, [*(i.artifact_id for i in evidence.inputs), *raw_ids])
    )
    prior_revision = (
        select(Artifact.artifact_revision)
        .join(Execution, Execution.output_artifact_id == Artifact.id)
        .where(
            *scope,
            Execution.run_type == FLOW_SPEC.kind,
            Execution.status == "succeeded",
            Execution.source_selection_text == flow_selection,
            Artifact.id == evidence.prior.artifact_id,
            Artifact.kind == FLOW_SPEC.kind,
        )
        .correlate(None)
        .scalar_subquery()
    )
    # A correction must have been published by this same blocked command on the
    # next flow revision, before or at the prior revision being edited.
    repaired = (
        await session.execute(
            select(Artifact, ArtifactObject)
            .join(Execution, Execution.output_artifact_id == Artifact.id)
            .join(ArtifactObject, ArtifactObject.artifact_id == Artifact.id)
            .where(
                *scope,
                Execution.run_type == FLOW_SPEC.kind,
                Execution.status == "succeeded",
                Execution.correlation_id == er.correlation_id,
                Execution.started_at >= er.completed_at,
                Execution.source_selection_text == flow_selection,
                Artifact.kind == FLOW_SPEC.kind,
                Artifact.artifact_revision <= prior_revision,
                ArtifactObject.storage_status == ArtifactStorageStatus.AVAILABLE,
            )
        )
    ).all()
    if len(repaired) != 1:
        return None
    repaired_artifact, repaired_object = repaired[0]
    parents = (
        (
            await session.execute(
                select(Artifact, ArtifactObject)
                .join(Approval, Approval.subject_id == Artifact.id)
                .join(ArtifactObject, ArtifactObject.artifact_id == Artifact.id)
                .where(
                    Artifact.id == parent_id,
                    Artifact.system_id == system_id,
                    Artifact.introduced_in_version_id == evidence.system_version_id,
                    Artifact.kind == FLOW_SPEC.kind,
                    Artifact.artifact_revision
                    == repaired_artifact.artifact_revision - 1,
                    Approval.system_id == system_id,
                    Approval.system_version_id == evidence.system_version_id,
                    Approval.gate_key == FLOW_SPEC.gate_key,
                    Approval.status.in_(("approved", "invalidated")),
                    Approval.decided_at <= er.started_at,
                    or_(
                        Approval.invalidated_at.is_(None),
                        Approval.invalidated_at >= er.started_at,
                    ),
                    ArtifactObject.checksum_sha256 == Approval.subject_hash,
                    ArtifactObject.storage_status == ArtifactStorageStatus.AVAILABLE,
                )
            )
        )
        .unique()
        .all()
    )
    if len(parents) != 1:
        return None
    try:
        artifact, obj = parents[0]
        text = (await ArtifactEvidenceService.read_verified(storage, obj)).decode()
        parent = DataDesignEvidenceService._item(artifact, obj, text)
        inputs[FLOW_SPEC.kind] = parent
        ordered = tuple(inputs[k] for k in MODEL_SPEC.input_kinds)
        # Only fresh ER drafts have this fingerprint. Owner feedback on the
        # current flow is retained by the caller and never reused as ER evidence.
        fingerprint = DataDesignEvidenceService._fingerprint(
            evidence.system_version_id,
            DataDesignStep.MODEL,
            ordered,
            evidence.raw_context,
            (),
        )
        if fingerprint != er.input_hash:
            return None
        historical = replace(
            evidence,
            inputs=ordered,
            fingerprint=fingerprint,
            prior=None,
            generated_write=None,
            flow_repair_messages=(),
            review_messages=(),
        )
        saved = await read_json(
            storage, checkpoint_key(historical, er.correlation_id), 5_000_000
        )
        if not saved:
            return None
        model = EntityRelationshipDesign.model_validate(saved["output"])
        if (
            model.mapping_blockers
            or model.unresolved_questions
            or hashlib.sha256(model.model_dump_json().encode()).hexdigest()
            != saved["response_hash"]
        ):
            return None
        repaired_text = await ArtifactEvidenceService.read_verified(
            storage, repaired_object
        )
        return _verified_change(
            model,
            json.loads(inputs["data_source_catalog"].source.content),
            json.loads(inputs["data_mapping_feasibility"].source.content),
            DataFlowDesign.model_validate_json(text),
            DataFlowDesign.model_validate_json(repaired_text),
            DataFlowDesign.model_validate_json(evidence.prior.source.content),
        )
    except (
        KeyError,
        TypeError,
        ValueError,
        ConflictError,
        ModelValidationError,
        NotFoundError,
    ):
        return None
