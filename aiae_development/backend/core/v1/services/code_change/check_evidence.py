"""Read command evidence from its authoritative result rows.

Build, repair, and review services share this reader so progress events only need
result references. Command arguments and bounded output keep their existing API shape.
"""

import shlex
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from model.database.v1 import CodeCheckResult


def check_payload(result: CodeCheckResult) -> dict:
    """Return the existing API and model-input shape from a persisted check."""
    return {
        **(result.details or {}),
        "argv": (result.details or {}).get("argv", shlex.split(result.command_text)),
        "status": result.status,
        "exit_code": result.exit_code,
    }


async def load_checks(
    session: AsyncSession, run_id: UUID, *, after: int = 0
) -> list[CodeCheckResult]:
    """Return ordered command results, optionally after a particular edit event."""
    return list(
        (
            await session.scalars(
                select(CodeCheckResult)
                .where(
                    CodeCheckResult.run_id == run_id,
                    CodeCheckResult.sequence > after,
                )
                .order_by(CodeCheckResult.sequence)
            )
        ).all()
    )
