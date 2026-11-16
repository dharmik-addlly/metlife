"""Fixed contracts for every ordered Data Design generation step.

Each specification binds a stage to its inputs, structured schema, reviewer roles,
prompt version and stable artifact identity used by the durable workflow.
"""

from dataclasses import dataclass

from pydantic import BaseModel

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import AgentPromptName
from core.v1.services.data_design.schemas import (
    DataFlowDesign,
    DataSourceCatalog,
    EntityRelationshipDesign,
    MappingFeasibilityDesign,
)
from model.api.v1.data_design import DataDesignStep
from utils.v1.enum import RoleKey


@dataclass(frozen=True, slots=True)
class DataDesignSpec:
    """Define one generated deliverable and any required reviewers."""

    step: DataDesignStep
    kind: str
    filename: str
    input_kinds: tuple[str, ...]
    gate_key: str
    roles: tuple[RoleKey, ...]
    prompt: AgentPromptName
    prompt_version: str
    schema: type[BaseModel]
    progress_name: str


SOURCES_SPEC = DataDesignSpec(
    step=DataDesignStep.SOURCES,
    kind="data_source_catalog",
    filename="data-source-catalog.json",
    input_kinds=("context_package", "requirement_baseline"),
    gate_key="data_sources",
    roles=(),
    prompt=AgentPromptName.DATA_SOURCES,
    prompt_version=gemini_config.GEMINI_DATA_SOURCES_PROMPT_VERSION,
    schema=DataSourceCatalog,
    progress_name="data sources",
)

MAPPING_SPEC = DataDesignSpec(
    step=DataDesignStep.MAPPING,
    kind="data_mapping_feasibility",
    filename="data-mapping-feasibility.json",
    input_kinds=("data_source_catalog", "context_package", "requirement_baseline"),
    gate_key="data_mapping",
    roles=(RoleKey.DATA_OWNER, RoleKey.BUSINESS_OWNER),
    prompt=AgentPromptName.DATA_MAPPING,
    prompt_version=gemini_config.GEMINI_DATA_MAPPING_PROMPT_VERSION,
    schema=MappingFeasibilityDesign,
    progress_name="field mapping and feasibility",
)

FLOW_SPEC = DataDesignSpec(
    step=DataDesignStep.FLOW,
    kind="data_flow_design",
    filename="data-flow-design.json",
    input_kinds=(
        "data_source_catalog",
        "data_mapping_feasibility",
        "context_package",
        "requirement_baseline",
    ),
    gate_key="data_flow",
    roles=(RoleKey.DATA_OWNER, RoleKey.TECHNICAL_OWNER),
    prompt=AgentPromptName.DATA_FLOW,
    prompt_version=gemini_config.GEMINI_DATA_FLOW_PROMPT_VERSION,
    schema=DataFlowDesign,
    progress_name="data flow",
)

MODEL_SPEC = DataDesignSpec(
    step=DataDesignStep.MODEL,
    kind="entity_relationship_design",
    filename="entity-relationship-design.json",
    input_kinds=(
        "data_source_catalog",
        "data_mapping_feasibility",
        "data_flow_design",
        "context_package",
        "requirement_baseline",
    ),
    gate_key="data_model",
    roles=(RoleKey.DATA_OWNER, RoleKey.TECHNICAL_OWNER),
    prompt=AgentPromptName.DATA_MODEL,
    prompt_version=gemini_config.GEMINI_DATA_MODEL_PROMPT_VERSION,
    schema=EntityRelationshipDesign,
    progress_name="entity relationship diagram",
)

SPECS = {
    item.step: item for item in (SOURCES_SPEC, MAPPING_SPEC, FLOW_SPEC, MODEL_SPEC)
}


__all__ = ["DataDesignSpec", "FLOW_SPEC", "MAPPING_SPEC", "MODEL_SPEC", "SOURCES_SPEC"]
