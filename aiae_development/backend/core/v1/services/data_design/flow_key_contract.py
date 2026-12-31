"""Carry verified ER key evidence with a Flow revision's creation audit event.

Bind the original writer, entity keys and exact field versions before reusing a prior
ER decision.
"""

import hashlib
import json
import re
from uuid import UUID

from pydantic import Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.runtime.contracts import json_safe_asdict
from core.v1.services.data_design.evidence import DataDesignEvidence, EvidenceItem
from core.v1.services.data_design.flow_write_repair import GeneratedWriteReference
from core.v1.services.data_design.model_integrity import VerifiedERWrite
from core.v1.services.data_design.schemas import (
    DataFlowDesign,
    EntityField,
    UniqueRule,
)
from model.database.v1 import AuditEvent
from utils.v1.constant import EVENT_DATA_DESIGN_ARTIFACT_CREATED


class PublishedWrite(GeneratedWriteReference):
    """A host-issued reference bound to the exact published writer and evidence."""

    original_flow_id: UUID
    definition: dict
    keys: dict[str, tuple[bool, bool, tuple[str, ...]]]
    rules: list[list[str]]
    er_comment_sha256: str = ""
    artifact_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    writer_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


def _scope(evidence: DataDesignEvidence) -> str:
    """Exclude the changing Flow artifact, but pin all other approved inputs."""
    scope = (
        str(evidence.system_version_id),
        sorted(
            (i.source.category, str(i.artifact_id), str(i.object_id), i.checksum_sha256)
            for i in evidence.inputs
            if i.source.category != "data_flow_design"
        ),
        evidence.raw_context.state_hash if evidence.raw_context else None,
        [json_safe_asdict(m) for m in evidence.decision_messages],
        evidence.catalog_answers,
    )
    return hashlib.sha256(json.dumps(scope, sort_keys=True).encode()).hexdigest()


def accepts_feedback(proof: VerifiedERWrite, evidence: DataDesignEvidence) -> bool:
    """Accept an exact prior ER answer or a separately selected owner edit."""
    for message in evidence.review_messages:
        _, marker, comment = message.text.partition("[data_design:model] ")
        if (
            marker
            and hashlib.sha256(comment.encode()).hexdigest() == proof.er_comment_sha256
        ):
            continue
        if (
            not re.fullmatch(r"(?:ENT|STEP)-[0-9]{3}", message.revision_target or "")
            or message.revision_target in (proof.change.entity_id, proof.change.step_id)
            or any(
                s.casefold() in message.text.casefold()
                for s in (
                    proof.change.entity_id,
                    proof.change.step_id,
                    proof.change.field,
                )
            )
        ):
            return False
    return True


def publication_details(
    evidence: DataDesignEvidence,
    output: DataFlowDesign,
    checksum: str,
    proof: VerifiedERWrite | None,
) -> dict:
    """Only carry the original reference when the reviewed writer is unchanged."""
    if (
        proof is None
        or VerifiedERWrite.writer_hash(output, proof.change) != proof.writer_sha256
    ):
        return {"verified_er_write": None}
    # Audit events retain identifiers, typed key facts and provenance. Rationale
    # and conditional SQL are free text; use ordinary review for those rules.
    field = proof.definition
    if (
        len(proof.keys) > 256
        or len(proof.rules) > 64
        or any(rule.condition for rule in proof.rules)
        or not re.fullmatch(r"[A-Za-z][\w ()\[\],.-]{0,79}", field.data_type)
        or any(not re.fullmatch(r"[A-Za-z_][\w.-]{0,119}", n) for n in proof.keys)
        or any(
            not re.fullmatch(r"(?:[0-9a-f-]{36}|[A-Z]+-[\w-]+)", s)
            for s in field.source_references
        )
    ):
        return {"verified_er_write": None}
    ref = PublishedWrite(
        change=proof.change,
        definition=field.model_dump(mode="json", exclude={"rationale"}),
        keys=proof.keys,
        rules=[r.fields for r in proof.rules],
        original_flow_id=proof.original_flow_id,
        checkpoint=proof.checkpoint,
        model_sha256=proof.model_sha256,
        binding=_scope(evidence),
        artifact_sha256=checksum,
        writer_sha256=proof.writer_sha256,
        er_comment_sha256=proof.er_comment_sha256,
    )
    if len(ref.model_dump_json().encode()) > 32_768:
        return {"verified_er_write": None}
    return {"verified_er_write": ref.model_dump(mode="json")}


async def published_contract(
    session: AsyncSession,
    system_id: UUID,
    evidence: DataDesignEvidence,
    flow: EvidenceItem,
) -> tuple[bool, VerifiedERWrite | None]:
    """An inapplicable recorded contract cannot fall back to an older one."""
    details = await session.scalar(
        select(AuditEvent.details).where(
            AuditEvent.system_id == system_id,
            AuditEvent.subject_id == flow.artifact_id,
            AuditEvent.subject_type == "artifact",
            AuditEvent.event_type == EVENT_DATA_DESIGN_ARTIFACT_CREATED,
        )
    )
    if not details or "verified_er_write" not in details:
        return False, None
    try:
        ref = PublishedWrite.model_validate(details["verified_er_write"])
        graph = DataFlowDesign.model_validate_json(flow.source.content)
        if (
            ref.artifact_sha256 != flow.checksum_sha256
            or ref.binding != _scope(evidence)
            or VerifiedERWrite.writer_hash(graph, ref.change) != ref.writer_sha256
        ):
            return True, None
        field = EntityField.model_validate(
            {
                **ref.definition,
                "rationale": f"Generated at {ref.change.step_id} during creation.",
            }
        )
        if (
            field.name != ref.change.field
            or not field.generated_by
            or field.generated_by.step_ids != [ref.change.step_id]
            or field.generated_by.source_id != ref.change.source_id
            or field.mapping_ids
            or not field.required
        ):
            return True, None
        return True, VerifiedERWrite(
            ref.change,
            field,
            ref.keys,
            tuple(UniqueRule(fields=names) for names in ref.rules),
            str(ref.original_flow_id),
            str(flow.artifact_id),
            ref.checkpoint,
            ref.model_sha256,
            ref.writer_sha256,
            ref.er_comment_sha256,
        )
    except ValueError, TypeError, KeyError, StopIteration:
        return True, None
