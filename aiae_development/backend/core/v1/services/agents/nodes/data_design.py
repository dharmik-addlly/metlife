"""Thin graph nodes for the four Data Design generation steps.

Each node delegates evidence, provider, validation and persistence work to the Data
Design domain service and returns checkpoint safe identifiers only.
"""

import hashlib
from uuid import UUID

from langgraph.runtime import Runtime

from core.v1.services.agents.runtime.progress import report_progress
from core.v1.services.agents.runtime.state import AgentRuntimeContext, ContextAgentState
from core.v1.services.data_design import DataDesignGenerationService
from model.api.v1.data_design import DataDesignStep
from utils.v1.errors import MappingRevisionRequired


async def _generate(
    state: ContextAgentState,
    runtime: Runtime[AgentRuntimeContext],
    step: DataDesignStep,
) -> dict[str, object]:
    """Generate one step and return only durable result identifiers."""
    context = runtime.context
    if context is None:
        raise RuntimeError("Agent runtime context is required.")
    selected = (
        state.get("data_design_source_ids") if step is DataDesignStep.SOURCES else None
    )
    response = await DataDesignGenerationService.generate(
        context.session,
        context.principal,
        UUID(state["system_id"]),
        UUID(state["conversation_id"]),
        context.provider,
        context.storage,
        context.correlation_id,
        step,
        progress=runtime.stream_writer,
        mapping_blocker=state.get("data_mapping_blocker"),
        source_artifact_ids=[UUID(item) for item in selected]
        if selected is not None
        else None,
    )
    context.results.set(f"data_design_{step.value}", response)
    return {
        "data_design_step": step.value,
        "data_mapping_blocker": None,
        "data_design_artifact_id": str(response.artifact_id),
        "approval_ids": [str(item) for item in response.approval_ids],
        "phase": (
            "data_mapping_started"
            if step is DataDesignStep.SOURCES
            else f"waiting_for_data_{step.value}_approval"
        ),
    }


async def data_sources_agent(
    state: ContextAgentState, runtime: Runtime[AgentRuntimeContext]
) -> dict[str, object]:
    """Generate the source inventory."""
    return await _generate(state, runtime, DataDesignStep.SOURCES)


async def data_mapping_agent(
    state: ContextAgentState, runtime: Runtime[AgentRuntimeContext]
) -> dict[str, object]:
    """Generate field mappings and feature feasibility."""
    return await _generate(state, runtime, DataDesignStep.MAPPING)


async def data_flow_agent(
    state: ContextAgentState, runtime: Runtime[AgentRuntimeContext]
) -> dict[str, object]:
    """Generate the end to end data flow."""
    return await _generate(state, runtime, DataDesignStep.FLOW)


async def data_model_agent(
    state: ContextAgentState, runtime: Runtime[AgentRuntimeContext]
) -> dict[str, object]:
    """Generate the logical entity relationship model."""
    try:
        return await _generate(state, runtime, DataDesignStep.MODEL)
    except MappingRevisionRequired as error:
        context = runtime.context
        if context is None or context.agent_run_id is None:
            raise
        diagnosis = hashlib.sha256(error.message.encode()).hexdigest()
        if state.get("data_mapping_repair_sha256") == diagnosis:
            raise
        report_progress(
            runtime.stream_writer,
            stage="data_mapping",
            step="repairing_mapping",
            message="Updating field mapping to support the approved workflow",
        )
        return {
            "phase": "data_mapping_repair",
            "data_mapping_blocker": error.message,
            "data_mapping_repair_sha256": diagnosis,
        }


__all__ = [
    "data_flow_agent",
    "data_mapping_agent",
    "data_model_agent",
    "data_sources_agent",
]
