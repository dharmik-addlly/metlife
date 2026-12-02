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
from core.v1.services.build.acceptance_reporting import acceptance_results
from core.v1.services.build.runner import DockerBuildRunner
from core.v1.services.build.schemas import BuildBundle, BuildCheck, BuildModel
from core.v1.services.build.validation import files_hash
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.github.delivery import delivery_status
from core.v1.services.github.source_snapshot import bound_source
from core.v1.services.lifecycle.deliverable import RenderedDeliverable
from core.v1.services.lifecycle.evidence_queries import deliverable_inputs
from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
from core.v1.services.lifecycle.execution_service import ExecutionService
from core.v1.services.lifecycle.generated_artifact_service import (
    GeneratedArtifactService,
)
from core.v1.services.lifecycle.persistence import ArtifactPersistence
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.requirements import RequirementsArtifactResponse
from model.database.v1 import GitHubConnection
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
    skipped_cases: int = 0
    automated_pass_rate: float | None
    business_accuracy: float | None = None
    business_accuracy_basis: str = "not_measured; business UAT required"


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
    ) -> RequirementsArtifactResponse:
        """Pin the current approved build and revalidate source before/after
        execution.
        """
        scope = await ConversationScopeService.load_visible(
            session, principal, system_id, conversation_id=conversation_id
        )
        roles = {RoleKey.TECHNICAL_OWNER, RoleKey.QA_LEAD}
        if not principal.is_workspace_admin and not roles.intersection(
            scope.system_roles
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
            supplemental_kinds=deliverable_inputs("final_test_report"),
        )
        row = next(
            i for i in evidence.additional if i.source.category == "build_candidate"
        )
        bundle = BuildBundle.model_validate_json(row.source.content)
        settings, git_settings = BuildConfig(), GitHubConfig()
        if not settings.AIAE_BUILD_ENABLED:
            raise ConflictError("Application testing is disabled on this worker.")
        sha = files_hash(bundle.project.files)
        delivery = await delivery_status(session, principal, system_id, row.artifact_id)
        bound = await session.scalar(
            select(GitHubConnection).where(
                GitHubConnection.system_id == system_id,
                GitHubConnection.status == "connected",
            )
        )
        source_kind, merge_sha = "saved-candidate", None
        if (
            settings.AIAE_BUILD_TASK_DELIVERY_REQUIRED
            or delivery.get("status") == "merged"
        ):
            if bound is None or delivery.get("status") != "merged":
                raise ConflictError(
                    "Merge the exact tested candidate into development first."
                )
            async with httpx.AsyncClient(
                timeout=git_settings.GITHUB_HTTP_TIMEOUT_SECONDS
            ) as http:
                source = await bound_source(
                    GitHubClient(git_settings, http), bound, require_current=True
                )
            if files_hash(source) != sha:
                raise ConflictError(
                    "Merged development source differs from the approved build."
                )
            source_kind, merge_sha = "merged-development", bound.base_sha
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
        report_progress(
            progress,
            stage="application_testing",
            step="regression",
            message="Running the complete frozen regression baseline",
        )
        try:
            runner = DockerBuildRunner(
                settings, bundle.checks[-1].image_id, bundle.runtime
            )
            settings.AIAE_BUILD_ROOT.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(
                prefix="final-",
                dir=settings.AIAE_BUILD_ROOT,
                ignore_cleanup_errors=True,
            ) as scratch:
                check = await runner.check(
                    bundle.project, bundle.verification, Path(scratch), 0
                )
            if check.project_sha256 != sha or check.verification_sha256 != files_hash(
                bundle.verification.files
            ):
                raise ConflictError(
                    "Final execution evidence differs from the pinned source or tests."
                )
            # A moving repository invalidates this regression result.
            if merge_sha:
                await session.refresh(bound)
                async with httpx.AsyncClient(
                    timeout=git_settings.GITHUB_HTTP_TIMEOUT_SECONDS
                ) as http:
                    source = await bound_source(
                        GitHubClient(git_settings, http), bound, require_current=True
                    )
                if bound.base_sha != merge_sha or files_hash(source) != sha:
                    raise ConflictError("Development changed during final regression.")
            cases = acceptance_results(
                bundle.model_copy(update={"checks": [check]}), delivery
            )
            passed = sum(c["automated_result"] == "passed" for c in cases)
            failed = sum(c["automated_result"] == "failed" for c in cases)
            skipped = sum(c["automated_result"] == "skipped" for c in cases)
            report = FinalTestReport(
                build_artifact_id=row.artifact_id,
                source_sha256=sha,
                source_kind=source_kind,
                merge_sha=merge_sha,
                check=check,
                cases=cases,
                passed=check.passed
                and all(
                    c["automated_result"] == "passed"
                    for c in cases[: len(bundle.verification.cases)]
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
