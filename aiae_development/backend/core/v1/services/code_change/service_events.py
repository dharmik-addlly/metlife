"""Governed local planning, editing, checking, and review for AIAE code runs."""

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
    @classmethod
    async def read(
        cls,
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        run_id: UUID,
    ) -> CodeRunResponse:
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
