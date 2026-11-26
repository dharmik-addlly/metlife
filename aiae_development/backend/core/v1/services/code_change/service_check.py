"""Governed local planning, editing, checking, and review for AIAE code runs.

This component runs the configured format, lint, type, test and security checks for a
code candidate. Results are persisted as evidence and returned through the shared code-
run response.
"""

import hashlib
import shlex
import time
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.code_change_config import CodeChangeConfig
from core.v1.services.code_change.check_execution import execute_check
from core.v1.services.code_change.edit_authority import require_edit_authority
from core.v1.services.code_change.repository import LocalRepository
from core.v1.services.code_change.service_core import _response
from core.v1.services.code_change.verification import approved_profiles
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.code_change import (
    CodeRunResponse,
)
from model.database.v1 import CodeCheckResult
from utils.v1.errors import (
    ConflictError,
)


class _CodeChangeCheck:
    """Define the data and behavior for code change check."""

    @classmethod
    async def check(
        cls,
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        run_id: UUID,
        correlation_id: UUID,
    ) -> CodeRunResponse:
        """Run the required checks for code change check."""
        if not CodeChangeConfig().AIAE_CODE_CHECKS_ENABLED:
            raise ConflictError("Local code checks are disabled on this server.")
        run = await cls._load(session, principal, system_id, run_id, lock=True)
        if run.state != "edits_ready":
            raise ConflictError("Run has no unchecked edit candidate.")
        await cls._require_operator(session, principal, run)
        await cls._approved_package(
            session, system_id, run.system_version_id, run.context_package_id
        )
        repo = await cls._repository(system_id, run.repo_path)
        worktree = repo.worktree(run.id, run.worktree_path)
        paths, _ = await LocalRepository.diff(worktree, run.allowed_paths)
        if not paths:
            raise ConflictError("No changed files to check.")
        await require_edit_authority(cls, session, principal, run)
        profiles = await approved_profiles(session, run)
        failures = 0
        reports = repo.workspace_root / ".check-reports" / str(run.id) / uuid4().hex
        for profile in profiles:
            started_at = datetime.now(UTC)
            start = time.monotonic()
            details = await execute_check(
                profile, worktree, reports / f"{uuid4().hex}.xml"
            )
            status = details.pop("status")
            exit_code = details.pop("exit_code")
            details.update(
                duration_ms=round((time.monotonic() - start) * 1000),
                changed_paths=paths,
            )
            check_id = uuid4()
            session.add(
                CodeCheckResult(
                    id=check_id,
                    run_id=run.id,
                    sequence=run.event_sequence + 1,
                    check_profile="project_verification_v2",
                    command_text=shlex.join(details["argv"]),
                    exit_code=exit_code,
                    status=status,
                    started_at=started_at,
                    completed_at=datetime.now(UTC),
                    details=details,
                )
            )
            cls._event(
                session,
                run,
                "CheckFinished",
                {"check_result_id": str(check_id), "status": status},
                principal.user_id,
                correlation_id,
            )
            if status != "passed":
                failures += 1
        try:
            final_paths, final_diff = await LocalRepository.diff(
                worktree, run.allowed_paths
            )
        except ConflictError:
            cls._set_state(run, "blocked")
            cls._event(
                session,
                run,
                "ScopeViolation",
                {"during": "local_checks"},
                principal.user_id,
                correlation_id,
            )
            await session.commit()
            await session.refresh(run)
            return _response(run)
        await require_edit_authority(cls, session, principal, run, lock=True)
        cls._set_state(run, "review_ready" if failures == 0 else "repair_ready")
        cls._event(
            session,
            run,
            "ReviewPackageReady" if not failures else "RepairRequired",
            {
                "check_count": len(profiles),
                "failure_count": failures,
                "changed_paths": final_paths,
                "diff_sha256": hashlib.sha256(final_diff.encode()).hexdigest(),
            },
            principal.user_id,
            correlation_id,
        )
        await session.commit()
        await session.refresh(run)
        return _response(run)
