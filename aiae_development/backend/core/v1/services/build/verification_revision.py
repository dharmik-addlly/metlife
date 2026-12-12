"""Repair independently diagnosed verification fixtures.

Preserve case identity, implementation isolation and explicit review evidence.
"""

import json
from dataclasses import replace
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AISource,
)
from core.v1.services.agents.runtime.quality_review import QualityReviewError
from core.v1.services.agents.runtime.quality_review_models import (
    ArtifactQualityReview,
    CoverageCheck,
)
from core.v1.services.build.model_generation import (
    check_feedback,
    check_verification,
    generate_checked,
)
from core.v1.services.build.schemas import (
    BuildBundle,
    BuildDiagnosis,
    VerificationFileRepair,
    VerificationRevision,
    VerificationSuite,
)
from core.v1.services.build.validation import files_hash, validate_suite
from core.v1.services.build.verification_generation import (
    verification_checkpoint,
    verification_context,
)
from core.v1.services.build.verification_integrity import (
    fixed_due_date_fixtures,
    reject_duplicate_keys,
    reject_fixed_due_date_fixtures,
    validate_case_links,
)
from model.api.v1.build_runtime import BuildRuntimeProfile


def check_inherited_fixtures(suite: VerificationSuite, request: AIRequest) -> None:
    """Detect clock-dependent saved fixtures before an independent provider review."""
    issues = fixed_due_date_fixtures(suite.files, request.sources)
    if issues:
        raise QualityReviewError(
            ArtifactQualityReview(
                coverage=[
                    CoverageCheck(
                        evidence=(
                            "Fixed due-date values lack a calendar requirement."
                        ),
                        candidate_location=path,
                        status="conflict",
                        explanation=(
                            "Use clock-relative dates at " + ", ".join(locations)
                        ),
                    )
                    for path, locations in issues.items()
                ],
                decision_checks=[],
                findings=[],
            )
        )


def inherited_test_diagnosis(
    suite: VerificationSuite, error: QualityReviewError
) -> BuildDiagnosis | None:
    """Authorize a file repair only when every rejected assertion has a known path."""
    review = ArtifactQualityReview.model_validate_json(error.detail)
    problems = (
        [
            (entry.candidate_location, entry.explanation)
            for entry in review.coverage
            if entry.status != "covered"
        ]
        + [
            (entry.candidate_location, entry.explanation)
            for entry in review.decision_checks
            if entry.status != "consistent"
        ]
        + [
            (finding.location, f"{finding.issue} {finding.correction}")
            for finding in review.findings
            if finding.severity != "minor"
        ]
    )
    paths = {file.path for file in suite.files}
    affected = set()
    for location, _ in problems:
        path = location.removeprefix("verification/").partition(":")[0]
        if path not in paths:
            return None
        affected.add(path)
    if not 0 < len(affected) <= 8:
        return None
    return BuildDiagnosis(
        category="verification",
        explanation="Correct the independently reviewed gaps in the inherited tests.",
        evidence="\n".join(
            dict.fromkeys(f"{path}: {issue}" for path, issue in problems)
        )[:3000],
        affected_paths=[f"verification/{path}" for path in sorted(affected)],
    )


