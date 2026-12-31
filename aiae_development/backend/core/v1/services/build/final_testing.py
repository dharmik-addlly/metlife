"""Run a distinct complete regression on exact saved or merged application bytes.

This stage executes frozen tests on immutable source without model repairs.
Failed evidence remains readable and receives no approval records.
"""

import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import UUID

import httpx
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.build_config import BuildConfig
from config.v1.github_config import GitHubConfig
from core.v1.integrations.github.client import GitHubClient
from core.v1.services.agents.runtime.contracts import AIResult
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.build.acceptance_reporting import (
    acceptance_evidence,
    automated_coverage,
    regression_cases_passed,
)
from core.v1.services.build.native_contract import (
    acceptance_durations,
)
from core.v1.services.build.runner import DockerBuildRunner
from core.v1.services.build.schemas import BuildBundle, BuildCheck, BuildModel
from core.v1.services.build.validation import files_hash
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.github.delivery import delivery_status, require_passing_build
from core.v1.services.github.source_snapshot import (
    bound_source,
    require_development_head,
)
from core.v1.services.lifecycle.deliverable import RenderedDeliverable
from core.v1.services.lifecycle.evidence_queries import deliverable_inputs
from core.v1.services.lifecycle.evidence_service import (
    ApprovedEvidence,
    ArtifactEvidenceService,
)
from core.v1.services.lifecycle.execution_service import ExecutionService
from core.v1.services.lifecycle.generated_artifact_service import (
    GeneratedArtifactService,
)
from core.v1.services.lifecycle.persistence import ArtifactPersistence
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.conversation import MessageResponse
from model.api.v1.requirements import RequirementsArtifactResponse
from model.database.v1 import Approval, Execution, GitHubConnection, Message
from utils.v1.enum import RoleKey
from utils.v1.errors import AuthorizationError, ConflictError


class FinalTestReport(BuildModel):
    """Executed evidence is distinct from generation confidence and business UAT."""

    build_artifact_id: UUID
    source_sha256: str
    source_kind: str
    merge_sha: str | None
    check: BuildCheck
    cases: list[dict]
    passed: bool
    latency_ms: int = Field(ge=0)
    passed_cases: int
    failed_cases: int
    not_run_cases: int
    unexpected_tests: list[str] = Field(
        default_factory=list, exclude_if=lambda rows: not rows
    )
    skipped_cases: int = 0
    automated_pass_rate: float | None
    business_accuracy: float | None = None
    business_accuracy_basis: str = "not_measured; business UAT required"


def require_matching_runtime(check: BuildCheck, pinned: BuildCheck) -> None:
    """Keep final regression bound to the runtime used for the approved build."""
    if (
        check.image_id != pinned.image_id
        or check.runtime_id != pinned.runtime_id
        or check.runtime_sha256 != pinned.runtime_sha256
        or check.acceptance_boundary != pinned.acceptance_boundary
    ):
        raise ConflictError("Final regression differs from the approved build runtime.")


def require_build_inputs(
    bundle: BuildBundle, expected: dict[str, tuple[UUID, UUID, str]]
) -> None:
    """Require one exact input per approved dependency before execution and delivery."""
    actual = {
        item.kind: (item.artifact_id, item.object_id, item.checksum_sha256)
        for item in bundle.inputs
    }
    if len(actual) != len(bundle.inputs) or actual.keys() != expected.keys():
        raise ConflictError("The approved build has an incomplete input manifest.")
    if actual != expected:
        raise ConflictError("An approved build input is unavailable or changed.")


def require_passing_regression(report: FinalTestReport, bundle: BuildBundle) -> None:
    """Check saved native evidence even for reports predating unexpected-test flags."""
    expected = {case.test_name for case in bundle.verification.cases}
    actual, observed = acceptance_evidence(
        bundle.model_copy(update={"checks": [report.check]})
    )
    if (
        not report.passed
        or not report.check.passed
        or report.unexpected_tests
        or observed != expected
        or not regression_cases_passed(bundle, actual, merged=False)
        or not regression_cases_passed(
            bundle, report.cases, merged=report.source_kind == "merged-development"
        )
    ):
        raise ConflictError("Run the complete frozen regression before QA approval.")


