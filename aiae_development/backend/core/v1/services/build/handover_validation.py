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
from core.v1.services.build.schemas import BuildBundle
from core.v1.services.build.validation import files_hash
from core.v1.services.build.verification_integrity import case_requirement_links
from utils.v1.errors import ConflictError


def qualify_handover_archive(
    bundle: BuildBundle, baseline: str, scope: UATScope, delivery: dict, data: bytes
) -> bytes:
    """Bind completed handover assertions to verified export and merge evidence."""
    cases = [
        c
        for c in bundle.verification.platform_cases
        if c.capability == "delivery.handover"
    ]
    if not cases:
        return data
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
    with ZipFile(BytesIO(data)) as archive:
        if len(archive.namelist()) != len(set(archive.namelist())):
            raise ConflictError("Duplicate handover archive entries.")
        for file in bundle.project.files:
            entry = archive.getinfo("project/" + file.path)
            if (
                archive.read(entry).decode() != file.content
                or bool((entry.external_attr >> 16) & 0o111) != file.executable
            ):
                raise ConflictError("Handover source differs from tested source.")
        qa = json.loads(archive.read("qa/build-evidence.json"))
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
        ]
        actual_links = {
            row["test_id"]: set(row["requirement_ids"]) for row in cases_in_evidence
        }
        if (
            len(actual_links) != len(cases_in_evidence)
            or actual_links != expected_links
        ):
            raise ConflictError(
                "Handover QA case links differ from the approved baseline."
            )
        uat = list(csv.DictReader(StringIO(archive.read("uat-sheet.csv").decode())))
        expected = {c.test_id for c in scope.cases if c.audience == "business"}
        if (
            {row["Test ID"] for row in uat} != expected
            or len(uat) != len(expected)
            or any(row["Business UAT"] != "not_run" for row in uat)
        ):
            raise ConflictError(
                "Handover UAT must contain only unexecuted business cases."
            )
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
        summary = json.loads(archive.read("handover-summary.json"))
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
        output = BytesIO()
        with ZipFile(output, "w") as verified:
            for entry in archive.infolist():
                verified.writestr(
                    entry, replacements.get(entry.filename, archive.read(entry))
                )
        return output.getvalue()
