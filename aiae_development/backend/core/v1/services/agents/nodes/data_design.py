"""Thin graph nodes for the four Data Design generation steps.

Each node delegates evidence, provider, validation and persistence work to the Data
Design domain service and returns checkpoint safe identifiers only.
"""

import hashlib
import re
from uuid import UUID

from langgraph.runtime import Runtime

from core.v1.services.agents.runtime.progress import report_progress
from core.v1.services.agents.runtime.state import (
    AgentRuntimeContext,
    ContextAgentState,
    require_agent_context,
)
from core.v1.services.data_design import DataDesignGenerationService
from core.v1.services.data_design.model_integrity import FlowRevisionRequired
from model.api.v1.data_design import DataDesignStep
from utils.v1.errors import MappingRevisionRequired


async def _generate(
    state: ContextAgentState,
    runtime: Runtime[AgentRuntimeContext],
    step: DataDesignStep,
) -> dict[str, object]:
    """Generate one step and return only durable result identifiers."""
    context = require_agent_context(runtime.context)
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
        review_origin=(
            context.data_review_origin[1]
            if context.data_review_origin
            and context.data_review_origin[0] == f"data_{step.value}_agent"
            else None
        ),
        mapping_blocker=(
            state.get("flow_write_blocker")
            if step is DataDesignStep.FLOW
            else state.get("data_mapping_blocker")
        ),
        generated_write_reference=state.get("generated_write_reference")
        if step is DataDesignStep.FLOW and state.get("phase") == "data_flow_repair"
        else None,
        failed_model_diagnosis=state.get("flow_write_repair_sha256")
        if step is DataDesignStep.FLOW
        else None,
        blocked_model_reference=state.get("blocked_model_reference")
        if step is DataDesignStep.MODEL and state.get("mapping_repair_steps")
        else None,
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
    blocker = state.get("data_mapping_blocker")
    if (
        state.get("phase") == "data_mapping_repair"
        and blocker
        and state.get("data_mapping_repair_sha256")
        == hashlib.sha256(blocker.encode()).hexdigest()
    ):
        # Old checkpoints predate application-generated ER fields. Re-evaluate
        # the approved flow before requesting a change to its approved mapping.
        return {
            "phase": "data_model_started",
            "data_mapping_blocker": None,
            "data_mapping_repair_sha256": "",
        }
    return await _generate(state, runtime, DataDesignStep.MAPPING)


async def data_flow_agent(
    state: ContextAgentState, runtime: Runtime[AgentRuntimeContext]
) -> dict[str, object]:
    """Generate the end to end data flow."""
    result = await _generate(state, runtime, DataDesignStep.FLOW)
    return {**result, "generated_write_reference": None, "flow_write_blocker": None}


async def data_model_agent(
    state: ContextAgentState, runtime: Runtime[AgentRuntimeContext]
) -> dict[str, object]:
    """Generate the logical entity relationship model."""
    try:
        result = await _generate(state, runtime, DataDesignStep.MODEL)
        return {
            **result,
            "data_mapping_repair_sha256": "",
            "mapping_repair_steps": [],
            "blocked_model_reference": None,
            "flow_write_blocker": None,
            "generated_write_reference": None,
            "flow_write_repair_sha256": "",
        }
    except FlowRevisionRequired as error:
        diagnosis = error.diagnosis
        if state.get("flow_write_repair_sha256") == diagnosis:
            raise
        report_progress(
            runtime.stream_writer,
            stage="data_flow",
            step="repairing_flow",
            message="Updating creation steps for required ER fields",
        )
        return {
            "phase": "data_flow_repair",
            "flow_write_blocker": error.message,
            "generated_write_reference": error.generated_write_reference,
            "flow_write_repair_sha256": diagnosis,
        }
    except MappingRevisionRequired as error:
        context = runtime.context
        if context is None or context.agent_run_id is None:
            raise
        steps = sorted(set(re.findall(r"\bSTEP-\d{3}\b", error.message)))
        key = ",".join(steps) or error.message
        diagnosis = hashlib.sha256(f"er-v2:{key}".encode()).hexdigest()
        attempted = set(state.get("mapping_repair_steps", ()))
        if state.get("data_mapping_repair_sha256") == diagnosis or (
            steps and attempted.issuperset(steps)
        ):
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
            "mapping_repair_steps": sorted(attempted.union(steps)),
            "blocked_model_reference": error.draft_reference,
        }


__all__ = [
    "data_flow_agent",
    "data_mapping_agent",
    "data_model_agent",
    "data_sources_agent",
]
