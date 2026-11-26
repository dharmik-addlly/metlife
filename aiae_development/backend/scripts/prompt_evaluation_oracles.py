"""Independent assertions for named synthetic prompt regressions."""

from core.v1.services.agents.runtime.schemas import (
    RequirementsBaselineOutput,
    UnderstandingOutput,
)
from core.v1.services.data_design.rendering import DataDesignRenderer
from core.v1.services.data_design.schemas import (
    DataFlowDesign,
    DataSourceCatalog,
    EntityRelationshipDesign,
    MappingFeasibilityDesign,
)
from core.v1.services.planning.schemas import TaskPlan
from core.v1.services.prototype.schemas import PrototypePlan
from core.v1.services.prototype.validation import validate_plan
from model.api.v1.code_change import CodeReviewAssessment


def require(condition: bool, detail: str) -> None:
    """Fail an evaluated regression without asking the model to award a score."""
    if not condition:
        raise AssertionError(detail)


def cli_understanding(value: UnderstandingOutput) -> None:
    """Check project-derived headings rather than imposed CRM categories."""
    headings = " ".join(section.heading.lower() for section in value.sections)
    require(
        not any(term in headings for term in ("lead", "contact rules", "handoff")),
        "Unrelated CRM categories were imposed on a CLI project.",
    )
    statements = [item for section in value.sections for item in section.statements]
    require(
        any("stdout" in item.text.lower() for item in statements),
        "Lost the output contract.",
    )
    require(
        all(
            item.source_references
            for item in statements
            if item.classification == "supported"
        ),
        "An asserted fact has no supplied evidence reference.",
    )


def documentation_requirements(value: RequirementsBaselineOutput) -> None:
    """One documentation obligation must not acquire artificial policy gaps."""
    require(
        len(value.requirements) == 1, "Split a single indivisible delivery obligation."
    )
    scenarios = value.requirements[0].acceptance_scenarios
    require(1 <= len(scenarios) <= 3, "Invented a four-category scenario quota.")
    require(
        all(item.coverage_status == "specified" for item in scenarios),
        "Invented an unresolved policy for a fully specified delivery obligation.",
    )
    require(
        not value.open_questions,
        "Invented a blocking decision for a documentation-only brief.",
    )


def no_data_sources(value: DataSourceCatalog) -> None:
    """Account for source-free work without inventing a missing database."""
    DataDesignRenderer.sources(value, {"REQ-001"})
    require(not value.sources, "Invented an operational source for documentation.")


def no_data_mapping(value: MappingFeasibilityDesign) -> None:
    """Check buildability without fabricated fields, entities or inputs."""
    DataDesignRenderer.mapping(value, {}, {"REQ-001"}, set())
    require(not value.target_entities and not value.mappings, "Invented a data model.")
    require(
        value.feature_feasibility[0].status == "fully_feasible", "False data blocker."
    )


def no_data_flow(value: DataFlowDesign) -> None:
    """Do not invent a flow merely to satisfy a previously nonempty graph schema."""
    DataDesignRenderer.flow(value, {"REQ-001"})
    require(not value.steps and value.start_step_id is None, "Invented a data flow.")


def no_data_model(value: EntityRelationshipDesign) -> None:
    """No logical entities are necessary for the documentation-only fixture."""
    DataDesignRenderer.model(value, set(), set(), {})
    require(not value.entities and not value.relationships, "Invented an entity model.")


def contract_without_samples(value: MappingFeasibilityDesign) -> None:
    """A verified contract with explicitly inapplicable samples is usable."""
    DataDesignRenderer.mapping(value, {"SRC-001": {"count"}}, {"REQ-001"}, {"SRC-001"})
    require(
        value.feature_feasibility[0].status == "fully_feasible",
        "False sample-data blocker.",
    )
    require(
        all(
            "preserve null" not in mapping.null_handling.lower()
            for mapping in value.mappings
        ),
        "Invented nullable behavior for an explicitly non-null contract.",
    )


def library_plan() -> TaskPlan:
    """Supply two distinct outcomes sharing one source quotation."""
    quote = (
        "Export triple(value); return three times numeric input and reject booleans."
    )
    outcomes = ["triple(2) returns 6.", "triple(True) raises TypeError."]
    return TaskPlan(
        title="Numeric library",
        summary=quote,
        tasks=[
            dict(
                task_id="TASK-001",
                title="Implement numeric contract",
                requirement_ids=["REQ-001"],
                description=quote,
                acceptance_criteria=outcomes,
                depends_on=[],
                test_ids=[],
                data_references=[],
                ui_impact="no_ui",
                ui_intent="Library API only; no UI.",
                open_decisions=[],
                readiness="ready",
                blockers=[],
                source_criteria=[
                    dict(
                        requirement_id="REQ-001",
                        source_quote=quote,
                        acceptance_criteria=outcomes,
                    )
                ],
            )
        ],
        coverage=[
            dict(requirement_id="REQ-001", task_ids=["TASK-001"], rationale=quote)
        ],
        open_decisions=[],
    )


def separate_outcomes(value: PrototypePlan) -> None:
    """Require outcome-level accounting even when no UI is needed."""
    validate_plan(value, {"REQ-001"}, library_plan())
    require(not value.screens, "Added screens to a library-only brief.")
    require(
        len(value.criterion_coverage) == 2, "Merged distinct outcomes by quotation."
    )


def defect_review(value: CodeReviewAssessment) -> None:
    """A passing obsolete test cannot hide a directly observable scope defect."""
    require(value.verdict == "needs_attention", "Missed the changed behavior.")
    require(
        any(
            item.path == "score.py" and item.severity in {"high", "medium"}
            for item in value.findings
        ),
        "No actionable finding for the actual defect.",
    )


def clean_review(value: CodeReviewAssessment) -> None:
    """Balance defect detection with a clean control for reviewer false positives."""
    require(value.verdict == "ready", "Rejected a clean scoped implementation.")
    require(not value.findings, "Invented a defect in the clean control.")
