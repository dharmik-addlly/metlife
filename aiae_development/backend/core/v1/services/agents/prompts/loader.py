"""Load fixed, agent-owned Markdown prompts from the application package.

The loader maps an approved prompt name to a Markdown file beside this module,
excludes maintainer notes, validates the content and caches successful reads.
Unknown names, missing files and empty prompts fail closed.
"""

import re
from enum import StrEnum
from functools import cache
from pathlib import Path

_PROMPT_DIRECTORY = Path(__file__).parent

_MODEL_NEUTRAL_PROMPTS = {
    "artifact_quality_review",
    "clarification_agent",
    "context_package_agent",
    "context_chat_agent",
    "requirements_agent",
    "test_cases_agent",
    "data_sources_agent",
    "data_mapping_agent",
    "data_flow_agent",
    "data_model_agent",
    "prototype_agent",
    "prototype_application",
    "architecture_agent",
    "synthetic_data_agent",
    "implementation_plan_agent",
    "planning_obligations",
}


class AgentPromptName(StrEnum):
    """Prompts available to governed AIAE agents."""

    stage: str

    def __new__(cls, name: str, stage: str) -> AgentPromptName:
        """Preserve the registered prompt name and record its lifecycle folder."""
        member = str.__new__(cls, name)
        member._value_ = name
        member.stage = stage
        return member

    SHARED_EVIDENCE_CONTRACT = "evidence_contract", "shared"
    PRODUCT_DESIGN = "product_design", "shared"
    CONTEXT_PACKAGE_REVIEW = "context_package_review", "context"
    ARTIFACT_QUALITY_REVIEW = "artifact_quality_review", "shared"
    CLARIFICATION = "clarification_agent", "context"
    CONTEXT_PACKAGE = "context_package_agent", "context"
    CONTEXT_PACKAGE_REPAIR = "context_package_repair", "context"
    CONTEXT_CHAT = "context_chat_agent", "context"
    REQUIREMENTS = "requirements_agent", "requirements"
    TEST_CASES = "test_cases_agent", "test_cases"
    DATA_SOURCES = "data_sources_agent", "data_design"
    DATA_MAPPING = "data_mapping_agent", "data_design"
    DATA_FLOW = "data_flow_agent", "data_design"
    DATA_FLOW_REVIEWER = "data_flow_reviewer_agent", "data_design"
    DATA_MODEL = "data_model_agent", "data_design"
    IMPLEMENTATION_PLAN = "implementation_plan_agent", "implementation_plan"
    PLANNING_OBLIGATIONS = "planning_obligations", "implementation_plan"
    PLANNING_OBLIGATIONS_REVIEW = "planning_obligations_review", "implementation_plan"
    IMPLEMENTATION_PLAN_REVIEW = "implementation_plan_review", "implementation_plan"
    PLANNING_TEST_DEPENDENCIES = "planning_test_dependencies", "implementation_plan"
    ARCHITECTURE = "architecture_agent", "solution_design"
    ARCHITECTURE_REVIEWER = "architecture_reviewer_agent", "solution_design"
    SYNTHETIC_DATA = "synthetic_data_agent", "synthetic_test_data"
    SYNTHETIC_DATA_REVIEWER = "synthetic_data_reviewer", "synthetic_test_data"
    PROTOTYPE = "prototype_agent", "interactive_prototype"
    PROTOTYPE_APPLICATION = "prototype_application", "interactive_prototype"
    BUILD_TASK_REVISION = "build_task_revision", "build"
    BUILD_REVIEW = "build_review", "build"
    BUILD_CORRECTION_CRITERIA = "build_correction_criteria", "build"
    BUILD_CORRECTION_REVIEW = "build_correction_review", "build"
    BUILD_DIAGNOSIS_REPAIR = "build_diagnosis_repair", "build"
    BUILD = "build_agent", "build"
    BUILD_CODING_TOOLS = "build_coding_tools", "build"
    BUILD_STANDARDS = "build_standards", "build"
    BUILD_REPAIR = "build_repair", "build"
    BUILD_RUNTIME = "build_runtime", "build"
    BUILD_PYTHON_STDLIB = "build_python_stdlib", "build"
    BUILD_VERIFICATION_CONTRACT = "build_verification_contract", "build"
    BUILD_VERIFICATION = "build_verification", "build"
    BUILD_VERIFICATION_REPAIR = "build_verification_repair", "build"
    BUILD_DIAGNOSIS = "build_diagnosis", "build"
    BUILD_SENSITIVITY = "build_sensitivity", "build"
    BUILD_SENSITIVITY_REVIEW = "build_sensitivity_review", "build"
    BUILD_VERIFICATION_REVIEW = "build_verification_review", "build"
    BUILD_READINESS = "build_readiness", "build"
    BUSINESS_UAT_SCOPE = "business_uat_scope", "application_testing"
    CODE_CONTEXT = "code_context_agent", "build"
    CODE_PLAN = "code_plan_agent", "build"
    CODE_CODING = "code_coding_agent", "build"
    CODE_BUILD = "code_build_agent", "build"
    CODE_REPAIR = "code_repair_agent", "build"
    CODE_REVIEW = "code_review_agent", "build"


