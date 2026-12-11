"""Qualify delivery-stage cases against actual assembled handover bytes.

Git merge evidence cannot establish a handover result. Verify the source, QA and
business-only unexecuted UAT sheet before reporting those post-delivery cases passed.
"""

import csv
import json
from io import BytesIO, StringIO
from zipfile import ZipFile

from core.v1.services.build.acceptance_reporting import acceptance_results, case_csv
from core.v1.services.build.business_uat import UATScope
from core.v1.services.build.reader import BuildReader
from core.v1.services.build.schemas import BuildBundle
from core.v1.services.build.validation import files_hash
from core.v1.services.build.verification_integrity import case_requirement_links
from utils.v1.errors import ConflictError


def _text(content: str | bytes | None) -> str | None:
    """Decode a text entry while leaving existing strings unchanged."""
    return content.decode("utf-8") if isinstance(content, bytes) else content


def qualify_handover_entries(
    bundle: BuildBundle,
    baseline: str,
    scope: UATScope,
    delivery: dict,
    files: list[tuple[str, str | bytes, bool]],
) -> list[tuple[str, str | bytes, bool]]:
    """Validate the exact entry bytes that will be written to the ZIP once."""
    cases = [
        c
        for c in bundle.verification.platform_cases
        if c.capability == "delivery.handover"
    ]
    if not cases:
        return files
    sha = files_hash(bundle.project.files)
    if (
        delivery.get("status") != "merged"
        or delivery.get("source_sha256") != sha
        or not all(
            delivery.get(key) is True
            for key in (
                "tests_gate_passed",
                "source_policy_passed",
                "other_refs_unchanged",
            )
        )
    ):
        raise ConflictError(
            "Handover qualification requires exact completed Git evidence."
        )
    indexed = {path: (content, executable) for path, content, executable in files}
    if len(indexed) != len(files):
        raise ConflictError("Duplicate handover archive entries.")

    def required(path: str) -> str:
        """Require a named evidence file before validating its contents."""
        if path not in indexed:
            raise ConflictError("Missing handover evidence: " + path)
        return _text(indexed[path][0]) or ""

    for file in bundle.project.files:
        content, executable = indexed.get("project/" + file.path, (None, False))
        if _text(content) != file.content or executable != file.executable:
            raise ConflictError("Handover source differs from tested source.")
    qa = json.loads(required("qa/build-evidence.json"))
    if (
        not bundle.checks[-1].passed
        or bundle.checks[-1].project_sha256 != sha
        or qa["checks"][-1]["project_sha256"] != sha
        or qa["checks"][-1]["verification_sha256"]
        != files_hash(bundle.verification.files)
    ):
        raise ConflictError("Handover QA is not bound to the tested source.")
    expected_links = case_requirement_links(baseline)
    cases_in_evidence = [
        *qa["verification"]["cases"],
        *qa["verification"]["platform_cases"],
        *qa.get("deferred_cases", []),
    ]
    actual_links = {
        row["test_id"]: set(row["requirement_ids"]) for row in cases_in_evidence
    }
    if len(actual_links) != len(cases_in_evidence) or actual_links != expected_links:
        raise ConflictError("Handover QA case links differ from the approved baseline.")
    uat = list(csv.DictReader(StringIO(required("uat-sheet.csv"))))
    expected = {c.test_id for c in scope.cases if c.audience == "business"}
    if (
        {row["Test ID"] for row in uat} != expected
        or len(uat) != len(expected)
        or any(row["Business UAT"] != "not_run" for row in uat)
    ):
        raise ConflictError("Handover UAT must contain only unexecuted business cases.")
    qualified = delivery | {
        "case_results": delivery.get("case_results", {})
        | {
            case.test_id: {
                "capability": case.capability,
                "status": "passed",
                "source_sha256": sha,
                "evidence": "validated_handover_archive",
            }
            for case in cases
        }
    }
    results = acceptance_results(bundle, qualified)
    summary = json.loads(required("handover-summary.json"))
    summary.update(
        acceptance_cases=results,
        acceptance_pass_percentage=100
        * sum(c["automated_result"] == "passed" for c in results)
        / len(results),
        handover_evidence={
            "source_sha256": sha,
            "source_files": len(bundle.project.files),
            "business_uat_cases": len(uat),
            "business_uat": "not_run",
            "case_ids": [c.test_id for c in cases],
            "verified_case_links": len(actual_links),
        },
    )
    replacements = {
        "handover-summary.json": json.dumps(summary, indent=2).encode(),
        "qa/automated-test-results.csv": case_csv(
            bundle, baseline, qualified, scope=None
        ).encode(),
    }
    return [
        (path, replacements.get(path, content), mode) for path, content, mode in files
    ]


def qualify_handover_archive(
    bundle: BuildBundle, baseline: str, scope: UATScope, delivery: dict, data: bytes
) -> bytes:
    """Qualify an already assembled archive when supplied by an existing caller."""
    if not any(
        case.capability == "delivery.handover"
        for case in bundle.verification.platform_cases
    ):
        return data
    with ZipFile(BytesIO(data)) as archive:
        files = [
            (
                entry.filename,
                archive.read(entry),
                bool((entry.external_attr >> 16) & 0o111),
            )
            for entry in archive.infolist()
        ]
    return BuildReader._zip(
        qualify_handover_entries(bundle, baseline, scope, delivery, files)
    )
