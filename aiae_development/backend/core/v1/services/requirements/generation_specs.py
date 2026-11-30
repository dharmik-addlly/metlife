"""Fixed generation contracts for Requirements-stage deliverables.

Each specification binds a lifecycle stage to its prompt, output schema, artifact type,
roles and completion state. Requirement and test-case generation therefore follow
explicit, versioned contracts.
"""

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import AgentPromptName
from core.v1.services.agents.runtime.schemas import (
    RequirementsBaselineOutput,
    TestCaseBaselineOutput,
)
from utils.v1.constant import (
    EVENT_REQUIREMENTS_BASELINE_CREATED,
    EVENT_REQUIREMENTS_CASES_CREATED,
)
from utils.v1.enum import RoleKey


@dataclass(frozen=True, slots=True)
class GenerationSpec:
    """Store the values that define generation spec."""

    kind: Literal["requirement_baseline", "test_case_baseline"]
    input_kind: Literal["context_package", "requirement_baseline"]
    supplemental_input_kinds: tuple[str, ...]
    filename: str
    gate_key: str
    roles: tuple[RoleKey, ...]
    prompt: AgentPromptName
    prompt_version: str
    schema: type[BaseModel]
    event_type: str


REQUIREMENTS_SPEC = GenerationSpec(
    kind="requirement_baseline",
    input_kind="context_package",
    supplemental_input_kinds=(),
    filename="requirement-baseline.md",
    gate_key="requirements",
    roles=(RoleKey.BUSINESS_OWNER, RoleKey.TECHNICAL_OWNER),
    prompt=AgentPromptName.REQUIREMENTS,
    prompt_version=gemini_config.GEMINI_REQUIREMENTS_PROMPT_VERSION,
    schema=RequirementsBaselineOutput,
    event_type=EVENT_REQUIREMENTS_BASELINE_CREATED,
)

TEST_CASES_SPEC = GenerationSpec(
    kind="test_case_baseline",
    input_kind="requirement_baseline",
    supplemental_input_kinds=(
        "data_mapping_feasibility",
        "data_flow_design",
        "entity_relationship_design",
        "architecture_design",
    ),
    filename="test-case-baseline.md",
    gate_key="test_cases",
    roles=(RoleKey.QA_LEAD, RoleKey.BUSINESS_OWNER),
    prompt=AgentPromptName.TEST_CASES,
    prompt_version=gemini_config.GEMINI_TEST_CASES_PROMPT_VERSION,
    schema=TestCaseBaselineOutput,
    event_type=EVENT_REQUIREMENTS_CASES_CREATED,
)
