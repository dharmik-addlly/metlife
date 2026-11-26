"""Stage contracts control lifecycle authority; models choose deliverable content.

Each stage maps an immutable artifact kind to its lifecycle position and
required reviewer roles. The model remains responsible for deliverable content.
"""

from dataclasses import dataclass

from pydantic import BaseModel

from core.v1.services.agents.prompts import AgentPromptName
from core.v1.services.build.final_testing import FinalTestReport
from core.v1.services.delivery_stages.schemas import (
    ArchitectureDesign,
    SyntheticDataset,
)
from utils.v1.enum import LifecycleStage, RoleKey


@dataclass(frozen=True)
class StageSpec:
    """One versioned deliverable and its exact reviewer contract."""

    kind: str
    stage: LifecycleStage
    prompt: AgentPromptName
    schema: type[BaseModel]
    roles: tuple[RoleKey, ...]
    next_stage: LifecycleStage


SPECS = {
    "final_tests": StageSpec(
        "final_test_report",
        LifecycleStage.TEST,
        AgentPromptName.BUILD_REVIEW,
        FinalTestReport,
        (RoleKey.QA_LEAD,),
        LifecycleStage.TEST,
    ),
    "architecture": StageSpec(
        "architecture_design",
        LifecycleStage.SOLUTION_DESIGN,
        AgentPromptName.ARCHITECTURE,
        ArchitectureDesign,
        (RoleKey.TECHNICAL_OWNER, RoleKey.BUSINESS_OWNER),
        LifecycleStage.TEST_CASES,
    ),
    "synthetic_data": StageSpec(
        "synthetic_dataset",
        LifecycleStage.SYNTHETIC_DATA,
        AgentPromptName.SYNTHETIC_DATA,
        SyntheticDataset,
        (RoleKey.DATA_OWNER, RoleKey.QA_LEAD),
        LifecycleStage.PLANNING,
    ),
}
