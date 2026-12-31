"""Bind an ER creation diagnostic to the approved flow and recheck it on resume.

Resolve the failing record operation against its approved ER evidence and restrict
the correction to that creation.
"""

import hashlib
import json

from pydantic import BaseModel, ConfigDict, Field

from core.v1.services.agents.runtime.contracts import json_safe_asdict
from core.v1.services.data_design.evidence import DataDesignEvidence
from core.v1.services.data_design.model_integrity import (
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
from core.v1.services.data_design.specs import MODEL_SPEC
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json


class GeneratedWriteReference(BaseModel):
    """Keep structured field identifiers and hashes in the graph checkpoint."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    change: GeneratedCreationField
    checkpoint: str = Field(
        pattern=r"^data-design/review/[0-9a-f-]{36}/model/[0-9a-f]{64}\.json$"
    )
    model_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    binding: str = Field(pattern=r"^[0-9a-f]{64}$")


def _binding(
    evidence: DataDesignEvidence,
    checkpoint: str,
    model_sha256: str,
    change: GeneratedCreationField,
) -> str | None:
    """Fingerprint a creation correction against the complete approved model inputs."""
    items = list(evidence.inputs)
    if evidence.prior and evidence.prior.source.category == "data_flow_design":
        items.append(evidence.prior)
    if sorted(i.source.category for i in items) != sorted(MODEL_SPEC.input_kinds):
        return None
    scope = (
        str(evidence.system_version_id),
        sorted(
            (i.source.category, str(i.artifact_id), str(i.object_id), i.checksum_sha256)
            for i in items
        ),
        evidence.raw_context.state_hash if evidence.raw_context else None,
        [json_safe_asdict(m) for m in evidence.decision_messages],
        evidence.catalog_answers,
        checkpoint,
        model_sha256,
        change.model_dump(),
    )
    return hashlib.sha256(json.dumps(scope, sort_keys=True).encode()).hexdigest()


def bind_generated_write(
    evidence: DataDesignEvidence,
    model: EntityRelationshipDesign,
    checkpoint: str,
    change: GeneratedCreationField,
) -> dict | None:
    """Pin the exact saved candidate alongside every approved upstream object."""
    digest = hashlib.sha256(model.model_dump_json().encode()).hexdigest()
    binding = _binding(evidence, checkpoint, digest, change)
    if binding is None:
        return None
    return GeneratedWriteReference(
        checkpoint=checkpoint, model_sha256=digest, binding=binding, change=change
    ).model_dump(mode="json")


async def verified_write_contract(
    evidence: DataDesignEvidence,
    storage: ArtifactStorage,
    reference: dict | None,
) -> VerifiedERWrite | None:
    """Verify lineage independently of any additional requested revisions."""
    if not reference or not evidence.prior or evidence.previous_mapping:
        return None
    try:
        ref = GeneratedWriteReference.model_validate(reference)
        if (
            _binding(evidence, ref.checkpoint, ref.model_sha256, ref.change)
            != ref.binding
        ):
            return None
        saved = await read_json(storage, ref.checkpoint, 5_000_000)
        if not saved:
            return None
        model = EntityRelationshipDesign.model_validate(saved["output"])
        if (
            hashlib.sha256(model.model_dump_json().encode()).hexdigest()
            != ref.model_sha256
        ):
            return None
        inputs = {i.source.category: i.source.content for i in evidence.inputs}
        catalog = json.loads(inputs["data_source_catalog"])
        mapping = json.loads(inputs["data_mapping_feasibility"])
        flow = DataFlowDesign.model_validate_json(evidence.prior.source.content)
        if flow.business_flow() is not flow:
            return None
        DataDesignRenderer.check_application_writes(
            model, catalog, mapping, flow.model_dump()
        )
        issues = creation_issues(
            model,
            flow,
            {
                e["entity_id"]: {f["name"] for f in e["fields"]}
                for e in mapping["target_entities"]
            },
        )
        if len(issues) == 1 and issues[0].generated_write == ref.change:
            corrected = apply_generated_write(flow, ref.change)
            if corrected is not None:
                return VerifiedERWrite.from_entity(
                    ref.change,
                    next(
                        e for e in model.entities if e.entity_id == ref.change.entity_id
                    ),
                    str(evidence.prior.artifact_id),
                    str(evidence.output_artifact_id or evidence.prior.artifact_id),
                    ref.checkpoint,
                    ref.model_sha256,
                    VerifiedERWrite.writer_hash(corrected, ref.change),
                )
    except KeyError, TypeError, ValueError, ModelValidationError:
        return None
    return None


async def verified_generated_write(
    evidence: DataDesignEvidence, storage: ArtifactStorage, reference: dict | None
) -> GeneratedCreationField | None:
    """Read the precise field requested by the original ER diagnostic."""
    proof = await verified_write_contract(evidence, storage, reference)
    return proof.change if proof else None
