"""Roll back failed lifecycle persistence and clean up staged objects.

The cleanup helper rolls back failed baseline persistence and deletes any newly staged
artifact object. Cleanup errors are handled without hiding the original generation
failure.
"""

import asyncio

from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.lifecycle.execution_service import (
    ExecutionHandle,
    ExecutionService,
)
from core.v1.services.lifecycle.generated_artifact_service import (
    GeneratedArtifactService,
    StagedGeneratedArtifact,
)
from core.v1.storage.artifact_storage import ArtifactStorage


async def cleanup_failed_persistence(
    session: AsyncSession,
    staged: StagedGeneratedArtifact,
    storage: ArtifactStorage,
    handle: ExecutionHandle,
    error_code: str,
) -> None:
    """Remove failed persistence and clean up related state."""
    await session.rollback()
    await asyncio.shield(GeneratedArtifactService.discard(session, storage, staged))
    await asyncio.shield(
        ExecutionService.fail(
            session,
            handle,
            error_code=error_code,
            result_summary="Requirements deliverable could not be saved.",
        )
    )
