"""Unified application boundary for governed agent workflows and chat.

This module prepares the long-running code build action and connects it to the code-
build workflow. It streams progress for the same governed run while preserving its run
and conversation identifiers.
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import suppress
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.code_change_config import CodeChangeConfig
from core.v1.services.agents.runtime.contracts import AIProvider
from core.v1.services.agents.workflow.types import (
    AgentStreamEvent,
    PreparedAgentStream,
)
from core.v1.services.code_change.build_workflow import CodeBuildWorkflow
from core.v1.services.code_change.service import CodeChangeService
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.context import (
    BuildCodeAction,
)
from utils.v1.errors import ConflictError


class CodeStreamPreparer:
    """Define the data and behavior for code stream preparer."""

    @staticmethod
    async def _prepare_code_stream(
        *,
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        payload: BuildCodeAction,
        provider: AIProvider,
        correlation_id: UUID,
    ) -> PreparedAgentStream:
        """Prepare code stream for the next backend operation."""
        if not CodeChangeConfig().AIAE_CODE_LOCAL_CHECKS_ENABLED:
            raise ConflictError("Local code checks are disabled on this server.")
        run = await CodeChangeService._load(
            session, principal, system_id, payload.run_id
        )
        await CodeChangeService._require_operator(session, principal, run)
        if run.state not in {
            "workspace_ready",
            "edits_ready",
            "repair_ready",
            "review_ready",
            "awaiting_review_approval",
        }:
            raise ConflictError("Run is not ready for the build workflow.")

        async def events() -> AsyncIterator[AgentStreamEvent]:
            """Load and return ordered events for code stream preparer."""
            queue: asyncio.Queue[AgentStreamEvent | Exception | None] = asyncio.Queue()

            async def report(step: str, state: str) -> None:
                """Build the validation report for code stream preparer."""
                await queue.put(
                    AgentStreamEvent(
                        name="code_run_progress",
                        data={
                            "system_id": str(system_id),
                            "run_id": str(payload.run_id),
                            "step": step,
                            "state": state,
                        },
                    )
                )

            async def execute() -> None:
                """Execute code stream preparer with the approved runtime context."""
                try:
                    result = await CodeBuildWorkflow.run(
                        session,
                        principal,
                        system_id,
                        payload.run_id,
                        provider,
                        correlation_id,
                        on_progress=report,
                    )
                    await report("complete", result.state)
                except Exception as error:
                    await queue.put(error)
                finally:
                    await queue.put(None)

            task = asyncio.create_task(execute())
            try:
                yield AgentStreamEvent(
                    name="code_run_started",
                    data={"system_id": str(system_id), "run_id": str(payload.run_id)},
                )
                while (item := await queue.get()) is not None:
                    if isinstance(item, Exception):
                        raise item
                    yield item
            finally:
                if not task.done():
                    task.cancel()
                with suppress(asyncio.CancelledError):
                    await task

        return PreparedAgentStream(
            conversation_id=None,
            run_id=payload.run_id,
            events=events(),
            updates=None,
        )
