"""Assemble source, actual test evidence and a separate business UAT sheet.

Require the newest approved source and its exact delivery receipts.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
from collections.abc import Awaitable, Callable
from functools import partial
from io import BytesIO
from pathlib import Path
from time import perf_counter
from uuid import UUID
from weakref import WeakValueDictionary

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.build_config import BuildConfig
from core.v1.services.agents.runtime.concurrency import run_independent
from core.v1.services.build import final_evidence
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
    source_document_refs,
)
from core.v1.services.build.package_manifest import (
    CachedEntryUnavailable,
    PackageManifest,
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
from core.v1.services.github.delivery import delivery_status
from core.v1.services.lifecycle.evidence_queries import (
    display_titles,
    requirement_titles,
)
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


def _cached_workbook(
    root: Path, content: str, entity_names: dict[str, str]
) -> bytes | None:
    """Bind a reusable export to its source and check the bytes before publishing."""
    identity = hashlib.sha256(
        json.dumps(["workbook-v2", content, entity_names], sort_keys=True).encode()
    ).digest()
    cached = root / "exports" / (identity.hex() + ".bin")
    try:
        saved = cached.read_bytes()
    except FileNotFoundError:
        pass
    else:
        body = saved[32:]
        if body and hashlib.sha256(identity + body).digest() == saved[:32]:
            return body
    workbook = dataset_workbook(content, entity_names)
    if workbook:
        write_bytes_atomic(
            cached, hashlib.sha256(identity + workbook).digest() + workbook
        )
    return workbook


def _package_root(system_id: UUID) -> Path:
    """Return the project's private directory for approved Handover data."""
    return BuildConfig().AIAE_BUILD_ROOT / "handover-packages" / str(system_id)


async def require_qa_ready(
    system_id: UUID,
    storage: ArtifactStorage | None,
    inputs: dict[str, ArtifactObject],
    subject: ArtifactObject,
) -> None:
    """Check final results and retain verified bytes for preview."""
    if storage is None:
        raise ConflictError("QA approval requires the stored regression evidence.")
    await final_evidence.read_verified_regression(
        storage,
        inputs,
        subject,
        verified_cache=_package_root(system_id) / "approved-inputs",
    )


async def _baseline(
    bundle: BuildBundle,
    storage: ArtifactStorage,
    input_objects: dict[UUID, ArtifactObject],
    *,
    verified_cache: Path,
) -> str:
    """Load the exact approved test case baseline included in the handover inputs."""
    source = next(
        (item for item in bundle.inputs if item.kind == "test_case_baseline"), None
    )
    if source is None:
        raise ConflictError("Approved test baseline is unavailable or changed.")
    content = await ArtifactEvidenceService.read_verified(
        storage, input_objects[source.object_id], verified_cache=verified_cache
    )
    return content.decode("utf-8")


async def prepare_handover_uat(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
    storage: ArtifactStorage,
) -> None:
    """Prepare a missing legacy business projection outside the read path."""
    evidence = await final_evidence.approved_final_report(
        session,
        principal,
        system_id,
        artifact_id,
        storage,
        verified_cache=_package_root(system_id) / "approved-inputs",
    )
    content = await _baseline(
        evidence.bundle,
        storage,
        evidence.inputs,
        verified_cache=_package_root(system_id) / "approved-inputs",
    )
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
    """Build or retrieve the archive after checking current approval and access."""

    async def archive(manifest: PackageManifest) -> Path:
        """Serialize construction of the ZIP for this exact manifest."""
        lock = _PACKAGE_LOCKS.setdefault(manifest.path, asyncio.Lock())
        async with lock:
            return await manifest.archive(storage)

    return await _read_package(
        session, principal, system_id, artifact_id, storage, archive
    )


async def handover_entry(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
    storage: ArtifactStorage,
    path: str,
    *,
    download: bool,
) -> bytes:
    """Check the preview size against the current entry, including on recovery."""

    async def read(manifest: PackageManifest) -> bytes:
        """Fetch only the selected verified entry."""
        entry = manifest.entries.get(path)
        if not download and entry is not None and entry["bytes"] > 2_000_000:
            raise ConflictError(
                "Download the archive to inspect files larger than 2 MB."
            )
        return await manifest.read(path, storage)

    return await _read_package(
        session, principal, system_id, artifact_id, storage, read
    )


async def _read_package[T](
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
    storage: ArtifactStorage,
    read: Callable[[PackageManifest], Awaitable[T]],
) -> T:
    """Retry a damaged generated entry once, after rechecking both approvals."""
    args = session, principal, system_id, artifact_id, storage
    manifest = await handover_manifest(*args)
    try:
        return await read(manifest)
    except CachedEntryUnavailable:
        return await read(await handover_manifest(*args, rebuild=True))