async def _recover_run(
    session: AsyncSession,
    system_id: UUID,
    conversation_id: UUID,
    correlation_id: UUID,
    evidence: ApprovedEvidence,
    build_id: UUID,
    sha: str,
    tests_sha: str,
    bundle: BuildBundle,
    source_kind: str,
    merge_sha: str | None,
) -> RequirementsArtifactResponse | None:
    """Reuse this completed command, never an earlier explicit rerun."""
    prior = evidence.prior
    if prior is None:
        return None
    execution = await session.scalar(
        select(Execution).where(
            Execution.system_id == system_id,
            Execution.system_version_id == evidence.system_version_id,
            Execution.thread_id == str(conversation_id),
            Execution.correlation_id == correlation_id,
            Execution.run_type == "final_test_report",
            Execution.input_hash == evidence.fingerprint,
            Execution.output_artifact_id == prior.artifact_id,
            Execution.status == "succeeded",
        )
    )
    if not execution or not execution.checkpoint_id:
        return None
    report = FinalTestReport.model_validate_json(prior.source.content)
    if (
        report.build_artifact_id,
        report.source_sha256,
        report.check.project_sha256,
        report.check.verification_sha256,
        report.source_kind,
        report.merge_sha,
    ) != (
        build_id,
        sha,
        sha,
        tests_sha,
        source_kind,
        merge_sha,
    ):
        return None
    require_matching_runtime(report.check, bundle.checks[-1])
    if report.passed:
        require_passing_regression(report, bundle)
    message = await session.get(Message, UUID(execution.checkpoint_id))
    if message is None or message.conversation_id != conversation_id:
        return None
    approvals = list(
        await session.scalars(
            select(Approval.id).where(
                Approval.system_id == system_id,
                Approval.system_version_id == evidence.system_version_id,
                Approval.subject_id == prior.artifact_id,
                Approval.invalidated_at.is_(None),
                Approval.status.in_(("pending", "approved")),
                Approval.gate_key == "final_tests",
                Approval.input_fingerprint == evidence.fingerprint,
                Approval.subject_hash == prior.checksum_sha256,
                Approval.superseded_by_id.is_(None),
            )
        )
    )
    if report.passed and not approvals:
        raise ConflictError("This final regression review is no longer current.")
    return RequirementsArtifactResponse(
        message=MessageResponse.model_validate(message).model_copy(
            update={"artifact_ids": []}
        ),
        artifact_id=prior.artifact_id,
        approval_ids=approvals,
    )


