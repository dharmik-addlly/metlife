"""Governed local planning, editing, checking, and review for AIAE code runs.

This component runs the configured format, lint, type, test and security checks for a
code candidate. Results are persisted as evidence and returned through the shared code-
run response.
"""

import asyncio
import hashlib
import os
import shlex
import time
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.code_change_config import CodeChangeConfig
from core.v1.services.code_change.repository import LocalRepository
from core.v1.services.code_change.service_core import _response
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
        if not CodeChangeConfig().AIAE_CODE_LOCAL_CHECKS_ENABLED:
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
        commands = run.check_commands or [["git", "diff", "--check"]]
        failures = 0
        for argv in commands:
            started_at = datetime.now(UTC)
            start = time.monotonic()
            try:
                process = await asyncio.create_subprocess_exec(
                    *argv,
                    cwd=worktree,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    env={
                        **os.environ,
                        "CI": "true",
                        "NO_COLOR": "1",
                        "GIT_TERMINAL_PROMPT": "0",
                        "npm_config_offline": "true",
                    },
                )
            except OSError as error:
                process = None
                stdout, stderr = b"", str(error).encode()
                status = "not_run"
            else:
                try:
                    stdout, stderr = await asyncio.wait_for(
                        process.communicate(), timeout=120
                    )
                    status = "passed" if process.returncode == 0 else "failed"
                except TimeoutError:
                    process.kill()
                    stdout, stderr = await process.communicate()
                    status = "timeout"
                except BaseException:
                    if process.returncode is None:
                        process.kill()
                        await process.communicate()
                    raise
            details = {
                "argv": argv,
                "duration_ms": round((time.monotonic() - start) * 1000),
                "stdout": stdout[:6000].decode(errors="replace"),
                "stderr": stderr[:6000].decode(errors="replace"),
                "output_truncated": len(stdout) > 6000 or len(stderr) > 6000,
                "changed_paths": paths,
            }
            check_id = uuid4()
            session.add(
                CodeCheckResult(
                    id=check_id,
                    run_id=run.id,
                    sequence=run.event_sequence + 1,
                    check_profile="local_allowlist_v1",
                    command_text=shlex.join(argv),
                    exit_code=process.returncode if process else None,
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
        cls._set_state(run, "review_ready" if failures == 0 else "repair_ready")
        cls._event(
            session,
            run,
            "ReviewPackageReady" if not failures else "RepairRequired",
            {
                "check_count": len(commands),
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
