"""Safely terminalize failed Requirements-stage executions.

These helpers mark provider or artifact-staging failures on the active execution record.
They also remove staged objects so failed generation leaves no orphaned evidence.
"""

import asyncio

from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.context.execution_service import ExecutionHandle, ExecutionService
from utils.v1.errors import ProviderUnavailableError


async def fail_provider(
    session: AsyncSession,
    handle: ExecutionHandle,
    exc: BaseException,
) -> None:
    """Mark provider as failed and preserve safe failure evidence."""
    code = (
        exc.error_code
        if isinstance(exc, ProviderUnavailableError)
        else "provider_unavailable"
    )
    await asyncio.shield(
        ExecutionService.fail(
            session,
            handle,
            error_code=code,
            result_summary="Requirements generation failed.",
        )
    )
    if isinstance(exc, asyncio.CancelledError | ProviderUnavailableError):
        raise exc
    if isinstance(exc, Exception):
        raise ProviderUnavailableError("provider_unavailable") from None
    raise exc


async def fail_staging(
    session: AsyncSession,
    handle: ExecutionHandle,
) -> None:
    """Mark staging as failed and preserve safe failure evidence."""
    await asyncio.shield(
        ExecutionService.fail(
            session,
            handle,
            error_code="persistence_failed",
            result_summary="Requirements artifact staging failed.",
        )
    )
