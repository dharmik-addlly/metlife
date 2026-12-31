"""Persist a Git-free application candidate under the existing approval boundary.

Build consumes exact approved upstream artifacts and uses the same immutable artifact,
execution, input fingerprint, review and durable-worker machinery as Planning/Prototype.
"""

import asyncio
from dataclasses import replace
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.build_config import BuildConfig
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AIProvider
from core.v1.services.agents.runtime.progress import ProgressReporter
from core.v1.services.build.checkpoint import retire_workspace
from core.v1.services.build.decisions import build_decision_answers, prior_owner_replies
from core.v1.services.build.drafting import draft_build
from core.v1.services.build.preflight import include_preflight_usage, prepare_build
from core.v1.services.build.request_scope import targeted_requests
from core.v1.services.build.schemas import BuildBundle
from core.v1.services.build.structured_generation import BuildProvider
from core.v1.services.build.task_generation import (
    draft_task_series,
    saved_build_failure,
)
from core.v1.services.lifecycle.deliverable import RenderedDeliverable
from core.v1.services.lifecycle.evidence_queries import deliverable_inputs
from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
from core.v1.services.lifecycle.execution_service import ExecutionService
from core.v1.services.lifecycle.generated_artifact_service import (
    GeneratedArtifactService,
)
from core.v1.services.lifecycle.generation_failures import (
    fail_provider,
    fail_staging,
)
from core.v1.services.lifecycle.persistence import ArtifactPersistence
from core.v1.services.lifecycle.recovery import saved_deliverable
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.requirements import RequirementsArtifactResponse
from model.database.v1 import AccessAssignment
from utils.v1.enum import AssignmentStatus, RoleKey
from utils.v1.errors import AuthorizationError, ConflictError


class BuildGenerationService:
    """Build and save a candidate without a repository, branch or remote account."""

    @staticmethod
    async def generate(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        provider: AIProvider,
        storage: ArtifactStorage,
        correlation_id: UUID,
        *,
        progress: ProgressReporter | None = None,
        approved_plan_id: UUID | None = None,
        agent_run_id: UUID | None = None,
    ) -> RequirementsArtifactResponse | None:
        """Save checked work or leave an unassigned revision open."""
        settings = BuildConfig()
        if not settings.AIAE_BUILD_ENABLED:
            raise ConflictError("Application Build is disabled on this server.")
        evidence = await ArtifactEvidenceService.load(
            session,
            principal,
            system_id,
            conversation_id,
            storage,
            artifact_kind="requirement_baseline",
            output_kind="build_candidate",
            supplemental_kinds=deliverable_inputs("build_candidate"),
        )
        if approved_plan_id is None:
            await BuildGenerationService.require_builder(session, principal, system_id)
        elif not any(
            item.artifact_id == approved_plan_id
            and item.source.category == "implementation_plan"
            for item in evidence.additional
        ):
            raise ConflictError("The approved plan changed before Build started.")
        evidence = replace(
            evidence,
            build_decision_answers=await build_decision_answers(
                session, system_id, evidence
            ),
            prior_owner_replies=await prior_owner_replies(
                session, system_id, evidence.system_version_id, principal.workspace_id
            ),
        )
        if evidence.prior is not None:
            prior = BuildBundle.model_validate_json(evidence.prior.source.content)
            if prior.status == "checks_passed":
                recovered = await saved_deliverable(
                    session, system_id, conversation_id, evidence, gate_key="build"
                )
                if recovered is not None:
                    return recovered
        handle = await ExecutionService.start(
            session,
            system_id=system_id,
            system_version_id=evidence.system_version_id,
            run_type="build_candidate",
            agent_key="build_agent",
            step_key="build",
            input_hash=evidence.fingerprint,
            source_selection_text=",".join(
                str(r.artifact_id) for r in (evidence, *evidence.additional)
            ),
            thread_id=str(conversation_id),
            model_name=gemini_config.GEMINI_BUILD_MODEL or gemini_config.GEMINI_MODEL,
            prompt_version="build-v13-tools",
            correlation_id=correlation_id,
        )
        token = targeted_requests.set(
            bool(getattr(settings, "AIAE_BUILD_TARGETED_REQUESTS", False))
            or system_id
            in getattr(settings, "AIAE_BUILD_TARGETED_REQUEST_SYSTEM_IDS", ())
        )
        try:
            preflight = BuildProvider(provider, [])
            prepared = await prepare_build(
                evidence,
                preflight,
                storage,
                [],
                progress,
                task_execution=settings.AIAE_BUILD_TASK_EXECUTION_ENABLED,
            )
            result = (
                await draft_task_series(
                    session,
                    principal,
                    system_id,
                    conversation_id,
                    provider,
                    storage,
                    correlation_id,
                    prepared,
                    settings,
                    progress,
                    after_plan_approval=approved_plan_id is not None,
                    agent_run_id=agent_run_id,
                )
                if settings.AIAE_BUILD_TASK_EXECUTION_ENABLED
                else await draft_build(provider, prepared, settings, progress)
            )
            if result is None:
                await ExecutionService.fail(
                    session,
                    handle,
                    error_code="execution_blocked",
                    result_summary="No applicable task. Build review remains open.",
                    blocked=True,
                )
                return None
            result = include_preflight_usage(result, preflight)
        except BaseException as error:
            await fail_provider(session, handle, error)
        finally:
            targeted_requests.reset(token)
        bundle = result.output
        assert isinstance(bundle, BuildBundle)
        try:
            staged = await GeneratedArtifactService.stage_json(
                storage,
                bundle.model_dump_json(),
                session=session,
                handle=handle,
            )
        except BaseException:
            await fail_staging(session, handle)
            raise
        passed = bundle.status == "checks_passed"
        persisted = await ArtifactPersistence.persist(
            session,
            principal,
            system_id,
            conversation_id,
            evidence,
            RenderedDeliverable(
                markdown=bundle.model_dump_json(),
                work_items=(),
                message_body=f"{bundle.project.title}: "
                + (
                    "checks passed."
                    if passed
                    else "checks still need attention. The latest work is saved."
                ),
            ),
            staged,
            storage,
            handle,
            artifact_kind="build_candidate",
            filename="build-candidate.json",
            gate_key="build",
            approval_roles=(RoleKey.TECHNICAL_OWNER, RoleKey.QA_LEAD) if passed else (),
            event_type="build.created",
            correlation_id=correlation_id,
            result=result,
            media_type="application/json",
            file_extension=".json",
        )
        await asyncio.to_thread(retire_workspace, settings.AIAE_BUILD_ROOT, bundle)
        if not passed:
            # Whole-project builds also have a durable candidate. Route repairable
            # findings through the same queue policy as individually delivered tasks.
            failure = saved_build_failure(None, persisted.artifact_id, bundle, settings)
            if failure.repair_key:
                raise failure
        return persisted

    @staticmethod
    async def require_builder(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
    ) -> None:
        """Require a Technical Owner or workspace administrator before execution."""
        if principal.is_workspace_admin:
            return
        assigned = await session.scalar(
            select(AccessAssignment.id).where(
                AccessAssignment.user_id == principal.user_id,
                AccessAssignment.system_id == system_id,
                AccessAssignment.role_key == RoleKey.TECHNICAL_OWNER,
                AccessAssignment.status == AssignmentStatus.ACTIVE,
            )
        )
        if assigned is None:
            raise AuthorizationError(
                "Technical Owner access is required to start Build."
            )
