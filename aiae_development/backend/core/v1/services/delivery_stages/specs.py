"""Stage contracts control lifecycle authority; models choose deliverable content.

Each stage maps an immutable artifact kind to its output schema and reviewer
roles. Lifecycle transitions are owned by the artifact decision service.
"""

from dataclasses import dataclass

from pydantic import BaseModel

from core.v1.services.agents.prompts import AgentPromptName
from core.v1.services.build.final_testing import FinalTestReport
from core.v1.services.delivery_stages.schemas import (
    ArchitectureDesign,
    SyntheticDataset,
)
from utils.v1.enum import RoleKey


@dataclass(frozen=True)
class StageSpec:
    """One versioned deliverable and its exact reviewer contract."""

    kind: str
    prompt: AgentPromptName
    schema: type[BaseModel]
    roles: tuple[RoleKey, ...]


SPECS = {
    "final_tests": StageSpec(
        "final_test_report",
        AgentPromptName.BUILD_REVIEW,
        FinalTestReport,
        (RoleKey.QA_LEAD,),
    ),
    "architecture": StageSpec(
        "architecture_design",
        AgentPromptName.ARCHITECTURE,
        ArchitectureDesign,
        (RoleKey.TECHNICAL_OWNER, RoleKey.BUSINESS_OWNER),
    ),
    "synthetic_data": StageSpec(
        "synthetic_dataset",
        AgentPromptName.SYNTHETIC_DATA,
        SyntheticDataset,
        (RoleKey.DATA_OWNER, RoleKey.QA_LEAD),
    ),
}
