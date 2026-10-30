"""Code-run commands carried by the existing agent stream.

This module prepares non-streaming code-run control actions such as start, plan
decisions, review decisions and run controls. It validates provider requirements and
converts the result into the common agent stream contract.
"""

from collections.abc import AsyncIterator
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.runtime.contracts import AIProvider
from core.v1.services.agents.workflow.types import AgentStreamEvent, PreparedAgentStream
from core.v1.services.code_change.build_workflow import CodeBuildWorkflow
from core.v1.services.code_change.service import CodeChangeService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.build_code import (
    CodeRunControlAction,
    DecideCodePlanAction,
    DecideCodeReviewAction,
    StartCodeAction,
)
from utils.v1.errors import ProviderUnavailableError

CodeCommandAction = (
    StartCodeAction
    | DecideCodePlanAction
    | DecideCodeReviewAction
    | CodeRunControlAction
)


class CodeCommandPreparer:
    """Define the data and behavior for code command preparer."""

    @staticmethod
    async def _prepare_code_command(
        *,
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        payload: CodeCommandAction,
        provider: AIProvider | None,
        storage: ArtifactStorage,
        correlation_id: UUID,
    ) -> PreparedAgentStream:
        """Prepare code command for the next backend operation."""
        if isinstance(payload, StartCodeAction):
            if provider is None:
                raise ProviderUnavailableError("provider_not_configured")
            result = await CodeChangeService.create(
                session,
                principal,
                system_id,
                payload,
                provider,
                storage,
                correlation_id,
            )
            event_name = "code_plan_proposed"
        elif isinstance(payload, DecideCodePlanAction):
            result = await CodeChangeService.decide(
                session,
                principal,
                system_id,
                payload.run_id,
                payload,
                correlation_id,
            )
            event_name = "code_plan_decided"
        elif isinstance(payload, DecideCodeReviewAction):
            result = await CodeBuildWorkflow.decide_review(
                session,
                principal,
                system_id,
                payload.run_id,
                payload,
                correlation_id,
            )
            event_name = "code_review_decided"
        else:
            operation = {
                "pause_code": CodeChangeService.pause,
                "resume_code": CodeChangeService.resume,
                "cancel_code": CodeChangeService.cancel,
            }[payload.action]
            result = await operation(
                session, principal, system_id, payload.run_id, correlation_id
            )
            event_name = {
                "pause_code": "code_run_paused",
                "resume_code": "code_run_resumed",
                "cancel_code": "code_run_cancelled",
            }[payload.action]

        async def events() -> AsyncIterator[AgentStreamEvent]:
            """Load and return ordered events for code command preparer."""
            yield AgentStreamEvent(
                name=event_name,
                data={
                    "system_id": str(system_id),
                    "run_id": str(result.id),
                    "state": result.state,
                    "plan_hash": result.plan_hash,
                },
            )

        return PreparedAgentStream(
            conversation_id=None,
            run_id=result.id,
            events=events(),
            updates=None,
        )
