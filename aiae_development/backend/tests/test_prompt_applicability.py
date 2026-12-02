"""Regressions for evidence-driven coverage without fabricated data or cases."""

import unittest

from pydantic import ValidationError

from core.v1.services.data_design.rendering import DataDesignRenderer
from core.v1.services.data_design.schemas import (
    DataFlowDesign,
    DataSourceCatalog,
    EntityRelationshipDesign,
    MappingFeasibilityDesign,
    NonDataRequirement,
)
from core.v1.services.prototype.validation import (
    bind_criterion_tasks,
    criterion_catalog,
    validate_plan,
)
from model.api.v1.code_change import CodeReviewAssessment
from tests.planning_results import task_plan
from tests.prototype_fixture import prototype_plan
from utils.v1.errors import ProviderUnavailableError


class PromptApplicabilityTests(unittest.TestCase):
    def test_catalog_ids_bind_exact_text_without_changing_ui_decisions(self):
        tasks, prototype = task_plan(), prototype_plan()
        catalog = {value: key for key, value in criterion_catalog(tasks).items()}
        decisions = [
            (row.disposition, list(row.screen_ids), row.rationale)
            for row in prototype.criterion_coverage
        ]
        for row in prototype.criterion_coverage:
            row.criterion_id = catalog[
                (row.requirement_id, row.source_quote, row.acceptance_criterion)
            ]
            row.source_quote = ""
            row.acceptance_criterion = ""
            row.task_ids = []
        bind_criterion_tasks(prototype, tasks)
        validate_plan(prototype, {"REQ-001"}, tasks)
        self.assertEqual(
            decisions,
            [
                (row.disposition, row.screen_ids, row.rationale)
                for row in prototype.criterion_coverage
            ],
        )
        prototype.criterion_coverage[0].criterion_id = "CRIT-" + "0" * 16
        with self.assertRaises(ProviderUnavailableError):
            bind_criterion_tasks(prototype, tasks)

    def test_documentation_only_project_needs_no_fabricated_data_design(self):
        rationale = "REQ-001 delivers usage documentation without operational data."
        catalog = DataSourceCatalog(
            sources=[],
            non_data_requirements=[dict(requirement_id="REQ-001", reason=rationale)],
            unresolved_questions=[],
        )
        DataDesignRenderer.sources(catalog, {"REQ-001"})
        mapping = MappingFeasibilityDesign(
            target_entities=[],
            design_rationale=rationale,
            mappings=[],
            feature_feasibility=[
                dict(
                    requirement_id="REQ-001",
                    feature="Usage documentation",
                    data_dependency="none",
                    data_dependency_rationale=rationale,
                    status="fully_feasible",
                    feasible_scope=rationale,
                    limitations=[],
                    additional_data_needed=[],
                    mapping_ids=[],
                )
            ],
            unresolved_questions=[],
        )
        DataDesignRenderer.mapping(mapping, {}, {"REQ-001"}, set())
        flow = DataFlowDesign(
            start_step_id=None,
            steps=[],
            non_data_requirements=catalog.non_data_requirements,
            unresolved_questions=[],
        )
        self.assertNotIn(
            "```mermaid", DataDesignRenderer.flow(flow, {"REQ-001"}, set()).markdown
        )
        model = EntityRelationshipDesign(
            entities=[],
            relationships=[],
            design_rationale=rationale,
            data_controls=[],
            unresolved_questions=[],
        )
        self.assertNotIn(
            "```mermaid", DataDesignRenderer.model(model, set(), set(), {}).markdown
        )

    def test_empty_entity_model_without_reason_is_rejected_at_schema_boundary(self):
        with self.assertRaises(ValidationError):
            EntityRelationshipDesign(
                entities=[], relationships=[], data_controls=[], unresolved_questions=[]
            )

    def test_empty_catalog_cannot_conceal_unclassified_requirements(self):
        catalog = DataSourceCatalog(sources=[], unresolved_questions=[])
        with self.assertRaises(ProviderUnavailableError):
            DataDesignRenderer.sources(catalog, {"REQ-001"})
        catalog.non_data_requirements = [
            NonDataRequirement(requirement_id="REQ-001", reason="Unused")
        ]
        catalog = DataSourceCatalog.model_validate(catalog.model_dump())
        with self.assertRaises(ProviderUnavailableError):
            DataDesignRenderer.sources(catalog, {"REQ-001", "REQ-002"})

    def test_unknown_data_cannot_be_declared_fully_feasible(self):
        value = MappingFeasibilityDesign(
            target_entities=[],
            design_rationale="Storage is undecided.",
            mappings=[],
            feature_feasibility=[
                dict(
                    requirement_id="REQ-001",
                    feature="Undecided integration",
                    data_dependency="unknown",
                    status="fully_feasible",
                    feasible_scope="Unknown",
                    limitations=[],
                    additional_data_needed=[],
                    mapping_ids=[],
                )
            ],
            unresolved_questions=[],
        )
        with self.assertRaises(ProviderUnavailableError):
            DataDesignRenderer.mapping(value, {}, {"REQ-001"})

    def test_one_quote_cannot_hide_a_second_acceptance_outcome(self):
        tasks, prototype = task_plan(), prototype_plan()
        validate_plan(prototype, {"REQ-001"}, tasks)
        missing = prototype.criterion_coverage.pop()
        with self.assertRaises(ProviderUnavailableError) as caught:
            validate_plan(prototype, {"REQ-001"}, tasks)
        self.assertIn(missing.acceptance_criterion, caught.exception.detail)
        self.assertIn(missing.requirement_id, caught.exception.detail)

    def test_task_binding_uses_approved_outcomes_without_inventing_coverage(self):
        tasks, prototype = task_plan(), prototype_plan()
        expected = [list(item.task_ids) for item in prototype.criterion_coverage]
        for item in prototype.criterion_coverage:
            item.task_ids = ["TASK-999"]
        bind_criterion_tasks(prototype, tasks)
        self.assertEqual(
            [item.task_ids for item in prototype.criterion_coverage], expected
        )
        validate_plan(prototype, {"REQ-001"}, tasks)
        prototype.criterion_coverage[0].acceptance_criterion = "Invented outcome"
        bind_criterion_tasks(prototype, tasks)
        with self.assertRaises(ProviderUnavailableError):
            validate_plan(prototype, {"REQ-001"}, tasks)

    def test_acceptance_outcome_must_match_its_exact_task_owners(self):
        prototype = prototype_plan()
        prototype.criterion_coverage[0].acceptance_criterion = "Invented success"
        with self.assertRaises(ProviderUnavailableError):
            validate_plan(prototype, {"REQ-001"}, task_plan())

    def test_material_review_findings_block_ready_for_every_consumer(self):
        for severity in ("high", "medium", "low"):
            with self.subTest(severity=severity):
                review = CodeReviewAssessment(
                    summary="Candidate review",
                    verdict="ready",
                    findings=[
                        dict(
                            severity=severity,
                            path="app.py",
                            evidence="Observed defect",
                            recommendation="Fix it",
                        )
                    ],
                )
                self.assertEqual(
                    review.verdict, "ready" if severity == "low" else "needs_attention"
                )
