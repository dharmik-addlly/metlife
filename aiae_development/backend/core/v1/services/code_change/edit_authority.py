"""Validate the scope of an approved code edit.

Reject paths, files and commands outside the authorized repository and task boundary.
"""

from datetime import UTC, datetime

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import Approval, CodeRun, System
from utils.v1.enum import ApprovalStatus
from utils.v1.errors import ConflictError


async def require_edit_authority(
    service: type,
    session: AsyncSession,
    principal: CurrentPrincipal,
    run: CodeRun,
    *,
    lock: bool = False,
) -> None:
    """Refresh authority after generation and lock decision rows during writes."""
    await service._require_operator(session, principal, run)
    package = await service._approved_package(
        session,
        run.system_id,
        run.system_version_id,
        run.context_package_id,
        lock=lock,
    )
    if package.checksum_sha256 != run.context_fingerprint:
        raise ConflictError("Context Package changed; create and approve a new plan.")
    version_query = select(System.working_version_id).where(System.id == run.system_id)
    approval_query = select(Approval.id).where(
        Approval.subject_type == "code_run",
        Approval.subject_id == run.id,
        Approval.system_id == run.system_id,
        Approval.system_version_id == run.system_version_id,
        Approval.gate_key == "code_plan",
        Approval.status == ApprovalStatus.APPROVED,
        Approval.subject_hash == run.plan_hash,
        Approval.invalidated_at.is_(None),
        Approval.superseded_by_id.is_(None),
        or_(Approval.valid_from.is_(None), Approval.valid_from <= datetime.now(UTC)),
        or_(Approval.valid_until.is_(None), Approval.valid_until > datetime.now(UTC)),
    )
    if lock:
        version_query = version_query.with_for_update(read=True)
        approval_query = approval_query.with_for_update(read=True)
    if await session.scalar(version_query) != run.system_version_id:
        raise ConflictError("Working version changed; create and approve a new plan.")
    if await session.scalar(approval_query) is None:
        raise ConflictError("Code plan approval changed; no patch was applied.")
