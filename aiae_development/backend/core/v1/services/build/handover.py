"""Assemble source, actual test evidence and a separate business UAT sheet.

Require the newest approved source and its exact delivery receipts.
"""

from __future__ import annotations

import json
import re
from io import BytesIO
from uuid import UUID

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.build.acceptance_reporting import (
    acceptance_results as acceptance_results,
)
from core.v1.services.build.acceptance_reporting import (
    case_csv as case_csv,
)
from core.v1.services.build.acceptance_reporting import (
    uat_csv as uat_csv,
)
from core.v1.services.build.business_uat import business_uat_scope
from core.v1.services.build.reader import BuildReader
from core.v1.services.build.validation import files_hash
from core.v1.services.delivery_stages.schemas import SyntheticDataset
from core.v1.services.github.delivery import approved_build, delivery_status
from core.v1.services.github.task_delivery import TaskBuildReader
from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import ArtifactObject
from utils.v1.enum import ArtifactStorageStatus
from utils.v1.errors import ConflictError


def dataset_workbook(content: str) -> bytes | None:
    """Export the approved rows as Excel sheets without activating formulas."""
    try:
        dataset = SyntheticDataset.model_validate_json(content)
    except ValidationError:
        return None  # Older evidence may contain the original dataset brief only.
    workbook = Workbook(write_only=True)
    for table in dataset.tables:
        title = re.sub(r"[\\/*?:\[\]]", "_", table.entity_id)[:27] or "Table"
        sheet = workbook.create_sheet(title)
        for values in (table.columns, *table.rows):
            cells = [WriteOnlyCell(sheet, value) for value in values]
            for cell in cells:
                if isinstance(cell.value, str):
                    cell.data_type = "s"
            sheet.append(cells)
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


