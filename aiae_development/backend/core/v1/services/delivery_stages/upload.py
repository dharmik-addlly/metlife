"""Validate explicit dataset imports under the current approved ER model.

Preview and save share project visibility and exact-schema validation. Only saving
creates a new immutable artifact and human review; no uploaded values are generated.
"""

from time import perf_counter
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.conversation import ConversationScopeService
from core.v1.services.data_design.schemas import EntityRelationshipDesign
from core.v1.services.delivery_stages.importing import import_report, parse_datasets
from core.v1.services.delivery_stages.service import DeliveryStageService
from core.v1.services.delivery_stages.validation import validate_dataset
from core.v1.services.requirements.evidence_queries import approved_input
from core.v1.services.requirements.evidence_service import RequirementsEvidenceService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from utils.v1.errors import ConflictError


async def import_dataset(
    system_id: UUID,
    principal: CurrentPrincipal,
    session: AsyncSession,
    storage: ArtifactStorage,
    conversation_id: UUID,
    data: bytes,
    filename: str,
    entity_id: str | None,
    save: bool,
    correlation_id: UUID,
    additional_files: tuple[tuple[str, bytes], ...] = (),
) -> dict:
    """Return original values and errors; persist only a complete valid import."""
    started = perf_counter()
    scope = await ConversationScopeService.load_visible(
        session, principal, system_id, conversation_id=conversation_id
    )
    _, obj = await approved_input(
        session,
        system_id,
        scope.system.working_version_id,
        "entity_relationship_design",
    )
    model = EntityRelationshipDesign.model_validate_json(
        await RequirementsEvidenceService._read(storage, obj)
    )
    try:
        if additional_files:
            source_files = (((filename, data),) if filename else ()) + additional_files
            output = parse_datasets(source_files, model)
            report = validate_dataset(output, model)
        else:
            output, report = import_report(data, filename, model, entity_id)
    except ValueError as error:
        raise ConflictError(str(error)) from error
    response = {
        "dataset": output.model_dump(mode="json"),
        "validation": report,
        "saved": False,
        "origin": "uploaded",
    }
    if save:
        if not report["ok"]:
            raise ConflictError("Correct dataset validation errors before saving.")
        result = await DeliveryStageService.generate(
            session,
            principal,
            system_id,
            conversation_id,
            None,
            storage,
            correlation_id,
            "synthetic_data",
            uploaded=output,
        )
        from core.v1.services.agents.jobs import AgentRunService
        from model.api.v1.delivery_stage import StartSyntheticDataAction

        run = await AgentRunService.submit(
            session,
            principal,
            system_id,
            StartSyntheticDataAction(
                action="start_synthetic_data", conversation_id=conversation_id
            ),
            correlation_id,
            "dataset-review:" + str(result.artifact_id),
        )
        response["run_id"] = str(run.id)
        response.update(
            saved=True,
            artifact_id=str(result.artifact_id),
            approval_ids=[str(i) for i in result.approval_ids],
        )
    response["latency_ms"] = int((perf_counter() - started) * 1000)
    return response
