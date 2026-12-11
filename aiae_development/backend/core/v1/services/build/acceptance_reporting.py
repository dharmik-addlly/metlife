"""Project immutable acceptance results into machine and business-readable evidence.

Final regression, archive assembly, and archive qualification share these projections.
"""

import csv
import re
from io import StringIO

from defusedxml.ElementTree import fromstring

from core.v1.services.build.business_uat import UATScope, baseline_details
from core.v1.services.build.schemas import BuildBundle
from core.v1.services.build.validation import deferred_acceptance_cases, files_hash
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
    rows.extend(
        {
            "test_id": case.test_id,
            "requirement_ids": case.requirement_ids,
            "test_name": "Post-deployment check"
            if case.reason.startswith("Post-deployment:")
            else "Awaiting approval",
            "automated_result": "not_run",
            "deferred_reason": case.reason,
        }
        for case in bundle.deferred_cases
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
    rows = acceptance_results(bundle, delivery)
    results = {row["test_id"]: row for row in rows}
    if set(details) != set(results) or len(rows) != len(results):
        raise ConflictError("Handover case baseline differs from frozen verification.")
    expected_holds = deferred_acceptance_cases(
        baseline, {case.test_id for case in bundle.deferred_cases}
    )
    if bundle.deferred_cases != expected_holds:
        raise ConflictError("Deferred cases differ from the approved test holds.")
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
    if business is None and expected_holds:
        columns.append("Notes")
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
                "Comments": results[key].get("deferred_reason", ""),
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
        if business is None and expected_holds:
            row["Notes"] = results[key].get("deferred_reason", "")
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
