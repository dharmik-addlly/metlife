"""Assemble source, actual test evidence and a separate business UAT sheet.

Require the newest approved source and its exact delivery receipts.
"""

from __future__ import annotations

import csv
import json
import re
from io import StringIO
from uuid import UUID

from defusedxml.ElementTree import fromstring
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.build.business_uat import (
    UATScope,
    baseline_details,
    business_uat_scope,
)
from core.v1.services.build.reader import BuildReader
from core.v1.services.build.schemas import BuildBundle
from core.v1.services.build.validation import files_hash
from core.v1.services.github.delivery import approved_build, delivery_status
from core.v1.services.github.task_delivery import TaskBuildReader
from core.v1.services.requirements.evidence_service import RequirementsEvidenceService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import ArtifactObject
from utils.v1.enum import ArtifactStorageStatus
from utils.v1.errors import ConflictError


def acceptance_results(bundle: BuildBundle, delivery: dict | None = None) -> list[dict]:
    """Map native executed cases to original TC IDs; absent or skipped is not pass."""
    check = bundle.checks[-1]
    reports = []
    for path, content in check.test_reports.items():
        if "acceptance" in path:
            reports.extend(fromstring(content).iter("testcase"))
    rows = []
    for case in bundle.verification.cases:
        matches = [node for node in reports if node.get("name") == case.test_name]
        status = "not_run"
        if matches:
            status = (
                "failed"
                if any(
                    node.find("failure") is not None or node.find("error") is not None
                    for node in matches
                )
                else "skipped"
                if any(node.find("skipped") is not None for node in matches)
                else "passed"
            )
        rows.append(
            {
                "test_id": case.test_id,
                "requirement_ids": case.requirement_ids,
                "test_name": case.test_name,
                "automated_result": status,
                "diagnostics": [
                    {
                        "kind": child.tag,
                        "message": (child.get("message") or child.text or "")[:2000],
                    }
                    for node in matches
                    for child in node
                    if child.tag in {"failure", "error", "skipped"}
                ],
            }
        )
    for case in bundle.verification.platform_cases:
        evidence = (delivery or {}).get("case_results", {}).get(case.test_id, {})
        passed = (
            (delivery or {}).get("status") == "merged"
            and evidence.get("status") == "passed"
            and evidence.get("capability") == case.capability
            and evidence.get("source_sha256") == files_hash(bundle.project.files)
        )
        rows.append(
            {
                "test_id": case.test_id,
                "requirement_ids": case.requirement_ids,
                "test_name": case.capability,
                "automated_result": "passed" if passed else "not_run",
            }
        )
    return rows


def case_csv(
    bundle: BuildBundle,
    baseline: str,
    delivery: dict | None = None,
    *,
    scope: UATScope | None,
) -> str:
    """Export business-only UAT or complete automated evidence with original IDs."""
    details = baseline_details(baseline)
    results = {row["test_id"]: row for row in acceptance_results(bundle, delivery)}
    if set(details) != set(results):
        raise ConflictError("Handover case baseline differs from frozen verification.")
    if scope is not None:
        scope.validate_ids(set(details))
    business = (
        {item.test_id: item for item in scope.cases if item.audience == "business"}
        if scope is not None
        else None
    )
    columns = ["Test ID", "Requirements", "Scenario", "Steps", "Expected result"]
    columns += (
        ["Workflow", "Business UAT", "Business tester", "Comments"]
        if business is not None
        else ["Tasks", "Automated result"]
    )
    output = StringIO()
    writer = csv.DictWriter(output, fieldnames=columns)
    writer.writeheader()
    for key, (title, body) in details.items():
        if business is not None and key not in business:
            continue
        expected = re.search(r"\*\*Expected result:\*\*\s*(.*)", body)
        steps = re.search(
            r"\*\*Steps:\*\*\s*([\s\S]*?)(?:- \*\*Expected result:|$)", body
        )
        row = {
            "Test ID": key,
            "Requirements": ", ".join(results[key]["requirement_ids"]),
            "Scenario": title,
            "Steps": steps[1].strip() if steps else "",
            "Expected result": expected[1].strip() if expected else "",
        }
        row.update(
            {
                "Workflow": business[key].workflow,
                "Business UAT": "not_run",
                "Business tester": "",
                "Comments": "",
            }
            if business is not None
            else {
                "Tasks": ", ".join(
                    dict.fromkeys(
                        item.task_id
                        for item in bundle.task_results
                        if key in item.test_ids
                    )
                ),
                "Automated result": results[key]["automated_result"],
            }
        )
        if business is not None and business[key].business_steps is not None:
            row["Scenario"] = business[key].business_scenario or title
            row["Steps"] = "\n".join(
                f"{index}. {step}"
                for index, step in enumerate(business[key].business_steps, 1)
            )
            row["Expected result"] = business[key].business_expected_result
        writer.writerow(
            {
                key: "'" + value
                if value.lstrip().startswith(("=", "+", "-", "@"))
                else value
                for key, value in row.items()
            }
        )
    return output.getvalue()


def uat_csv(
    bundle: BuildBundle, baseline: str, delivery: dict | None = None, *, scope: UATScope
) -> str:
    """Never infer business acceptance from technical execution or model assertions."""
    return case_csv(bundle, baseline, delivery, scope=scope)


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
    content = await RequirementsEvidenceService._read(storage, obj)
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
        payload = await RequirementsEvidenceService._read(storage, document)
        text = payload.decode("utf-8") if isinstance(payload, bytes) else payload
        extension = "json" if text.lstrip().startswith(("{", "[")) else "md"
        files.append(("documents/" + item.kind + "." + extension, text, False))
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