async def revise_verification(
    provider: AIProvider,
    request: AIRequest,
    previous: BuildBundle,
    cases: set[str],
    requirements: set[str],
    profile: BuildRuntimeProfile | None,
    cache_root: Path | None = None,
    *,
    require_all_paths: bool = False,
) -> tuple[VerificationSuite, VerificationRevision]:
    """Authorize exact diagnosed files; only independent review can accept new bytes."""
    suite = previous.verification
    diagnosis = previous.diagnoses[-1]
    allowed = {path.removeprefix("verification/") for path in diagnosis.affected_paths}
    original = {file.path: file for file in suite.files}
    if (
        diagnosis.category != "verification"
        or not allowed
        or not allowed <= original.keys()
    ):
        raise ValueError("QA revision requires exact diagnosed verification files.")
    target_ids = {
        case.test_id
        for case in suite.cases
        if any(case.test_name in original[path].content for path in allowed)
    }
    shared = any(
        path.rsplit("/", 1)[-1] == "conftest.py"
        or not any(case.test_name in original[path].content for case in suite.cases)
        for path in allowed
    )
    scoped = verification_context(request, None if shared else target_ids)
    evidence = json.dumps(
        {
            "diagnosis": diagnosis.model_dump(mode="json"),
            "original_files": [original[path].model_dump() for path in sorted(allowed)],
            **({"required_paths": sorted(allowed)} if require_all_paths else {}),
            "original_cases": [
                case.model_dump()
                for case in suite.cases
                if shared or case.test_id in target_ids
            ],
            "unchanged_contract": suite.contract,
            "original_suite_sha256": files_hash(suite.files),
            "actual_execution": check_feedback(previous.checks[-1]),
        }
    )
    current = replace(
        scoped,
        system_instruction=load_agent_prompt(AgentPromptName.BUILD_VERIFICATION_REPAIR),
        response_schema=VerificationFileRepair,
        messages=(
            *scoped.messages[1:],
            AIMessage(
                role="user",
                text=render_prompt(
                    "build/verification_revision_messages",
                    "correct_only_the_diagnosed_files_in_original",
                ),
            ),
        ),
        sources=(
            *scoped.sources,
            AISource(
                artifact_id=uuid5(NAMESPACE_URL, evidence),
                display_name="diagnosed-qa-revision.json",
                category="original_verification_and_diagnosis",
                media_type="application/json",
                content=evidence,
            ),
        ),
    )

    def assemble(value: VerificationFileRepair) -> VerificationSuite:
        """Replace only diagnosed fixtures while retaining untouched suite bytes."""
        reject_duplicate_keys(value.files)
        changed = {file.path: file for file in value.files}
        if len(changed) != len(value.files) or not changed.keys() <= allowed:
            raise ValueError("Correct only exact diagnosed test files; no new paths.")
        if require_all_paths and changed.keys() != allowed:
            missing = ", ".join(sorted(allowed - changed.keys()))
            raise ValueError(
                f"Correct every independently rejected file. Missing: {missing}"
            )
        if any(original[path] == file for path, file in changed.items()):
            raise ValueError("QA corrections must change the diagnosed file bytes.")
        return suite.model_copy(
            update={"files": [changed.get(file.path, file) for file in suite.files]}
        )

    async def validate(value: VerificationFileRepair) -> None:
        """Validate revised test identities and independently review affected cases."""
        revised = assemble(value)
        validate_suite(revised, cases, requirements, profile)
        validate_case_links(revised, request.sources)
        # Unchanged files retain their reviewed bytes. Review every case affected by
        # these edits, without authorizing unrelated changes to the frozen suite.
        edited = {file.path for file in value.files}
        cases_by_file = {
            path: {
                case.test_id
                for case in suite.cases
                if case.test_name in original[path].content
            }
            for path in edited
        }
        shared_fixture = not all(cases_by_file.values()) or any(
            path.rsplit("/", 1)[-1] == "conftest.py" for path in edited
        )
        affected = (
            {case.test_id for case in suite.cases}
            if shared_fixture
            else set().union(*cases_by_file.values())
        )
        scoped_request = verification_context(current, affected)
        if profile and profile.id == "react-fastapi":
            reject_fixed_due_date_fixtures(value.files, scoped_request.sources)
        await check_verification(
            provider,
            scoped_request,
            revised.model_copy(
                update={
                    "files": [
                        file
                        for file in revised.files
                        if shared_fixture or file.path in edited
                    ],
                    "cases": [
                        case for case in revised.cases if case.test_id in affected
                    ],
                    "platform_cases": [],
                }
            ),
            affected,
            requirements,
            profile,
        )

    path = (
        verification_checkpoint(
            current, profile, cache_root, previous.checks[-1].image_id
        )
        if cache_root
        else None
    )
    if path and path.is_file():
        repair = VerificationFileRepair.model_validate_json(path.read_text())
    else:
        repair = await generate_checked(provider, current, validate)
        if path:
            from core.v1.services.build.checkpoint import save_snapshot

            save_snapshot(path, repair)
    revised = assemble(repair)
    revision = VerificationRevision(
        previous_sha256=files_hash(suite.files),
        revised_sha256=files_hash(revised.files),
        changed_paths=[file.path for file in repair.files],
        explanation=repair.explanation,
    )
    return revised, revision
