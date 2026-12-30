"""Recover a previously verified ER creation field for subsequent flow revisions.

Check the stored artifact identities, field contract and writer history before
carrying forward a generated key.
"""

import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import replace
from uuid import UUID

from sqlalchemy import String, cast, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.runtime.decision_evidence import (
    question_key,
)
from core.v1.services.data_design.evidence import (
    DataDesignEvidence,
    DataDesignEvidenceService,
)
from core.v1.services.data_design.flow_key_contract import (
    accepts_feedback,
    published_contract,
)
from core.v1.services.data_design.model_integrity import (
    FlowRevisionRequired,
    GeneratedCreationField,
    VerifiedERWrite,
    apply_generated_write,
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
from core.v1.services.lifecycle.decision_context import load_decision_messages
from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
from core.v1.services.lifecycle.review_draft import (
    MODEL_QUESTIONS_PENDING,
    RECHECK_FLOW,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json
from model.api.v1.data_design import DataDesignStep
from model.database.v1 import AgentRun, Approval, Artifact, ArtifactObject, Execution
from utils.v1.enum import ArtifactStorageStatus
from utils.v1.errors import ConflictError, NotFoundError


async def _question_revision(
    session: AsyncSession,
    conversation_id: UUID,
    er: Execution,
    published_id: UUID,
    storage: ArtifactStorage,
) -> tuple[EntityRelationshipDesign, str] | None:
    """Read the exact question draft the owner was answering, never a Flow edit."""
    request = AgentRun.request_payload
    other_decision = (
        select(Approval.id)
        .where(
            Approval.subject_id == published_id,
            or_(
                Approval.status.in_(("approved", "invalidated", "rejected")),
                (Approval.status == "changes_requested")
                & Approval.comment.is_distinct_from(RECHECK_FLOW),
            ),
        )
        .correlate(None)
        .exists()
    )
    row = (
        (
            await session.execute(
                select(ArtifactObject, Approval.comment)
                .join(Artifact, Artifact.id == ArtifactObject.artifact_id)
                .join(Approval, Approval.subject_id == Artifact.id)
                .join(
                    AgentRun,
                    request["artifact_id"].as_string() == cast(Artifact.id, String),
                )
                .where(
                    AgentRun.correlation_id == er.correlation_id,
                    AgentRun.conversation_id == conversation_id,
                    AgentRun.system_id == er.system_id,
                    AgentRun.system_version_id == er.system_version_id,
                    AgentRun.action == "decide_data_design",
                    request["step"].as_string() == "model",
                    request["decision"].as_string() == "request_changes",
                    request["revise_after_request"].as_boolean().is_(True),
                    Artifact.system_id == er.system_id,
                    Artifact.introduced_in_version_id == er.system_version_id,
                    Artifact.kind == MODEL_SPEC.kind,
                    Approval.gate_key == MODEL_SPEC.gate_key,
                    Approval.system_id == er.system_id,
                    Approval.system_version_id == er.system_version_id,
                    Approval.scope_text == MODEL_QUESTIONS_PENDING,
                    Approval.status == "changes_requested",
                    Approval.comment == request["comment"].as_string(),
                    Approval.decided_at <= er.started_at,
                    ArtifactObject.storage_status == ArtifactStorageStatus.AVAILABLE,
                    ArtifactObject.checksum_sha256 == Approval.subject_hash,
                    ~other_decision,
                )
            )
        )
        .unique()
        .one_or_none()
    )
    if row is None:
        return None
    obj, comment = row
    return EntityRelationshipDesign.model_validate_json(
        await ArtifactEvidenceService.read_verified(storage, obj)
    ), comment


def _verified_change(
    model: EntityRelationshipDesign,
    catalog: dict,
    mapping: dict,
    parent: DataFlowDesign,
    corrected: DataFlowDesign,
    current: DataFlowDesign,
    *,
    require_current: bool = False,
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
    for graph, published_correction in ((corrected, True), (current, require_current)):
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


def _unintended_removal(
    model: EntityRelationshipDesign,
    catalog: dict,
    mapping: dict,
    parent: DataFlowDesign,
    candidate: DataFlowDesign,
    proof: VerifiedERWrite,
    comment: str,
    answers: tuple[tuple[str, str], ...],
    diagnosis: str | None,
) -> GeneratedCreationField | None:
    """Keep the approved create when the owner answered a separately scoped question."""
    change = proof.change
    if len(model.unresolved_questions) != 1:
        return None
    question = model.unresolved_questions[0]
    answer = next(
        (a for q, a in answers if question_key(q) == question_key(question)), None
    )
    owner_ids = set(re.findall(r"\bENT-\d{3}\b", comment))
    question_ids = set(re.findall(r"\bENT-\d{3}\b", question))
    if (
        not answer
        or not owner_ids
        or not owner_ids <= question_ids
        or not question_ids <= {e.entity_id for e in model.entities}
        or change.entity_id in question_ids
    ):
        return None
    feedback = " ".join((question, answer, comment)).casefold()
    if any(
        key.casefold() in feedback
        for key in (change.field, change.step_id, change.source_id, change.entity_id)
    ):
        return None
    corrected = apply_generated_write(candidate, change)
    if corrected is None:
        return None
    original_step = next((s for s in parent.steps if s.step_id == change.step_id), None)
    if original_step != next(s for s in corrected.steps if s.step_id == change.step_id):
        return None
    fields = {
        e["entity_id"]: {f["name"] for f in e["fields"]}
        for e in mapping["target_entities"]
    }
    gaps = creation_issues(model, parent, fields)
    if len(gaps) != 1 or (
        diagnosis is not None
        and FlowRevisionRequired.from_gaps(gaps).diagnosis != diagnosis
    ):
        return None
    restored = proof.restore(model)
    if restored is model:
        return None
    return _verified_change(restored, catalog, mapping, candidate, parent, candidate)


async def _published_recheck(
    session: AsyncSession,
    scope: tuple,
    current: UUID,
    previous: UUID,
    revision: int,
) -> bool:
    """Recognize the reviewed successor of the exact failed question handoff."""
    command = AgentRun.request_payload
    return bool(
        await session.scalar(
            select(Execution.id)
            .join(AgentRun, AgentRun.correlation_id == Execution.correlation_id)
            .join(Artifact, Artifact.id == Execution.output_artifact_id)
            .where(
                *scope,
                Execution.run_type == FLOW_SPEC.kind,
                Execution.status == "succeeded",
                Execution.output_artifact_id == current,
                Artifact.artifact_revision == revision + 1,
                cast(AgentRun.conversation_id, String) == Execution.thread_id,
                AgentRun.system_id == Execution.system_id,
                AgentRun.system_version_id == Execution.system_version_id,
                AgentRun.action == "decide_data_design",
                command["step"].as_string() == "flow",
                command["decision"].as_string() == "request_changes",
                command["artifact_id"].as_string() == str(previous),
                command["comment"].as_string() == RECHECK_FLOW,
                command["revise_after_request"].as_boolean().is_(True),
            )
            .limit(1)
        )
    )


async def recover_generated_write(
    session: AsyncSession,
    system_id: UUID,
    conversation_id: UUID,
    evidence: DataDesignEvidence,
    storage: ArtifactStorage,
    checkpoint_key: Callable[[DataDesignEvidence, UUID], str],
    *,
    failed_model_diagnosis: str | None = None,
    _historical_anchor: bool = False,
) -> VerifiedERWrite | None:
    """Read the original ER field only for an exact local flow lineage."""
    approved_flow = next(
        (i for i in evidence.inputs if i.source.category == FLOW_SPEC.kind), None
    )
    source = approved_flow or evidence.prior
    if source is None or evidence.previous_mapping:
        return None
    # New publications carry their typed key facts in the artifact creation
    # event. They can be restored without any prior generation checkpoint.
    recorded, proof = await published_contract(session, system_id, evidence, source)
    if recorded:
        return proof if proof and accepts_feedback(proof, evidence) else None
    if approved_flow is not None:
        inputs = tuple(i for i in evidence.inputs if i is not approved_flow)
        mapped = next(
            i for i in inputs if i.source.category == "data_mapping_feasibility"
        )
        fields = {
            e["entity_id"]: {f["name"] for f in e["fields"]}
            for e in json.loads(mapped.source.content)["target_entities"]
        }
        flow = DataFlowDesign.model_validate_json(approved_flow.source.content)
        if not any(
            w.operation == "create" and set(w.fields) - fields.get(w.entity_id, set())
            for step in flow.steps
            for w in step.record_writes
        ):
            return None
        evidence = replace(evidence, inputs=inputs, prior=approved_flow)
    scope = (
        Execution.system_id == system_id,
        Execution.system_version_id == evidence.system_version_id,
        Execution.thread_id == str(conversation_id),
        Execution.step_key == "generate",
    )
    query = select(Execution).where(*scope, Execution.run_type == MODEL_SPEC.kind)
    if approved_flow is not None:
        # Recover the ER decision that preceded the approved Flow. A later ER
        # question draft can omit this field without changing the approved write.
        published = (
            select(Execution.started_at)
            .where(
                *scope,
                Execution.output_artifact_id == approved_flow.artifact_id,
                Execution.status == "succeeded",
                Execution.run_type == FLOW_SPEC.kind,
            )
            .correlate(None)
            .scalar_subquery()
        )
        query = query.where(Execution.started_at < published)
    er = await session.scalar(
        query.order_by(Execution.started_at.desc(), Execution.id.desc()).limit(1)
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
            live_repair = (
                failed_model_diagnosis
                and approved_flow is None
                and not evidence.review_messages
                and evidence.flow_repair_messages
                and repaired_artifact.id == evidence.prior.artifact_id
                and repaired_object.checksum_sha256 == evidence.prior.checksum_sha256
            )
            carried = not live_repair and await _published_recheck(
                session,
                scope,
                source.artifact_id,
                repaired_artifact.id,
                repaired_artifact.artifact_revision,
            )
            if live_repair or carried:
                # Check only this draft and its approved parent. The graph head
                # records the digest of the original failure across this handoff.
                answer = await _question_revision(
                    session, conversation_id, er, repaired_artifact.id, storage
                )
                if (
                    answer
                    and await load_decision_messages(
                        session,
                        system_id,
                        evidence.system_version_id,
                        as_of=er.started_at,
                    )
                    == evidence.decision_messages
                    and (
                        not carried
                        or all(
                            msg.text.endswith(f"[data_design:model] {answer[1]}")
                            for msg in evidence.review_messages
                        )
                    )
                ):
                    proof = await recover_generated_write(
                        session,
                        system_id,
                        conversation_id,
                        replace(evidence, inputs=ordered, review_messages=()),
                        storage,
                        checkpoint_key,
                        _historical_anchor=True,
                    )
                    if proof is not None:
                        catalog = json.loads(
                            inputs["data_source_catalog"].source.content
                        )
                        mapping = json.loads(
                            inputs["data_mapping_feasibility"].source.content
                        )
                        parent_graph = DataFlowDesign.model_validate_json(text)
                        rejected = DataFlowDesign.model_validate_json(
                            (
                                await ArtifactEvidenceService.read_verified(
                                    storage, repaired_object
                                )
                            ).decode()
                        )
                        if (
                            carried
                            and proof.writer_hash(
                                DataFlowDesign.model_validate_json(
                                    source.source.content
                                ),
                                proof.change,
                            )
                            != proof.writer_sha256
                        ):
                            return None
                        # A published recheck proves the correction by its approved
                        # writer. A live repair instead needs the recorded failure.
                        if _unintended_removal(
                            answer[0],
                            catalog,
                            mapping,
                            parent_graph,
                            rejected,
                            proof,
                            answer[1],
                            evidence.catalog_answers,
                            None if carried else failed_model_diagnosis,
                        ):
                            return replace(
                                proof,
                                current_flow_id=str(source.artifact_id),
                                er_comment_sha256=hashlib.sha256(
                                    answer[1].encode()
                                ).hexdigest(),
                            )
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
        if approved_flow is not None:
            # Later owner answers still govern the new ER. Reconstruct the
            # original decision snapshot solely to verify the historical key.
            historical = replace(
                historical,
                decision_messages=await load_decision_messages(
                    session, system_id, evidence.system_version_id, as_of=er.started_at
                ),
            )
        if (
            not _historical_anchor
            and approved_flow is not None
            and historical.decision_messages != evidence.decision_messages
        ):
            # Without a recorded disjoint ER-answer handoff, new decisions
            # require a fresh semantic check of the old key contract.
            return None
        key = checkpoint_key(historical, er.correlation_id)
        saved = await read_json(storage, key, 5_000_000)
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
        change = _verified_change(
            model,
            json.loads(inputs["data_source_catalog"].source.content),
            json.loads(inputs["data_mapping_feasibility"].source.content),
            DataFlowDesign.model_validate_json(text),
            DataFlowDesign.model_validate_json(repaired_text),
            DataFlowDesign.model_validate_json(evidence.prior.source.content),
            require_current=approved_flow is not None,
        )
        if change:
            entity = next(e for e in model.entities if e.entity_id == change.entity_id)
            proof = VerifiedERWrite.from_entity(
                change,
                entity,
                str(parent_id),
                str(evidence.prior.artifact_id),
                key,
                saved["response_hash"],
                VerifiedERWrite.writer_hash(
                    DataFlowDesign.model_validate_json(repaired_text), change
                ),
            )
            return proof if accepts_feedback(proof, evidence) else None
        return None
    except (
        KeyError,
        TypeError,
        ValueError,
        ConflictError,
        ModelValidationError,
        NotFoundError,
    ):
        return None
