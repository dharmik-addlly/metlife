"""Roll back failed lifecycle persistence and clean up staged objects.

The cleanup helper rolls back failed baseline persistence and deletes any newly staged
artifact object. Cleanup errors are handled without hiding the original generation
failure.
"""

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
from utils.v1.async_cleanup import finish_before_cancel


async def cleanup_failed_persistence(
    session: AsyncSession,
    staged: StagedGeneratedArtifact,
    storage: ArtifactStorage,
    handle: ExecutionHandle,
    error_code: str,
) -> None:
    """Remove failed persistence and clean up related state."""

    async def discard_and_fail() -> None:
        """Keep cleanup and failure recording together across cancellation."""
        try:
            await session.rollback()
            await GeneratedArtifactService.discard(session, storage, staged)
        finally:
            await ExecutionService.fail(
                session,
                handle,
                error_code=error_code,
                result_summary="Requirements deliverable could not be saved.",
            )

    await finish_before_cancel(discard_and_fail())
