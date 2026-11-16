"""Governed local planning, editing, checking, and review for AIAE code runs.

This component appends and reads ordered code-run events. Events provide the durable
history used by streaming, recovery, review and audit responses.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.code_change.service_core import _response
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.code_change import (
    CodeEventResponse,
    CodeRunResponse,
)
from model.database.v1 import (
    CodeRunEvent,
)


class _CodeChangeEvents:
    """Define the data and behavior for code change events."""

    @classmethod
    async def read(
        cls,
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        run_id: UUID,
    ) -> CodeRunResponse:
        """Read and return code change events."""
        return _response(await cls._load(session, principal, system_id, run_id))

    @classmethod
    async def events(
        cls,
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        run_id: UUID,
        after: int,
    ) -> list[CodeEventResponse]:
        """Load and return ordered events for code change events."""
        await cls._load(session, principal, system_id, run_id)
        rows = (
            await session.scalars(
                select(CodeRunEvent)
                .where(CodeRunEvent.run_id == run_id, CodeRunEvent.sequence > after)
                .order_by(CodeRunEvent.sequence)
                .limit(200)
            )
        ).all()
        return [
            CodeEventResponse.model_validate(
                {
                    "sequence": row.sequence,
                    "event_type": row.event_type,
                    "payload": row.payload,
                    "actor_id": row.actor_id,
                    "correlation_id": row.correlation_id,
                    "created_at": row.created_at,
                }
            )
            for row in rows
        ]
