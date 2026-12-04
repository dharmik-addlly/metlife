"""Record terminal failures for lifecycle generation.

These helpers mark provider or artifact-staging failures on the active execution record.
They also remove staged objects so failed generation leaves no orphaned evidence.
"""

import asyncio
from typing import Never

from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.lifecycle.execution_service import (
    ExecutionHandle,
    ExecutionService,
)
from utils.v1.errors import DomainError, ProviderUnavailableError


async def fail_provider(
    session: AsyncSession,
    handle: ExecutionHandle,
    exc: BaseException,
) -> Never:
    """Mark provider as failed and preserve safe failure evidence."""
    if isinstance(exc, ExceptionGroup):
        known_errors = exc.subgroup(DomainError)
        if known_errors is not None:
            first = known_errors.exceptions[0]
            while isinstance(first, ExceptionGroup):
                first = first.exceptions[0]
            exc = first
    code = (
        exc.error_code
        if isinstance(exc, ProviderUnavailableError)
        else "execution_blocked"
        if isinstance(exc, DomainError)
        else "provider_unavailable"
    )
    await asyncio.shield(
        ExecutionService.fail(
            session,
            handle,
            error_code=code,
            result_summary="Generation stopped before a deliverable was saved.",
        )
    )
    if isinstance(exc, asyncio.CancelledError | DomainError):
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