async def handover_manifest(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
    storage: ArtifactStorage,
    *,
    rebuild: bool = False,
) -> PackageManifest:
    """Reuse a snapshot only after validating its current authority and lineage."""
    started = perf_counter()
    evidence = await final_evidence.approved_final_report(
        session,
        principal,
        system_id,
        artifact_id,
        storage,
        verified_cache=_package_root(system_id) / "approved-inputs",
    )
    bundle, final, input_objects = evidence.bundle, evidence.report, evidence.inputs
    delivery = await delivery_status(session, principal, system_id, artifact_id)
    if final.source_kind == "merged-development" and (
        not final.merge_sha
        or delivery.get("status") != "merged"
        or delivery.get("merge_sha") != final.merge_sha
        or delivery.get("source_sha256") != final.source_sha256
    ):
        raise ConflictError("The delivery receipt differs from the tested commit.")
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
    baseline = evidence.baseline
    labels = await requirement_titles(
        session, baseline.introduced_in_version_id, {baseline.artifact_revision}
    )
    titles = labels.get(baseline.artifact_revision, {})
    identity = json.dumps(
        {
            "version": "handover-manifest-v1",
            "operations_guide": hashlib.sha256(
                AZURE_SETUP_GUIDE.read_bytes()
            ).hexdigest(),
            "system": str(system_id),
            "requirement_titles": titles,
            "build": str(artifact_id),
            "regression": (
                str(evidence.regression.id),
                evidence.regression.checksum_sha256,
            ),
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
    path = _package_root(system_id) / (
        hashlib.sha256(identity.encode()).hexdigest() + ".json"
    )
    await session.commit()
    lock = _PACKAGE_LOCKS.setdefault(path, asyncio.Lock())
    originals = dict(sources)
    if len(originals) != len(sources):
        raise ConflictError("Duplicate source entry in handover.")
    # Inputs that need no transformation can use their signed size and fingerprint
    # for the inventory. Fetch their bytes only when that entry or the ZIP is read.
    defer = set()
    for item in bundle.inputs:
        if item.kind not in {
            "context_package",
            "data_source_catalog",
            "data_mapping_feasibility",
            "data_flow_design",
            "implementation_plan",
        }:
            continue
        obj = input_objects[item.object_id]
        media = obj.content_type.partition(";")[0]
        extension = {"text/markdown": "md", "application/json": "json"}.get(media)
        if extension is None:
            continue
        name = f"documents/{item.kind}.{extension}"
        if name in originals:
            raise ConflictError("Duplicate document in handover.")
        originals[name] = obj
        defer.add(item.object_id)
    async with lock:
        manifest = (
            None
            if rebuild
            else await asyncio.to_thread(PackageManifest.load, path, originals)
        )
        cached = manifest is not None
        if manifest is None:
            files = await _assemble_package(
                session,
                principal,
                system_id,
                artifact_id,
                storage,
                bundle,
                final,
                delivery,
                input_objects,
                task_objects,
                titles,
                defer,
            )
            manifest = await asyncio.to_thread(
                PackageManifest.publish, path, files, originals
            )
        logging.getLogger(__name__).info(
            "Handover manifest cached=%s elapsed_ms=%d",
            cached,
            (perf_counter() - started) * 1000,
        )
        return manifest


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
    task_objects: dict[UUID, ArtifactObject],
    titles: dict[str, str],
    defer: set[UUID],
) -> list[tuple[str, str | bytes, bool]]:
    """Package approved inputs, source and test evidence for handover."""
    root = _package_root(system_id)
    verified_cache = root / "approved-inputs"
    content = await _baseline(
        bundle, storage, input_objects, verified_cache=verified_cache
    )
    scope = read_business_uat_scope(content)
    if scope is None:
        raise BusinessUATPreparationRequired()
    source_hash = final.source_sha256
    cases = final.cases
    passed = sum(row["automated_result"] == "passed" for row in cases)
    summary = {
        "artifact_id": str(artifact_id),
        "automated_result_source": "final_regression",
        "development_results_file": "qa/build-evidence.json",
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
                storage,
                task_objects[UUID(task.artifact_id)],
                verified_cache=verified_cache,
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
            if item.kind != "test_case_baseline" and item.object_id not in defer
        ],
        verified_cache=verified_cache,
    )
    pending = iter(documents)
    for item in bundle.inputs:
        if item.object_id in defer:
            continue
        text = content if item.kind == "test_case_baseline" else next(pending)
        if item.kind == "requirement_baseline" and titles:
            displayed = display_titles(text, titles)
            if displayed != text:
                files.append(("evidence/approved-requirement-baseline.md", text, False))
                text = displayed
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
    if dataset_content is not None:
        workbook = await asyncio.to_thread(
            _cached_workbook, root, dataset_content, entity_names
        )
        if workbook:
            files.append(("dataset/test-data.xlsx", workbook, False))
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
                case_csv(bundle, content, delivery, scope=None, final_rows=cases),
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
                "Final regression results are in qa/automated-test-results.csv. "
                "Development checks are in qa/build-evidence.json. "
                "Business UAT is not executed; "
                "a business tester must record their own result and sign-off.\n",
                False,
            ),
        ]
    )
    await session.commit()
    from core.v1.services.build.handover_validation import qualify_handover_entries

    return qualify_handover_entries(
        bundle, content, scope, delivery, files, final_rows=cases
    )
