"""Assemble source, actual test evidence and a separate business UAT sheet.

Require the newest approved source and its exact delivery receipts.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
from functools import partial
from io import BytesIO
from pathlib import Path
from uuid import UUID
from weakref import WeakValueDictionary

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.build_config import BuildConfig
from core.v1.services.agents.runtime.concurrency import gather_ordered, run_independent
from core.v1.services.build.acceptance_reporting import (
    acceptance_results as acceptance_results,
)
from core.v1.services.build.acceptance_reporting import (
    automated_coverage,
)
from core.v1.services.build.acceptance_reporting import (
    case_csv as case_csv,
)
from core.v1.services.build.acceptance_reporting import (
    uat_csv as uat_csv,
)
from core.v1.services.build.business_uat import (
    BusinessUATPreparationRequired,
    business_uat_scope,
    read_business_uat_scope,
)
from core.v1.services.build.final_testing import FinalTestReport
from core.v1.services.build.handover_sources import (
    read_source_documents,
    source_document_refs,
)
from core.v1.services.build.reader import BuildReader
from core.v1.services.build.schemas import BuildBundle, TaskBuildResult
from core.v1.services.build.validation import files_hash
from core.v1.services.data_design.schemas import EntityRelationshipDesign
from core.v1.services.delivery_stages.schemas import (
    ArchitectureDesign,
    CaseFixture,
    SyntheticDataset,
)
from core.v1.services.github.delivery import approved_build, delivery_status
from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
from core.v1.services.prototype.preview import standalone_html
from core.v1.services.prototype.schemas import PrototypeBundle
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import Artifact, ArtifactObject
from utils.v1.atomic_files import write_bytes_atomic
from utils.v1.enum import ArtifactStorageStatus
from utils.v1.errors import ConflictError

AZURE_SETUP_GUIDE = Path(__file__).with_name("azure-setup.html")

_PACKAGE_LOCKS: WeakValueDictionary[Path, asyncio.Lock] = WeakValueDictionary()
_UAT_PREPARATION_LOCKS: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()


def dataset_workbook(
    content: str, entity_names: dict[str, str] | None = None
) -> bytes | None:
    """Export the approved rows as Excel sheets without activating formulas."""
    try:
        dataset = SyntheticDataset.model_validate_json(content)
    except ValidationError:
        return None  # Older evidence may contain the original dataset brief only.
    workbook = Workbook(write_only=True)
    if not dataset.tables:
        sheet = workbook.create_sheet("Dataset")
        sheet.append(["No stored tables are required by the approved data design."])
    for table in dataset.tables:
        name = (entity_names or {}).get(table.entity_id, table.entity_id)
        title = re.sub(r"[\\/*?:\[\]]", "_", name).strip()[:27] or "Table"
        sheet = workbook.create_sheet(title)
        for values in (table.columns, *table.rows):
            cells = [WriteOnlyCell(sheet, value) for value in values]
            for cell in cells:
                if isinstance(cell.value, str):
                    cell.data_type = "s"
            sheet.append(cells)
    cases = [
        case for case in dataset.scenario_coverage if isinstance(case, CaseFixture)
    ]
    if any(
        case.seed_mode == "isolated" or case.disposition != "fixture" for case in cases
    ):
        sheet = workbook.create_sheet("Test setup")
        sheet.append(
            ["Test case", "Setup", "Seed rows (entity:row)", "Execution input"]
        )
        for case in cases:
            if case.disposition == "blocked":
                setup = "Deferred"
            elif case.disposition == "no_data":
                setup = "No test data required"
            elif case.seed_mode == "isolated":
                setup = "Reset storage; load only listed rows"
            else:
                setup = "Load shared dataset"
            values = [
                case.test_id,
                setup,
                ", ".join(f"{row.entity_id}:{row.row}" for row in case.rows),
                case.execution_input or case.reason or "",
            ]
            cells = [WriteOnlyCell(sheet, value) for value in values]
            for cell in cells:
                cell.data_type = "s"
            sheet.append(cells)
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


async def _approved_handover(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
    storage: ArtifactStorage,
) -> tuple[BuildBundle, FinalTestReport, tuple[UUID, str]]:
    """Check current Build and independent QA approval on every package read."""
    bundle = await approved_build(
        session, principal, system_id, artifact_id, storage, write=False
    )
    from core.v1.services.build.final_evidence import approved_final_report
    from core.v1.services.conversation.scope_service import ConversationScopeService

    project_scope = await ConversationScopeService.load_visible(
        session, principal, system_id
    )
    final, regression_ref = await approved_final_report(
        session,
        system_id,
        project_scope.system.working_version_id,
        artifact_id,
        bundle,
        storage,
    )
    return bundle.model_copy(update={"checks": [final.check]}), final, regression_ref


async def _baseline(
    session: AsyncSession,
    bundle: BuildBundle,
    storage: ArtifactStorage,
    input_objects: dict[UUID, ArtifactObject] | None = None,
) -> str:
    """Load the exact approved test case baseline included in the handover inputs."""
    source = next(item for item in bundle.inputs if item.kind == "test_case_baseline")
    obj = (
        input_objects.get(source.object_id)
        if input_objects is not None
        else await session.scalar(
            select(ArtifactObject).where(
                ArtifactObject.id == source.object_id,
                ArtifactObject.artifact_id == source.artifact_id,
                ArtifactObject.storage_status == ArtifactStorageStatus.AVAILABLE,
            )
        )
    )
    if (
        obj is None
        or obj.artifact_id != source.artifact_id
        or obj.checksum_sha256 != source.checksum_sha256
    ):
        raise ConflictError("Approved test baseline is unavailable or changed.")
    content = await ArtifactEvidenceService.read_verified(storage, obj)
    return content.decode("utf-8") if isinstance(content, bytes) else content


async def prepare_handover_uat(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
    storage: ArtifactStorage,
) -> None:
    """Prepare a missing legacy business projection outside the read path."""
    bundle, _, _ = await _approved_handover(
        session, principal, system_id, artifact_id, storage
    )
    content = await _baseline(session, bundle, storage)
    await session.commit()
    key = hashlib.sha256(content.encode()).hexdigest()
    lock = _UAT_PREPARATION_LOCKS.setdefault(key, asyncio.Lock())
    async with lock:
        await business_uat_scope(content)


async def handover_zip(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
    storage: ArtifactStorage,
) -> bytes:
    """Return the same qualified package used by previews and downloads."""
    path = await handover_package(session, principal, system_id, artifact_id, storage)
    return await asyncio.to_thread(path.read_bytes)


async def handover_package(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
    storage: ArtifactStorage,
) -> Path:
    """Reuse a snapshot only after validating its current authority and lineage."""
    bundle, final, (regression_id, regression_sha) = await _approved_handover(
        session, principal, system_id, artifact_id, storage
    )
    delivery = await delivery_status(session, principal, system_id, artifact_id)
    input_objects = {
        row.id: row
        for row in await session.scalars(
            select(ArtifactObject).where(
                ArtifactObject.id.in_(item.object_id for item in bundle.inputs),
                ArtifactObject.storage_status == ArtifactStorageStatus.AVAILABLE,
            )
        )
    }
    for item in bundle.inputs:
        obj = input_objects.get(item.object_id)
        if (
            obj is None
            or obj.artifact_id != item.artifact_id
            or obj.checksum_sha256 != item.checksum_sha256
        ):
            raise ConflictError("A handover input document is unavailable or changed.")
    sources = await source_document_refs(session, principal, system_id, bundle, storage)
    task_ids = {
        UUID(task.artifact_id)
        for task in bundle.task_results
        if task.source_sha256 != final.source_sha256
    }
    task_objects = {}
    if task_ids:
        for obj in await session.scalars(
            select(ArtifactObject)
            .join(Artifact)
            .where(
                Artifact.id.in_(task_ids),
                Artifact.system_id == system_id,
                Artifact.kind == "task_build_candidate",
                ArtifactObject.storage_status == ArtifactStorageStatus.AVAILABLE,
            )
            .order_by(ArtifactObject.created_at.desc(), ArtifactObject.id.desc())
        ):
            task_objects.setdefault(obj.artifact_id, obj)
        if task_objects.keys() != task_ids:
            raise ConflictError("Historical task evidence is unavailable.")
    identity = json.dumps(
        {
            "version": "handover-package-v2.7",
            "operations_guide": hashlib.sha256(
                AZURE_SETUP_GUIDE.read_bytes()
            ).hexdigest(),
            "system": str(system_id),
            "build": str(artifact_id),
            "regression": (str(regression_id), regression_sha),
            "delivery": delivery,
            "inputs": [item.model_dump(mode="json") for item in bundle.inputs],
            "sources": [
                (name, str(obj.id), obj.checksum_sha256) for name, obj in sources
            ],
            "task_evidence": sorted(
                (str(obj.id), obj.checksum_sha256) for obj in task_objects.values()
            ),
        },
        sort_keys=True,
    )
    path = (
        BuildConfig().AIAE_BUILD_ROOT
        / "handover-packages"
        / (hashlib.sha256(identity.encode()).hexdigest() + ".zip")
    )
    await session.commit()
    lock = _PACKAGE_LOCKS.setdefault(path, asyncio.Lock())
    async with lock:
        if not path.is_file():
            data = await _assemble_package(
                session,
                principal,
                system_id,
                artifact_id,
                storage,
                bundle,
                final,
                delivery,
                input_objects,
                sources,
                task_objects,
            )
            await asyncio.to_thread(write_bytes_atomic, path, data)
    return path


async def _assemble_package(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
    storage: ArtifactStorage,
    bundle: BuildBundle,
    final: FinalTestReport,
    delivery: dict,
    input_objects: dict[UUID, ArtifactObject],
    sources: list[tuple[str, ArtifactObject]],
    task_objects: dict[UUID, ArtifactObject],
) -> bytes:
    """Package approved inputs, source and test evidence for handover."""
    content = await _baseline(session, bundle, storage, input_objects)
    scope = read_business_uat_scope(content)
    if scope is None:
        raise BusinessUATPreparationRequired()
    source_hash = final.source_sha256
    cases = acceptance_results(bundle, delivery)
    passed = sum(row["automated_result"] == "passed" for row in cases)
    summary = {
        "artifact_id": str(artifact_id),
        "final_regression": final.model_dump(mode="json"),
        "source_sha256": source_hash,
        "acceptance_cases": cases,
        "automated_coverage": automated_coverage(bundle, cases),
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

    async def historical_qa(
        task: TaskBuildResult,
    ) -> list[tuple[str, str | bytes, bool]]:
        """Verify one historical source before adding its QA evidence."""

        historical = BuildBundle.model_validate_json(
            await ArtifactEvidenceService.read_verified(
                storage, task_objects[UUID(task.artifact_id)]
            )
        )
        if files_hash(historical.project.files) != task.source_sha256:
            raise ConflictError("Task handover source differs from its receipt.")
        return [
            (
                "qa/tasks/" + task.task_id + "/" + task.artifact_id + "/" + name,
                content,
                executable,
            )
            for name, content, executable in BuildReader.qa_files(historical)
        ]

    # The final QA archive already covers tasks on this exact source.
    groups = await run_independent(
        (
            partial(historical_qa, t)
            for t in bundle.task_results
            if t.source_sha256 != source_hash
        ),
        limit=4,
    )
    for group in groups:
        files.extend(group)
    await session.commit()
    dataset_content = None
    entity_names = {}
    azure_deployment = False
    documents = await ArtifactEvidenceService.read_texts(
        storage,
        [
            input_objects[item.object_id]
            for item in bundle.inputs
            if item.kind != "test_case_baseline"
        ],
    )
    pending = iter(documents)
    for item in bundle.inputs:
        text = content if item.kind == "test_case_baseline" else next(pending)
        if item.kind == "html_prototype":
            prototype = PrototypeBundle.model_validate_json(text)
            files.append(("prototype/index.html", standalone_html(prototype), False))
            continue
        extension = "json" if text.lstrip().startswith(("{", "[")) else "md"
        files.append(("documents/" + item.kind + "." + extension, text, False))
        if item.kind == "synthetic_dataset":
            dataset_content = text
        if item.kind == "architecture_design" and extension == "json":
            try:
                architecture = ArchitectureDesign.model_validate_json(text)
                azure_deployment = any(
                    row.layer == "azure" for row in architecture.technology_stack
                )
            except ValidationError:
                pass  # A legacy narrative does not establish a deployment target.
        if item.kind == "entity_relationship_design" and extension == "json":
            try:
                design = EntityRelationshipDesign.model_validate_json(text)
                entity_names = {
                    entity.entity_id: entity.name for entity in design.entities
                }
            except ValidationError:
                pass  # Older packages may lack a structured data design.
    if dataset_content is not None and sources:
        # Packaging the verified data and reading original inputs share no
        # mutable state. Append in archive order after both have completed.
        workbook, originals = await gather_ordered(
            [
                asyncio.to_thread(dataset_workbook, dataset_content, entity_names),
                read_source_documents(storage, sources),
            ]
        )
    else:
        workbook = (
            await asyncio.to_thread(dataset_workbook, dataset_content, entity_names)
            if dataset_content is not None
            else None
        )
        originals = await read_source_documents(storage, sources)
    if workbook:
        files.append(("dataset/test-data.xlsx", workbook, False))
    files.extend(originals)
    from core.v1.services.telemetry.metrics import workflow_metrics

    metrics = await workflow_metrics(system_id, principal, session)
    files.append(("workflow-metrics.json", json.dumps(metrics, indent=2), False))
    files.append(("qa/final-test-report.json", final.model_dump_json(indent=2), False))
    azure_reference = ""
    if azure_deployment:
        files.append(
            ("operations/azure-setup.html", AZURE_SETUP_GUIDE.read_bytes(), False)
        )
        azure_reference = (
            "Open operations/azure-setup.html for the Azure operations reference.\n"
        )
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
                + azure_reference
                + "The architecture document records the deployment decisions. "
                "For interactive prototypes, "
                "open prototype/index.html in a browser.\n\n"
                "uat-sheet.csv contains only business user journeys. "
                "Complete automated results are in qa/automated-test-results.csv. "
                "Business UAT is not executed; "
                "a business tester must record their own result and sign-off.\n",
                False,
            ),
        ]
    )
    await session.commit()
    from core.v1.services.build.handover_validation import qualify_handover_entries

    return await asyncio.to_thread(
        BuildReader._zip,
        qualify_handover_entries(bundle, content, scope, delivery, files),
    )