class FinalTestingService:
    """Run frozen acceptance and developer checks without regenerating or repairing."""

    @staticmethod
    async def generate(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        storage: ArtifactStorage,
        correlation_id: UUID,
        *,
        progress: ProgressReporter | None = None,
        after_build_approval: bool = False,
    ) -> RequirementsArtifactResponse:
        """Pin the current approved build and revalidate source before/after
        execution.
        """
        scope = await ConversationScopeService.load_visible(
            session, principal, system_id, conversation_id=conversation_id
        )
        roles = {RoleKey.TECHNICAL_OWNER, RoleKey.QA_LEAD}
        if (
            not after_build_approval
            and not principal.is_workspace_admin
            and not roles.intersection(scope.system_roles)
        ):
            raise AuthorizationError(
                "An assigned reviewer or administrator must start this operation."
            )
        evidence = await ArtifactEvidenceService.load(
            session,
            principal,
            system_id,
            conversation_id,
            storage,
            artifact_kind="requirement_baseline",
            output_kind="final_test_report",
            frozen_regression=True,
            include_decisions=False,
            supplemental_kinds=deliverable_inputs("final_test_report"),
        )
        row = next(
            i for i in evidence.additional if i.source.category == "build_candidate"
        )
        bundle = BuildBundle.model_validate_json(row.source.content)
        require_passing_build(bundle)
        require_build_inputs(
            bundle,
            {
                item.source.category: (
                    item.artifact_id,
                    item.object_id,
                    item.checksum_sha256,
                )
                for item in (evidence, *evidence.additional)
                if item.source.category != "build_candidate"
            },
        )
        settings, git_settings = BuildConfig(), GitHubConfig()
        if not settings.AIAE_BUILD_ENABLED:
            raise ConflictError("Application testing is disabled on this worker.")
        sha = files_hash(bundle.project.files)
        tests_sha = files_hash(bundle.verification.files)
        delivery = await delivery_status(session, principal, system_id, row.artifact_id)
        bound = await session.scalar(
            select(GitHubConnection).where(
                GitHubConnection.system_id == system_id,
                GitHubConnection.status == "connected",
            )
        )
        source_kind, merge_sha = "saved-candidate", None
        repository = None
        if settings.requires_delivery(system_id) or delivery.get("status") == "merged":
            if (
                bound is None
                or not bound.base_sha
                or delivery.get("status") != "merged"
            ):
                raise ConflictError(
                    "Merge the exact tested candidate into development first."
                )
            source_kind, merge_sha = "merged-development", bound.base_sha
            repository = (bound.repository_id, bound.repository_full_name)
        recovered = await _recover_run(
            session,
            system_id,
            conversation_id,
            correlation_id,
            evidence,
            row.artifact_id,
            sha,
            tests_sha,
            bundle,
            source_kind,
            merge_sha,
        )
        if merge_sha and bound is not None:
            async with httpx.AsyncClient(
                timeout=git_settings.GITHUB_HTTP_TIMEOUT_SECONDS
            ) as http:
                client = GitHubClient(git_settings, http)
                if recovered is not None:
                    await require_development_head(client, bound, merge_sha)
                else:
                    source = await bound_source(client, bound, require_current=True)
                    if files_hash(source) != sha:
                        raise ConflictError(
                            "Merged development source differs from the approved build."
                        )
        if recovered is not None:
            await session.commit()
            return recovered
        handle = await ExecutionService.start(
            session,
            system_id=system_id,
            system_version_id=evidence.system_version_id,
            run_type="final_test_report",
            agent_key="application_regression",
            step_key="full_regression",
            input_hash=evidence.fingerprint,
            source_selection_text=str(row.artifact_id),
            thread_id=str(conversation_id),
            model_name="native-test-runner",
            prompt_version="final-regression-v1",
            correlation_id=correlation_id,
        )
        started = perf_counter()
        try:
            reused_check = None
            if settings.AIAE_FINAL_TEST_REUSE_RECEIPT:
                latest_check = bundle.checks[-1]
                if (
                    source_kind == "saved-candidate"
                    and latest_check.passed
                    and latest_check.purpose == "baseline"
                    and (
                        latest_check.project_sha256,
                        latest_check.verification_sha256,
                    )
                    == (sha, tests_sha)
                ):
                    try:
                        require_matching_runtime(latest_check, latest_check)
                    except ConflictError:
                        reused_check = None
                    else:
                        expected_tests = {
                            case.test_name for case in bundle.verification.cases
                        }
                        actual_cases, observed_tests = acceptance_evidence(
                            bundle.model_copy(update={"checks": [latest_check]})
                        )
                        if observed_tests == expected_tests and regression_cases_passed(
                            bundle, actual_cases, merged=False
                        ):
                            reused_check = latest_check
                if reused_check is None and evidence.prior is not None:
                    prior_report = FinalTestReport.model_validate_json(
                        evidence.prior.source.content
                    )
                    if (
                        prior_report.passed
                        and prior_report.check.purpose == "baseline"
                        and (
                            prior_report.build_artifact_id,
                            prior_report.source_sha256,
                            prior_report.check.project_sha256,
                            prior_report.check.verification_sha256,
                            prior_report.source_kind,
                            prior_report.merge_sha,
                        )
                        == (
                            row.artifact_id,
                            sha,
                            sha,
                            tests_sha,
                            source_kind,
                            merge_sha,
                        )
                    ):
                        try:
                            require_matching_runtime(prior_report.check, latest_check)
                            require_passing_regression(prior_report, bundle)
                        except ConflictError:
                            reused_check = None
                        else:
                            reused_check = prior_report.check
            if reused_check is not None:
                check = reused_check
                report_progress(
                    progress,
                    stage="application_testing",
                    step="regression",
                    status="completed",
                    severity="success",
                    message="Reused passing regression results for the approved build",
                )
            else:
                report_progress(
                    progress,
                    stage="application_testing",
                    step="regression",
                    message="Running final regression tests",
                )
                runner = DockerBuildRunner(
                    settings, bundle.checks[-1].image_id, bundle.runtime
                )
                settings.AIAE_BUILD_ROOT.mkdir(parents=True, exist_ok=True)
                with TemporaryDirectory(
                    prefix="final-",
                    dir=settings.AIAE_BUILD_ROOT,
                    ignore_cleanup_errors=True,
                ) as scratch:
                    durations = {}
                    for previous in bundle.checks:
                        durations.update(acceptance_durations(previous.test_reports))
                    check = await runner.check(
                        bundle.project,
                        bundle.verification,
                        Path(scratch),
                        0,
                        **({"case_durations": durations} if durations else {}),
                    )
                report_progress(
                    progress,
                    stage="application_testing",
                    step="regression",
                    status="completed",
                    severity="success" if check.passed else "warning",
                    duration_ms=round((perf_counter() - started) * 1000),
                    message="Final regression tests passed"
                    if check.passed
                    else "Final regression tests finished with failures",
                )
            if check.project_sha256 != sha or check.verification_sha256 != tests_sha:
                raise ConflictError(
                    "Final execution evidence differs from the pinned source or tests."
                )
            require_matching_runtime(check, bundle.checks[-1])
            # A moving repository invalidates this regression result.
            if merge_sha and bound is not None:
                await session.refresh(bound)
                if (bound.repository_id, bound.repository_full_name) != repository:
                    raise ConflictError("Development changed during final regression.")
                async with httpx.AsyncClient(
                    timeout=git_settings.GITHUB_HTTP_TIMEOUT_SECONDS
                ) as http:
                    await require_development_head(
                        GitHubClient(git_settings, http), bound, merge_sha
                    )
            cases, observed = acceptance_evidence(
                bundle.model_copy(update={"checks": [check]}), delivery
            )
            passed = sum(c["automated_result"] == "passed" for c in cases)
            failed = sum(c["automated_result"] == "failed" for c in cases)
            skipped = sum(c["automated_result"] == "skipped" for c in cases)
            expected_names = {case.test_name for case in bundle.verification.cases}
            unexpected = sorted(observed - expected_names)
            report = FinalTestReport(
                build_artifact_id=row.artifact_id,
                source_sha256=sha,
                source_kind=source_kind,
                merge_sha=merge_sha,
                check=check,
                cases=cases,
                unexpected_tests=unexpected,
                passed=check.passed
                and not unexpected
                and regression_cases_passed(
                    bundle, cases, merged=merge_sha is not None
                ),
                latency_ms=int((perf_counter() - started) * 1000),
                passed_cases=passed,
                failed_cases=failed,
                not_run_cases=len(cases) - passed - failed - skipped,
                skipped_cases=skipped,
                automated_pass_rate=passed / len(cases) if cases else None,
            )
            content = report.model_dump_json()
            result = AIResult(
                output=report,
                provider="native-execution",
                model="native-test-runner",
                input_token_count=0,
                output_token_count=0,
                latency_ms=report.latency_ms,
                response_hash=hashlib.sha256(content.encode()).hexdigest(),
            )
            staged = await GeneratedArtifactService.stage_json(
                storage, content, session=session, handle=handle
            )
            return await ArtifactPersistence.persist(
                session,
                principal,
                system_id,
                conversation_id,
                evidence,
                RenderedDeliverable(
                    markdown=content,
                    message_body="Final regression "
                    + ("passed" if report.passed else "failed"),
                    work_items=(),
                ),
                staged,
                storage,
                handle,
                artifact_kind="final_test_report",
                filename="final-test-report.json",
                gate_key="final_tests",
                approval_roles=(RoleKey.QA_LEAD,) if report.passed else (),
                event_type="test.regression_completed",
                correlation_id=correlation_id,
                result=result,
                media_type="application/json",
                file_extension=".json",
                result_summary=json.dumps(
                    {
                        "passed": report.passed,
                        "passed_cases": report.passed_cases,
                        "failed_cases": report.failed_cases,
                        "not_run_cases": report.not_run_cases,
                        "skipped_cases": report.skipped_cases,
                        "automated_pass_rate": report.automated_pass_rate,
                        "business_accuracy": None,
                        "automated_coverage": automated_coverage(bundle, cases),
                    }
                ),
            )
        except BaseException:
            await ExecutionService.fail(
                session,
                handle,
                error_code="execution_blocked",
                result_summary="Final regression did not complete.",
            )
            raise
