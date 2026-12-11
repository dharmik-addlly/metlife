"""Record terminal failures for lifecycle generation.

These helpers mark provider or artifact-staging failures on the active execution record.
They also remove staged objects so failed generation leaves no orphaned evidence.
"""

import asyncio
import json
import logging
from typing import Never

from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.runtime.quality_review import (
    InvalidReviewResponseError,
    QualityReviewError,
)
from core.v1.services.lifecycle.execution_service import (
    ExecutionHandle,
    ExecutionService,
)
from utils.v1.errors import DomainError, ProviderUnavailableError, error_path

logger = logging.getLogger(__name__)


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
    unexpected = isinstance(exc, Exception) and not isinstance(exc, DomainError)
    if unexpected:
        logger.error(
            "Generation failed locally: execution_id=%s error_type=%s path=%s",
            handle.id,
            type(exc).__name__,
            error_path(exc),
        )
    code = (
        exc.error_code
        if isinstance(exc, ProviderUnavailableError)
        else "execution_blocked"
        if isinstance(exc, DomainError)
        else "generation_failed"
        if unexpected
        else "execution_blocked"
    )
    summary = "Generation stopped before a deliverable was saved."
    if isinstance(exc, QualityReviewError | InvalidReviewResponseError):
        findings = []
        if isinstance(exc, QualityReviewError):
            findings = [
                {
                    key: value[:2000] if isinstance(value, str) else value
                    for key, value in finding.items()
                    if key
                    in {
                        "item_key",
                        "location",
                        "issue",
                        "correction",
                        "severity",
                        "confidence",
                    }
                }
                for finding in json.loads(exc.detail)["findings"][:20]
            ]
        if findings:
            first = findings[0]
            target = first.get("item_key") or first["location"]
            message = (
                f"Generated output failed quality review: {target[:200]}. "
                f"{' '.join(first['issue'].split())[:600]} "
                f"Correction: {' '.join(first['correction'].split())[:600]}"
            )
            if len(findings) > 1:
                message += f" ({len(findings) - 1} additional review findings.)"
        else:
            message = (
                "The AI quality review could not be validated. "
                "Retry the review; no passing result was recorded."
            )
        exc.message = message
        exc.args = (message,)
        summary = json.dumps(
            {
                "failure_type": type(exc).__name__,
                "message": message,
                "review_findings": findings,
                **(
                    {"review_validation": exc.diagnostics}
                    if isinstance(exc, InvalidReviewResponseError) and exc.diagnostics
                    else {}
                ),
            }
        )
    await asyncio.shield(
        ExecutionService.fail(
            session,
            handle,
            error_code=code,
            result_summary=summary,
        )
    )
    if isinstance(exc, asyncio.CancelledError | DomainError):
        raise exc
    if unexpected:
        raise DomainError(
            "Generation stopped before the deliverable could be saved. Try again."
        ) from None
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
