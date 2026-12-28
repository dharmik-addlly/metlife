"""Generate a folder-based Build candidate through the public domain service.

Only durable identifiers enter graph state. The candidate artifact contains actual
check results; a failing candidate never creates approval requests or advances stage.
"""

from functools import partial
from uuid import UUID

from langgraph.runtime import Runtime

from core.v1.services.agents.runtime.progress import report_progress
from core.v1.services.agents.runtime.state import (
    AgentRuntimeContext,
    ContextAgentState,
    require_agent_context,
)
from core.v1.services.build import BuildGenerationService
from utils.v1.errors import ArtifactInputsChanged


async def build_agent(
    state: ContextAgentState,
    runtime: Runtime[AgentRuntimeContext],
) -> dict[str, object]:
    """Build, check and repair the current approved plan and prototype."""
    context = require_agent_context(runtime.context)
    generate = partial(
        BuildGenerationService.generate,
        context.session,
        context.principal,
        UUID(state["system_id"]),
        UUID(state["conversation_id"]),
        context.provider,
        context.storage,
        context.correlation_id,
        progress=runtime.stream_writer,
        approved_plan_id=context.approved_plan_id,
        agent_run_id=context.agent_run_id,
    )
    try:
        response = await generate()
    except ArtifactInputsChanged:
        report_progress(
            runtime.stream_writer,
            stage="build",
            step="refresh_inputs",
            message="Applying updated project inputs and resuming the build",
        )
        response = await generate()
    if response is None:
        report_progress(
            runtime.stream_writer,
            stage="build",
            step="no_applicable_revision",
            status="completed",
            message="No approved task matched a current correction. "
            "No changes were made. Build review remains open.",
        )
        return {"phase": "build_revision", "approval_ids": []}
    context.results.set("build", response)
    return {
        "build_artifact_id": str(response.artifact_id),
        "approval_ids": [str(i) for i in response.approval_ids],
        "phase": "waiting_for_build_approval"
        if response.approval_ids
        else "build_revision",
    }