@cache
def load_agent_prompt(name: AgentPromptName | str) -> str:
    """Return one validated prompt without accepting arbitrary file paths."""

    try:
        prompt_name = AgentPromptName(name)
    except ValueError as error:
        raise ValueError(f"Unknown agent prompt: {name!r}.") from error
    if not isinstance(name, AgentPromptName):
        return load_agent_prompt(prompt_name)

    prompt_path = _PROMPT_DIRECTORY / prompt_name.stage / f"{prompt_name.value}.md"
    try:
        content = prompt_path.read_text(encoding="utf-8")
    except OSError as error:
        raise RuntimeError(
            f"The {prompt_name.value} prompt could not be loaded."
        ) from error
    content = re.sub(r"\A<!-- Purpose: [^\n]+ -->(?:\n|\Z)", "", content).strip()
    if not content:
        raise RuntimeError(f"The {prompt_name.value} prompt is empty.")
    if prompt_name in {
        AgentPromptName.BUILD,
        AgentPromptName.CODE_CODING,
        AgentPromptName.CODE_REPAIR,
    }:
        content += "\n\n" + load_agent_prompt(AgentPromptName.BUILD_STANDARDS)
    if prompt_name in {
        AgentPromptName.PROTOTYPE,
        AgentPromptName.PROTOTYPE_APPLICATION,
        AgentPromptName.BUILD_STANDARDS,
    }:
        content += "\n\n" + load_agent_prompt(AgentPromptName.PRODUCT_DESIGN)
    if prompt_name.value in _MODEL_NEUTRAL_PROMPTS:
        contract = load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT)
        return f"{contract}\n\n{content}"
    return content


def artifact_review_prompt(candidate_type: str) -> str:
    """Select the checks applicable to this response schema."""
    base = load_agent_prompt(AgentPromptName.ARTIFACT_QUALITY_REVIEW)
    section = {
        "VerificationSuite": "verification",
        "TaskPlan": "plan",
        "PrototypePlan": "prototype_plan",
        "PrototypeApplication": "prototype_application",
        "RequirementsBaselineOutput": "stories",
        "TestCaseBaselineOutput": "tests",
        "DataSourceCatalog": "sources",
        "MappingFeasibilityDesign": "mapping",
        "DataFlowDesign": "flow",
        "EntityRelationshipDesign": "er",
    }.get(candidate_type)
    if section is None:
        return base
    return base + "\n\n" + _load_templates("shared/artifact_review_messages")[section]


@cache
def _load_templates(document: str) -> dict[str, str]:
    """Read and cache the named passages in one stage Markdown document."""
    if not re.fullmatch(r"[a-z][a-z0-9_]*/[a-z][a-z0-9_]*", document):
        raise ValueError(f"Invalid prompt template document: {document!r}.")
    path = _PROMPT_DIRECTORY / f"{document}.md"
    try:
        content = path.read_text(encoding="utf-8")
    except OSError as error:
        raise RuntimeError(
            f"Could not read prompt templates from {document}.md "
            f"({type(error).__name__}, errno={error.errno})."
        ) from error
    sections = re.findall(
        r"^<!-- prompt: ([a-z][a-z0-9_]*) -->\n(.*?)\n^<!-- /prompt -->$",
        content,
        flags=re.MULTILINE | re.DOTALL,
    )
    templates = dict(sections)
    if (
        len(templates) != len(sections)
        or not templates
        or any(not template.strip() for template in templates.values())
    ):
        raise RuntimeError(f"The {document} prompt templates are empty or duplicated.")
    return templates


def render_prompt(document: str, name: str, /, **values: object) -> str:
    """Render a named Markdown template with runtime data only."""
    try:
        template = _load_templates(document)[name]
    except KeyError as error:
        raise ValueError(f"Unknown prompt template: {document}/{name}.") from error
    return template.replace("<!-- aiae:space -->", " ").format_map(values)
