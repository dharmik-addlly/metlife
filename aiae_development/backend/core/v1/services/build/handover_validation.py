"""Qualify delivery-stage cases against actual assembled handover bytes.

Git merge evidence cannot establish a handover result. Verify the source, QA and
business-only unexecuted UAT sheet before reporting those post-delivery cases passed.
"""

import csv
import json
from io import StringIO

from core.v1.services.build.acceptance_reporting import (
    acceptance_results,
    automated_coverage,
    case_csv,
)
from core.v1.services.build.business_uat import UATScope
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
    *,
    final_rows: list[dict] | None = None,
) -> list[tuple[str, str | bytes, bool]]:
    """Validate the exact entry bytes that will be written to the ZIP once."""
    cases = [
        c
        for c in bundle.verification.platform_cases
        if c.capability == "delivery.handover"
    ]
    sha = files_hash(bundle.project.files)
    if cases and (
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

    for prefix, expected_files in (
        ("project/", bundle.project.files),
        ("qa/verification/", bundle.verification.files),
    ):
        if {path for path in indexed if path.startswith(prefix)} != {
            prefix + file.path for file in expected_files
        }:
            raise ConflictError("Handover files differ from the tested bundle.")
        for file in expected_files:
            content, executable = indexed[prefix + file.path]
            if _text(content) != file.content or executable != file.executable:
                raise ConflictError("Handover files differ from the tested bundle.")
    qa = json.loads(required("qa/build-evidence.json"))
    if (
        not bundle.checks
        or not bundle.checks[-1].passed
        or bundle.checks[-1].project_sha256 != sha
        or bundle.checks[-1].verification_sha256
        != files_hash(bundle.verification.files)
        or not qa.get("checks")
        or qa["checks"][-1] != bundle.checks[-1].model_dump(mode="json")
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
    if final_rows is not None:
        links = {row["test_id"]: set(row["requirement_ids"]) for row in final_rows}
        if len(links) != len(final_rows) or links != expected_links:
            raise ConflictError(
                "Final regression cases differ from the approved baseline."
            )
    uat = list(csv.DictReader(StringIO(required("uat-sheet.csv"))))
    expected = {c.test_id for c in scope.cases if c.audience == "business"}
    if (
        {row["Test ID"] for row in uat} != expected
        or len(uat) != len(expected)
        or any(row["Business UAT"] != "not_run" for row in uat)
    ):
        raise ConflictError("Handover UAT must contain only unexecuted business cases.")
    if not cases:
        return files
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
    if final_rows is not None:
        # Only archive qualification can add evidence after final regression.
        qualified_cases = {case.test_id for case in cases}
        qualified_rows = {row["test_id"]: row for row in results}
        results = [
            qualified_rows[row["test_id"]] if row["test_id"] in qualified_cases else row
            for row in final_rows
        ]
    summary = json.loads(required("handover-summary.json"))
    summary.update(
        acceptance_cases=results,
        automated_coverage=automated_coverage(bundle, results),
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
            bundle, baseline, qualified, scope=None, final_rows=results
        ).encode(),
    }
    return [
        (path, replacements.get(path, content), mode) for path, content, mode in files
    ]