async def handover_zip(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
    storage: ArtifactStorage,
) -> bytes:
    """Assemble a pack only for the newest fully approved, hash-bound candidate."""
    bundle = await approved_build(
        session, principal, system_id, artifact_id, storage, write=False
    )
    from core.v1.services.build.final_evidence import approved_final_report
    from core.v1.services.conversation.scope_service import ConversationScopeService

    project_scope = await ConversationScopeService.load_visible(
        session, principal, system_id
    )
    final = await approved_final_report(
        session,
        principal,
        system_id,
        project_scope.system.working_version_id,
        artifact_id,
        bundle,
        storage,
    )
    bundle = bundle.model_copy(update={"checks": [final.check]})
    source = next(item for item in bundle.inputs if item.kind == "test_case_baseline")
    obj = await session.scalar(
        select(ArtifactObject).where(
            ArtifactObject.id == source.object_id,
            ArtifactObject.artifact_id == source.artifact_id,
            ArtifactObject.storage_status == ArtifactStorageStatus.AVAILABLE,
        )
    )
    if obj is None or obj.checksum_sha256 != source.checksum_sha256:
        raise ConflictError("Approved test baseline is unavailable or changed.")
    content = await ArtifactEvidenceService.read_verified(storage, obj)
    if isinstance(content, bytes):
        content = content.decode()
    delivery = await delivery_status(session, principal, system_id, artifact_id)
    scope = await business_uat_scope(content)
    cases = acceptance_results(bundle, delivery)
    passed = sum(row["automated_result"] == "passed" for row in cases)
    summary = {
        "artifact_id": str(artifact_id),
        "final_regression": final.model_dump(mode="json"),
        "source_sha256": files_hash(bundle.project.files),
        "acceptance_cases": cases,
        "acceptance_pass_percentage": 100 * passed / len(cases),
        "acceptance_boundary": final.check.acceptance_boundary,
        "business_uat": "not_run",
        "business_uat_case_ids": [
            item.test_id for item in scope.cases if item.audience == "business"
        ],
        "latency_ms": bundle.latency_ms,
        "stage_timings_ms": bundle.stage_timings_ms,
        "feedback_revisions": sum(
            not row.accepted for row in bundle.generation_feedback
        ),
        "measured_feedback_improvements": sum(
            row.improved_from_previous is True for row in bundle.generation_feedback
        ),
        "verification_revisions": [
            row.model_dump(mode="json") for row in bundle.verification_revisions
        ],
        "delivery": delivery,
        "task_results": [item.model_dump(mode="json") for item in bundle.task_results],
    }
    files = [
        ("project/" + f.path, f.content, f.executable) for f in bundle.project.files
    ]
    files.extend(
        ("qa/" + name, content, executable)
        for name, content, executable in BuildReader.qa_files(bundle)
    )
    for task in bundle.task_results:
        if task.source_sha256 == files_hash(bundle.project.files):
            continue  # Final QA already contains this exact source evidence.
        historical = await TaskBuildReader.bundle(
            session, principal, system_id, UUID(task.artifact_id), storage
        )
        if files_hash(historical.project.files) != task.source_sha256:
            raise ConflictError("Task handover source differs from its receipt.")
        files.extend(
            (
                "qa/tasks/" + task.task_id + "/" + task.artifact_id + "/" + name,
                content,
                executable,
            )
            for name, content, executable in BuildReader.qa_files(historical)
        )
    # Include the exact generation inputs, never a newer unrelated document revision.
    input_objects = {
        row.id: row
        for row in await session.scalars(
            select(ArtifactObject).where(
                ArtifactObject.id.in_(item.object_id for item in bundle.inputs),
                ArtifactObject.storage_status == ArtifactStorageStatus.AVAILABLE,
            )
        )
    }
    await session.commit()
    for item in bundle.inputs:
        document = input_objects.get(item.object_id)
        if (
            document is None
            or document.artifact_id != item.artifact_id
            or document.checksum_sha256 != item.checksum_sha256
        ):
            raise ConflictError("A handover input document is unavailable or changed.")
        payload = await ArtifactEvidenceService.read_verified(storage, document)
        text = payload.decode("utf-8") if isinstance(payload, bytes) else payload
        extension = "json" if text.lstrip().startswith(("{", "[")) else "md"
        files.append(("documents/" + item.kind + "." + extension, text, False))
        if item.kind == "synthetic_dataset":
            workbook = dataset_workbook(text)
            if workbook:
                files.append(("dataset/test-data.xlsx", workbook, False))
        if item.kind == "html_prototype":
            from core.v1.services.prototype.schemas import PrototypeBundle

            prototype = PrototypeBundle.model_validate_json(text)
            files.append(("prototype/index.html", prototype.application.html, False))
    from core.v1.services.build.handover_sources import source_documents

    files.extend(await source_documents(session, principal, system_id, bundle, storage))
    from core.v1.services.telemetry.metrics import workflow_metrics

    metrics = await workflow_metrics(system_id, principal, session)
    files.append(("workflow-metrics.json", json.dumps(metrics, indent=2), False))
    files.append(("qa/final-test-report.json", final.model_dump_json(indent=2), False))
    files.extend(
        [
            ("uat-sheet.csv", uat_csv(bundle, content, delivery, scope=scope), False),
            (
                "qa/automated-test-results.csv",
                case_csv(bundle, content, delivery, scope=None),
                False,
            ),
            ("qa/uat-scope.json", scope.model_dump_json(indent=2), False),
            ("handover-summary.json", json.dumps(summary, indent=2), False),
            (
                "README.md",
                "# " + bundle.project.title + "\n\n"
                "The project folder contains tested source and setup instructions. "
                "The qa folder contains frozen tests and execution evidence.\n\n"
                "uat-sheet.csv contains only business user journeys. "
                "Complete automated results are in qa/automated-test-results.csv. "
                "Business UAT is not executed; "
                "a business tester must record their own result and sign-off.\n",
                False,
            ),
        ]
    )
    await session.commit()
    from core.v1.services.build.handover_validation import qualify_handover_archive

    return qualify_handover_archive(
        bundle, content, scope, delivery, BuildReader._zip(files)
    )
