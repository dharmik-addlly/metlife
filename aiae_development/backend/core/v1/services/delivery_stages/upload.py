"""Validate explicit dataset imports under the current approved ER model.

Preview and save share project visibility and exact-schema validation. Only saving
creates a new immutable artifact and human review; no uploaded values are generated.
"""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from time import perf_counter
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.conversation import ConversationScopeService
from core.v1.services.data_design.schemas import EntityRelationshipDesign
from core.v1.services.delivery_stages.importing import (
    check_uploaded_cases,
    import_report,
    parse_datasets,
)
from core.v1.services.delivery_stages.schemas import SyntheticDataset
from core.v1.services.delivery_stages.service import DeliveryStageService
from core.v1.services.delivery_stages.validation import validate_dataset
from core.v1.services.lifecycle.evidence_queries import (
    approved_inputs,
    latest_artifact_object,
)
from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import Artifact, Execution
from utils.v1.errors import ConflictError

_import_workers = ThreadPoolExecutor(max_workers=2, thread_name_prefix="dataset-import")


def _import_files(
    data: bytes,
    filename: str,
    entity_id: str | None,
    additional_files: tuple[tuple[str, bytes], ...],
    model: EntityRelationshipDesign,
) -> tuple[SyntheticDataset, dict]:
    """Parse and validate uploaded data without accessing the request database."""
    if not additional_files:
        return import_report(data, filename, model, entity_id)
    files = (((filename, data),) if filename else ()) + additional_files
    dataset = parse_datasets(files, model)
    return dataset, validate_dataset(dataset, model)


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
    assert scope.version is not None
    if save and scope.version.id != scope.system.working_version_id:
        raise ConflictError("Test data can only be saved to the working version.")
    rows = await approved_inputs(
        session,
        system_id,
        scope.version.id,
        ("entity_relationship_design", "test_case_baseline"),
    )
    schema_text, baseline = await ArtifactEvidenceService.read_texts(
        storage, [row[1] for row in rows]
    )
    model = EntityRelationshipDesign.model_validate_json(schema_text)
    try:
        output, report = await asyncio.get_running_loop().run_in_executor(
            _import_workers,
            _import_files,
            data,
            filename,
            entity_id,
            additional_files,
            model,
        )
    except ValidationError as error:
        raise ConflictError(
            "Uploaded dataset does not match the supported format."
        ) from error
    except ValueError as error:
        raise ConflictError(str(error)) from error
    report = await asyncio.get_running_loop().run_in_executor(
        _import_workers, check_uploaded_cases, output, model, baseline, report
    )
    response = {
        "dataset": output.model_dump(mode="json"),
        "validation": report,
        "saved": False,
        "origin": "uploaded",
    }
    if save:
        if not report["ok"]:
            raise ConflictError(report["errors"][0]["message"])
        from core.v1.services.agents.jobs import AgentRunService
        from model.api.v1.delivery_stage import StartSyntheticDataAction

        async def queue_review(artifact_id: UUID) -> None:
            """Enqueue review inside the transaction that saves the artifact."""
            run = await AgentRunService.submit(
                session,
                principal,
                system_id,
                StartSyntheticDataAction(
                    action="start_synthetic_data", conversation_id=conversation_id
                ),
                correlation_id,
                "dataset-review:" + str(artifact_id),
                commit=False,
            )
            response["run_id"] = str(run.id)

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
            before_commit=queue_review,
        )
        response.update(
            saved=True,
            artifact_id=str(result.artifact_id),
            approval_ids=[str(i) for i in result.approval_ids],
        )
    response["latency_ms"] = int((perf_counter() - started) * 1000)
    return response


async def require_uploaded_coverage(
    session: AsyncSession,
    system_id: UUID,
    version_id: UUID,
    artifact: Artifact,
    storage: ArtifactStorage | None,
) -> None:
    """Revalidate older pending uploads written before the coverage gate."""
    legacy = await session.scalar(
        select(Execution.id)
        .where(
            Execution.system_id == system_id,
            Execution.system_version_id == version_id,
            Execution.output_artifact_id == artifact.id,
            Execution.model_name == "uploaded-data",
            Execution.prompt_version.is_distinct_from("upload-case-coverage-v1"),
        )
        .limit(1)
    )
    if legacy is None:
        return
    current = await latest_artifact_object(
        session, system_id, version_id, "synthetic_dataset"
    )
    if storage is None or current is None or current[0].id != artifact.id:
        raise ConflictError("Upload review needs the current dataset.")
    inputs = await approved_inputs(
        session,
        system_id,
        version_id,
        ("entity_relationship_design", "test_case_baseline"),
    )
    raw, model_text, baseline = await ArtifactEvidenceService.read_texts(
        storage, [current[1], *(row[1] for row in inputs)]
    )

    def verify() -> dict:
        """Verify the older upload against its full ER and case evidence."""
        model = EntityRelationshipDesign.model_validate_json(model_text)
        dataset = SyntheticDataset.model_validate_json(raw)
        return check_uploaded_cases(
            dataset, model, baseline, validate_dataset(dataset, model)
        )

    report = await asyncio.get_running_loop().run_in_executor(_import_workers, verify)
    if not report["ok"]:
        raise ConflictError(report["errors"][0]["message"])
