"""Integrity tests for Data Design traceability and graph validation."""

import json
import unittest
from unittest.mock import Mock
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.agents.runtime.quality_review_models import ReviewFinding
from core.v1.services.data_design.complexity import simple_design
from core.v1.services.data_design.generation import DataDesignGenerationService
from core.v1.services.data_design.mapping_repair import MappingRepair
from core.v1.services.data_design.rendering import DataDesignRenderer
from core.v1.services.data_design.schemas import (
    DataFlowStep,
    DataFlowTransition,
    DataModelRevision,
    Entity,
    EntityField,
    EntityRelationshipDesign,
    NonDataRequirement,
    RecoveryRecord,
    Relationship,
)
from core.v1.services.data_design.specs import FLOW_SPEC, MODEL_SPEC
from tests.test_data_design_lifecycle import (
    data_sources_result,
    flow_result,
    mapping_result,
    model_result,
)
from utils.v1.errors import ProviderUnavailableError

_FLOW_DATA_IDS = {"SRC-001", "MAP-001", "ENT-001"}
_CONSENT_MAPPING = {"MAP-001": ("ENT-001", "consent_status")}
_LEAD_ID_MAPPING = {"MAP-001": ("ENT-001", "lead_id")}


class DataDesignRenderingTests(unittest.TestCase):
    """Reject structurally valid provider results that break approved references."""

    def test_small_model_review_requires_verified_fields_and_closed_inputs(self):
        mapping, graph, model = (
            f().output for f in (mapping_result, flow_result, model_result)
        )
        mapping.mappings[0].status = "confirmed"
        mapping.feature_feasibility[0].status = "fully_feasible"
        mapping.feature_feasibility[0].limitations = []
        mapping.feature_feasibility[0].additional_data_needed = []
        for item in (mapping, graph, model):
            item.unresolved_questions = []
        sources = tuple(
            AISource(uuid4(), kind, kind, "application/json", item.model_dump_json())
            for kind, item in (
                ("data_flow_design", graph),
                ("data_mapping_feasibility", mapping),
            )
        )
        self.assertTrue(simple_design(sources, {"REQ-001"}, candidate=model))
        self.assertFalse(simple_design(sources[:1], {"REQ-001"}, candidate=model))
        model.entities[0].fields[0].evidence_status = "proposed"
        self.assertFalse(simple_design(sources, {"REQ-001"}, candidate=model))

    def test_model_prompts_use_endpoint_minimums_but_legacy_links_still_load(self):
        for model in (EntityRelationshipDesign, DataModelRevision):
            definitions = model.model_json_schema()["$defs"]
            link = definitions["Relationship"]["properties"]
            self.assertNotIn("required", link)
            self.assertTrue({"from_minimum", "to_minimum"} <= link.keys())
            self.assertIn("required", definitions["EntityField"]["properties"])
        legacy = Relationship.model_validate(
            {
                "relationship_id": "REL-001",
                "from_entity_id": "ENT-001",
                "from_field": "lead_id",
                "to_entity_id": "ENT-002",
                "to_field": "lead_id",
                "cardinality": "one_to_many",
                "required": True,
            }
        )
        self.assertTrue(legacy.required)

    def test_model_cannot_silently_change_the_approved_field_contract(self):
        mapping = mapping_result().output
        evidence = Mock(
            inputs=[
                Mock(
                    source=AISource(
                        uuid4(),
                        "mapping",
                        "data_mapping_feasibility",
                        "application/json",
                        mapping.model_dump_json(),
                    )
                )
            ]
        )
        model = model_result().output
        DataDesignGenerationService._render(MODEL_SPEC, model, evidence, {"REQ-001"})
        field = model.entities[0].fields[0]
        field.required = False
        field.data_type = "boolean"
        with self.assertRaises(ProviderUnavailableError) as caught:
            DataDesignGenerationService._render(
                MODEL_SPEC, model, evidence, {"REQ-001"}
            )
        self.assertIn("ENT-001.consent_status", caught.exception.detail)
        self.assertIn("string", caught.exception.detail)
        self.assertIn("required", caught.exception.detail)

    def test_fully_feasible_cannot_still_need_required_data(self):
        output = mapping_result().output
        output.mappings[0].status = "confirmed"
        output.feature_feasibility[0].status = "fully_feasible"

        with self.assertRaises(ProviderUnavailableError) as exc:
            DataDesignRenderer.mapping(
                output, {"SRC-001": {"consent_status"}}, {"REQ-001"}
            )

        self.assertIn("still needs additional data", exc.exception.detail)
        self.assertEqual(exc.exception.rules, {"unresolved_data"})

    def test_mapping_repair_accepts_exact_review_field_pointer(self):
        draft = mapping_result().output
        finding = ReviewFinding(
            location="/mappings/0/transformation",
            issue="The transformation omits the required conversion.",
            evidence="Convert the submitted code to the approved status.",
            correction="Name the approved conversion.",
            severity="material",
            confidence="high",
        )
        repair = MappingRepair.from_findings(draft, [finding])
        self.assertIsNotNone(repair)
        self.assertEqual(repair.fields, {("SRC-001", "consent_status")})

    def test_identifier_locator_must_exist_in_the_specific_cited_source(self):
        source_id = uuid4()
        output = flow_result(source_id).output
        source = AISource(
            source_id,
            "requirements.md",
            "requirement_baseline",
            "text/markdown",
            "REQ-0010 is a different identifier.",
        )
        other = AISource(
            uuid4(), "earlier.md", "context_package", "text/markdown", "REQ-001"
        )
        with self.assertRaises(ProviderUnavailableError) as failed:
            DataDesignRenderer.reference_ids(output, (source, other))
        self.assertIn("REQ-001", failed.exception.detail)

    def test_all_invalid_creation_quotes_have_actionable_source_locations(self):
        output = data_sources_result().output.model_copy(deep=True)
        item = output.sources[0]
        item.origin = "application_created"
        item.creation_authority = "Invented creation authority"
        output.sources.append(item.model_copy(update={"source_id": "SRC-002"}))
        with self.assertRaises(ProviderUnavailableError) as caught:
            DataDesignRenderer.reference_ids(output, ())
        self.assertIn("SRC-001", caught.exception.detail)
        self.assertIn("SRC-002", caught.exception.detail)
        self.assertIn("Invented creation authority", caught.exception.detail)

    def test_flow_classifies_requirements_without_data_behavior(self) -> None:
        output = flow_result().output.model_copy(deep=True)
        output.non_data_requirements = [
            NonDataRequirement(
                requirement_id="REQ-002",
                reason="This requirement governs static help text only.",
            )
        ]

        rendered = DataDesignRenderer.flow(
            output, {"REQ-001", "REQ-002"}, _FLOW_DATA_IDS
        )

        self.assertIn("REQ-002", rendered.markdown)
        output.steps[0].requirement_ids.append("REQ-002")
        with self.assertRaises(ProviderUnavailableError):
            DataDesignRenderer.flow(output, {"REQ-001", "REQ-002"}, _FLOW_DATA_IDS)

    def test_unresolved_entity_field_cannot_assert_unique_key(self) -> None:
        output = model_result().output.model_copy(deep=True)
        field = output.entities[0].fields[0]
        field.evidence_status = "unresolved"
        field.primary_key = True

        with self.assertRaises(ProviderUnavailableError):
            DataDesignRenderer.model(output, {"ENT-001"}, _CONSENT_MAPPING)

    def test_flow_must_reference_the_approved_state_record_or_its_field_mapping(self):
        def source(kind, content):
            return Mock(
                source=AISource(
                    uuid4(), kind, kind, "application/json", json.dumps(content)
                )
            )

        evidence = Mock(
            generated_write=None,
            inputs=(
                source("data_source_catalog", {"sources": [{"source_id": "SRC-001"}]}),
                source(
                    "data_mapping_feasibility",
                    {
                        "target_entities": [
                            {"entity_id": "ENT-001"},
                            {"entity_id": "ENT-002", "state_role": "timer"},
                        ],
                        "mappings": [
                            {"mapping_id": "MAP-001", "target_entity_id": "ENT-002"}
                        ],
                    },
                ),
            ),
        )
        output = flow_result().output.model_copy(deep=True)
        output.steps[0].input_ids = ["SRC-001"]
        output.steps[0].output_ids = ["ENT-001"]
        with self.assertRaises(ProviderUnavailableError) as caught:
            DataDesignGenerationService._render(
                FLOW_SPEC, output, evidence, {"REQ-001"}
            )
        self.assertIn("ENT-002", caught.exception.detail)
        for reference in ("MAP-001", "ENT-002"):
            output.steps[0].output_ids = ["ENT-001", reference]
            DataDesignGenerationService._render(
                FLOW_SPEC, output, evidence, {"REQ-001"}
            )

    def test_er_requires_recovery_behavior_for_approved_durable_entities(self):
        output = model_result().output.model_copy(deep=True)
        output.entities[0].fields[0].name = "thread_id"
        output.entities[0].fields[0].primary_key = True
        roles = {"ENT-001": "checkpoint"}
        args = (output, {"ENT-001"}, {"MAP-001": ("ENT-001", "thread_id")})
        with self.assertRaises(ProviderUnavailableError) as caught:
            DataDesignRenderer.model(*args, state_roles=roles)
        self.assertIn("approved checkpoint", caught.exception.detail)
        recovery = RecoveryRecord(
            entity_id="ENT-001",
            identity_fields=["absent"],
            resume_trigger="Reviewer decision arrives.",
            recovery_rule="Load the checkpoint before applying a decision.",
        )
        output.recovery_records = [recovery]
        with self.assertRaises(ProviderUnavailableError):
            DataDesignRenderer.model(*args, state_roles=roles)
        recovery.identity_fields = ["thread_id"]
        self.assertIn(
            "Load the checkpoint",
            DataDesignRenderer.model(*args, state_roles=roles).markdown,
        )

    def test_columns_cannot_be_borrowed_from_another_workbook(self) -> None:
        output = data_sources_result().output.model_copy(deep=True)
        source_id = uuid4()
        profile = AISource(
            artifact_id=source_id,
            display_name="consent.xlsx",
            category="tabular_profile",
            media_type="application/json",
            content=json.dumps(
                {
                    "worksheets": [
                        {"worksheet": "lead", "columns": [{"name": "consent_status"}]}
                    ]
                }
            ),
        )
        output.sources[0].source_references = ["another.xlsx"]
        with (
            self.assertLogs("core.v1.services.data_design.rendering", "WARNING") as log,
            self.assertRaises(ProviderUnavailableError),
        ):
            DataDesignRenderer.source_profiles(output, (profile,))
        self.assertIn(str(source_id), log.output[0])
        self.assertIn("worksheet_number=1", log.output[0])
        self.assertIn("missing_columns=1", log.output[0])
        self.assertNotIn("consent_status", log.output[0])
        self.assertNotIn("consent.xlsx", log.output[0])
        output.sources[0].source_references = [f"consent.xlsx | {source_id}"]
        DataDesignRenderer.source_profiles(output, (profile,))
        output.sources[0].object_name = "consent.xlsx"
        with self.assertRaises(ProviderUnavailableError):
            DataDesignRenderer.source_profiles(output, (profile,))
        output.sources[0].object_name = "lead"
        output.sources[0].fields.append(
            output.sources[0]
            .fields[0]
            .model_copy(update={"name": "invented_column", "availability": "verified"})
        )
        with self.assertRaises(ProviderUnavailableError):
            DataDesignRenderer.source_profiles(output, (profile,))

    def test_citations_cannot_pair_a_filename_with_another_artifact(self) -> None:
        sources = tuple(
            AISource(
                artifact_id=uuid4(),
                display_name=name,
                category="document",
                media_type="text/plain",
                content="evidence",
            )
            for name in ("a.md", "b.md")
        )
        output = data_sources_result().output.model_copy(deep=True)
        output.sources[0].source_references = [f"a.md | {sources[1].artifact_id}"]
        with self.assertRaises(ProviderUnavailableError):
            DataDesignRenderer.reference_ids(output, sources)
        output.sources[0].source_references = [f"a.md | {sources[0].artifact_id}"]
        DataDesignRenderer.reference_ids(output, sources)

    def test_mapping_requires_one_feasibility_result_per_requirement(self) -> None:
        """Do not allow a requirement to disappear from feasibility analysis."""
        output = mapping_result().output.model_copy(deep=True)
        output.feature_feasibility = []

        with self.assertRaises(ProviderUnavailableError):
            DataDesignRenderer.mapping(
                output, {"SRC-001": {"consent_status"}}, {"REQ-001"}
            )

    def test_mapping_rejects_duplicate_bindings_and_incompatible_direct_copy(self):
        draft = mapping_result().output
        row = draft.mappings[0]
        args = {row.source_id: {row.source_field}}, set(row.requirement_ids)
        draft.mappings.append(row.model_copy(update={"mapping_id": "MAP-002"}))
        with self.assertRaises(ProviderUnavailableError) as duplicate:
            DataDesignRenderer.mapping(draft, *args)
        self.assertIn("duplicates MAP-001", duplicate.exception.detail)
        draft.mappings.pop()
        draft.target_entities[0].fields[0].data_type = "boolean"
        row.transformation = "Copy unchanged."
        with self.assertRaises(ProviderUnavailableError) as incompatible:
            DataDesignRenderer.mapping(
                draft, *args, source_types={(row.source_id, row.source_field): "date"}
            )
        self.assertIn("explicit conversion", incompatible.exception.detail)

    def test_mapping_rejects_unknown_source_field(self) -> None:
        """Do not allow a mapping to name a field absent from its source catalog."""
        output = mapping_result().output.model_copy(deep=True)
        output.mappings[0].source_field = "invented_field"

        with self.assertRaises(ProviderUnavailableError):
            DataDesignRenderer.mapping(
                output, {"SRC-001": {"consent_status"}}, {"REQ-001"}
            )

    def test_mapping_rejects_unknown_target_field(self) -> None:
        """Do not allow a mapping to name an undefined canonical field."""
        output = mapping_result().output.model_copy(deep=True)
        output.mappings[0].target_field = "invented_field"

        with self.assertRaises(ProviderUnavailableError):
            DataDesignRenderer.mapping(
                output, {"SRC-001": {"consent_status"}}, {"REQ-001"}
            )

    def test_feasibility_mapping_must_support_its_requirement(self) -> None:
        """Do not attach an unrelated mapping as feasibility evidence."""
        output = mapping_result().output.model_copy(deep=True)
        output.mappings[0].requirement_ids = []

        with self.assertRaises(ProviderUnavailableError):
            DataDesignRenderer.mapping(
                output, {"SRC-001": {"consent_status"}}, {"REQ-001"}
            )

    def test_fully_feasible_requires_confirmed_mapping(self) -> None:
        """Do not call a feature fully feasible without confirmed mapped data."""
        output = mapping_result().output.model_copy(deep=True)
        feasibility = output.feature_feasibility[0]
        feasibility.status = "fully_feasible"
        feasibility.additional_data_needed = []

        with self.assertRaises(ProviderUnavailableError):
            DataDesignRenderer.mapping(
                output, {"SRC-001": {"consent_status"}}, {"REQ-001"}
            )

    def test_fully_feasible_requires_ready_source(self) -> None:
        output = mapping_result().output.model_copy(deep=True)
        output.mappings[0].status = "confirmed"
        output.feature_feasibility[0].status = "fully_feasible"
        output.feature_feasibility[0].additional_data_needed = []

        with self.assertRaises(ProviderUnavailableError):
            DataDesignRenderer.mapping(
                output, {"SRC-001": {"consent_status"}}, {"REQ-001"}, set()
            )

    def test_partially_feasible_requires_supporting_mapping(self) -> None:
        output = mapping_result().output.model_copy(deep=True)
        output.feature_feasibility[0].status = "partially_feasible"
        output.feature_feasibility[0].mapping_ids = []

        with self.assertRaises(ProviderUnavailableError):
            DataDesignRenderer.mapping(
                output, {"SRC-001": {"consent_status"}}, {"REQ-001"}
            )

    def test_partially_feasible_preserves_work_without_a_data_dependency(self) -> None:
        output = mapping_result().output.model_copy(deep=True)
        output.feature_feasibility.append(
            output.feature_feasibility[0].model_copy(
                update={
                    "requirement_id": "REQ-002",
                    "feature": "Responsive interface and operational availability",
                    "status": "partially_feasible",
                    "data_dependency": "none",
                    "data_dependency_rationale": "Layout uses the viewport.",
                    "feasible_scope": "Render and check supported viewport sizes.",
                    "additional_data_needed": [
                        "A month of deployment availability logs."
                    ],
                    "mapping_ids": [],
                }
            )
        )
        result = DataDesignRenderer.mapping(
            output, {"SRC-001": {"consent_status"}}, {"REQ-001", "REQ-002"}
        )
        self.assertIn("Render and check supported viewport sizes.", result.markdown)

    def test_feasibility_feedback_reports_all_unsupported_requirements(self) -> None:
        output = mapping_result().output.model_copy(deep=True)
        first = output.feature_feasibility[0]
        first.status = "partially_feasible"
        first.mapping_ids = []
        output.feature_feasibility.append(
            first.model_copy(update={"requirement_id": "REQ-002"})
        )
        with self.assertRaises(ProviderUnavailableError) as failure:
            DataDesignRenderer.mapping(
                output, {"SRC-001": {"consent_status"}}, {"REQ-001", "REQ-002"}
            )
        self.assertIn("REQ-001", failure.exception.detail)
        self.assertIn("REQ-002", failure.exception.detail)
        self.assertEqual(failure.exception.rules, {"partial_without_mapping"})

    def test_workflow_views_require_approved_scenarios_and_connected_branches(self):
        output = flow_result().output
        view = output.workflows[0]
        approved = {
            case for workflow in output.workflows for case in workflow.scenario_ids
        }
        rendered = DataDesignRenderer.flow(
            output, {"REQ-001"}, _FLOW_DATA_IDS, scenario_ids=approved
        )
        self.assertNotIn("Contact decision 1 (STEP-001)", rendered.markdown)
        self.assertIn("Permission overview (STEP-001)", rendered.markdown)
        view.scenario_ids.append("REQ-001-SC-02")
        with self.assertRaises(ProviderUnavailableError) as error:
            DataDesignRenderer._validate_workflows(output, approved)
        self.assertIn("distinct selectable path", error.exception.detail)
        view.scenario_ids.pop()
        with self.assertRaises(ProviderUnavailableError) as error:
            DataDesignRenderer.flow(
                output,
                {"REQ-001"},
                _FLOW_DATA_IDS,
                scenario_ids=approved | {"REQ-001-SC-05"},
            )
        self.assertIn("REQ-001-SC-05", error.exception.detail)
        view.entry_step_id = "STEP-002"
        with self.assertRaises(ProviderUnavailableError) as error:
            DataDesignRenderer.flow(
                output, {"REQ-001"}, _FLOW_DATA_IDS, scenario_ids=approved
            )
        self.assertIn("must be reachable", error.exception.detail)
        view.entry_step_id = "STEP-001"
        output.steps[0].transitions[0].condition = "Latest permission is available"
        with self.assertRaises(ProviderUnavailableError) as error:
            DataDesignRenderer.flow(
                output, {"REQ-001"}, _FLOW_DATA_IDS, scenario_ids=approved
            )
        self.assertIn("missing branch", error.exception.detail)

    def test_partial_path_requires_explicit_handoff(self):
        flow = flow_result().output
        entry, outcome = flow.steps
        middle = entry.model_copy(deep=True, update={"step_id": "STEP-003"})
        entry.transitions[0].to_step_id = middle.step_id
        flow.steps.insert(1, middle)
        view = flow.workflows[0]
        flow.workflows = [view]
        flow.required_views = []
        flow.scenario_paths = []
        cases = set(view.scenario_ids)
        with self.assertRaises(ProviderUnavailableError) as error:
            DataDesignRenderer._validate_workflows(flow, cases)
        self.assertIn("handoff_step_ids", error.exception.detail)
        view.handoff_step_ids = [middle.step_id]
        DataDesignRenderer._validate_workflows(flow, cases)
        view.handoff_step_ids.append(outcome.step_id)
        with self.assertRaises(ProviderUnavailableError):
            DataDesignRenderer._validate_workflows(flow, cases)

    def test_scenario_cannot_be_attached_to_an_unrelated_path(self):
        flow = flow_result().output
        flow.workflows[0].scenario_ids = ["REQ-002-SC-01"]
        with self.assertRaises(ProviderUnavailableError) as error:
            DataDesignRenderer._validate_workflows(flow, {"REQ-002-SC-01"})
        self.assertIn("owning requirement", error.exception.detail)

    def test_flow_rejects_unreachable_steps(self) -> None:
        """Do not publish a flow containing a disconnected operation."""
        output = flow_result().output.model_copy(deep=True)
        output.steps.append(
            DataFlowStep(
                step_id="STEP-003",
                kind="outcome",
                actor=None,
                name="Disconnected operation",
                description="This step cannot be reached from the declared start.",
                input_ids=[],
                output_ids=[],
                rules=[],
                failure_handling=[],
                transitions=[],
                requirement_ids=["REQ-001"],
                evidence=output.steps[0].evidence,
            )
        )

        with self.assertRaises(ProviderUnavailableError):
            DataDesignRenderer.flow(output, {"REQ-001"}, _FLOW_DATA_IDS)

    def test_flow_reports_all_graph_and_view_defects_in_one_response(self):
        flow = flow_result().output
        flow.steps[0].input_ids.append("MAP-991")
        flow.steps[1].output_ids.append("ENT-993")
        flow.steps[1].requirement_ids.append("REQ-994")
        flow.workflows[0].branches[0].condition = "Unknown condition"
        flow.workflows.append(
            flow.workflows[0].model_copy(
                update={"label": "Other", "entry_step_id": "STEP-990"}
            )
        )
        with self.assertRaises(ProviderUnavailableError) as error:
            DataDesignRenderer.flow(
                flow,
                {"REQ-001"},
                _FLOW_DATA_IDS,
                scenario_ids={"REQ-001-SC-99"},
                sources=(),
                missing_roles=["ENT-005 (timer)"],
            )
        for text in (
            "unavailable evidence",
            "ENT-005 (timer)",
            "MAP-991",
            "ENT-993",
            "REQ-994",
            "Unknown condition",
            "STEP-990",
            "REQ-001-SC-99",
        ):
            self.assertIn(text, error.exception.detail)

    def test_flow_renders_labeled_transition(self) -> None:
        output = flow_result().output
        output.steps[0].input_ids.append("SRC-001")
        output.steps[1].input_ids.append("STEP-001")
        markdown = DataDesignRenderer.flow(output, {"REQ-001"}, _FLOW_DATA_IDS).markdown
        self.assertIn('STEP-001 -->|"Permission data is available"| STEP-002', markdown)
        self.assertIn("### Inputs\n\n- MAP-001\n- SRC-001", markdown)
        self.assertIn("### Outputs\n\n- ENT-001", markdown)
        self.assertIn("- STEP-001", markdown)
        self.assertIn("**Actor:** System", markdown)
        self.assertIn("· REQ-001", markdown)

    def test_flow_rejects_ambiguous_branch_labels(self) -> None:
        output = flow_result().output
        first = output.steps[0]
        first.kind = "decision"
        for first_label, second_label, error in (
            ("No consent", "no  consent.", "duplicate branch"),
            ("Continue", "Consent is available", "unconditional transition"),
            ("Yes — contact by email", "Yes — contact by phone", "exactly one of each"),
        ):
            with self.subTest(second_label=second_label):
                first.transitions = [
                    DataFlowTransition(to_step_id="STEP-002", condition=label)
                    for label in (first_label, second_label)
                ]
                with self.assertRaises(ProviderUnavailableError) as caught:
                    DataDesignRenderer.flow(output, {"REQ-001"}, _FLOW_DATA_IDS)
                self.assertIn(error, caught.exception.detail)

    def test_flow_rejects_a_closed_retry_even_when_another_path_ends(self) -> None:
        output = flow_result().output
        first = output.steps[0]
        first.kind = "decision"
        first.transitions.append(
            DataFlowTransition(to_step_id="STEP-003", condition="Retry is needed")
        )
        retry = first.model_copy(
            update={
                "step_id": "STEP-003",
                "kind": "action",
                "transitions": [
                    DataFlowTransition(to_step_id="STEP-003", condition="Continue")
                ],
            }
        )
        output.steps.append(retry)
        with self.assertRaises(ProviderUnavailableError) as caught:
            DataDesignRenderer.flow(output, {"REQ-001"}, _FLOW_DATA_IDS)
        self.assertIn(
            "No outcome is reachable from these steps: STEP-003",
            caught.exception.detail,
        )
        retry.transitions = [
            DataFlowTransition(to_step_id="STEP-001", condition="Continue")
        ]
        DataDesignRenderer.flow(output, {"REQ-001"}, _FLOW_DATA_IDS)

    def test_flow_requires_citations_from_evidence_not_a_prior_draft(self) -> None:
        source_id = uuid4()
        output = flow_result(source_id).output
        for category, allowed in (
            ("data_flow_design", False),
            ("requirement_baseline", True),
        ):
            source = AISource(
                artifact_id=source_id,
                category=category,
                display_name="reference.md",
                media_type="text/plain",
                content="REQ-001 Consent based contact",
            )
            if allowed:
                DataDesignRenderer.reference_ids(output, (source,))
            else:
                with self.assertRaises(ProviderUnavailableError) as caught:
                    DataDesignRenderer.reference_ids(output, (source,))
                self.assertIn("cites unavailable evidence", caught.exception.detail)

    def test_flow_rejects_unknown_input_and_output_references(self) -> None:
        for direction in ("input", "output"):
            for reference in ("SRC-999", "MAP-999", "ENT-999", "STEP-999", "REQ-001"):
                with self.subTest(direction=direction, reference=reference):
                    output = flow_result().output
                    getattr(output.steps[0], f"{direction}_ids").append(reference)
                    with self.assertRaises(ProviderUnavailableError) as failure:
                        DataDesignRenderer.flow(output, {"REQ-001"}, _FLOW_DATA_IDS)
                    self.assertIn(
                        f"STEP-001 has unknown {direction} references: {reference}",
                        failure.exception.detail,
                    )

    def test_nullable_foreign_key_allows_a_child_before_workflow_enrollment(self):
        output = self._related_model()
        output.entities[1].fields[0].required = False
        link = output.relationships[0]
        link.from_minimum = 1
        with self.assertRaises(ProviderUnavailableError) as failure:
            DataDesignRenderer.model(output, {"ENT-001", "ENT-002"}, _LEAD_ID_MAPPING)
        self.assertIn("REL-001", failure.exception.detail)
        self.assertIn("from_minimum=0", failure.exception.detail)
        link.from_minimum = 0
        DataDesignRenderer.model(output, {"ENT-001", "ENT-002"}, _LEAD_ID_MAPPING)

    def test_model_renders_multilingual_names_and_endpoint_participation(self) -> None:
        output = self._related_model()
        output.entities[0].name = "見込み客"
        output.entities[1].name = "連絡履歴"
        relation = output.relationships[0]
        relation.from_minimum = 1
        for to_minimum, connector in ((0, "||--o{"), (1, "||--|{")):
            with self.subTest(to_minimum=to_minimum):
                relation.to_minimum = to_minimum
                markdown = DataDesignRenderer.model(
                    output, {"ENT-001", "ENT-002"}, _LEAD_ID_MAPPING
                ).markdown
                self.assertIn('ENT_001["見込み客"] {', markdown)
                self.assertIn('ENT_002["連絡履歴"] {', markdown)
                self.assertIn(f"ENT_001 {connector} ENT_002", markdown)
                self.assertIn("| lead_id | string | Yes | PK | MAP-001 |", markdown)

    def test_legacy_relationship_keeps_unknown_participation_in_details(self) -> None:
        output = self._related_model()
        payload = output.model_dump()
        relation = payload["relationships"][0]
        del relation["from_minimum"], relation["to_minimum"]
        restored = type(output).model_validate(payload)
        markdown = DataDesignRenderer.model(
            restored, {"ENT-001", "ENT-002"}, _LEAD_ID_MAPPING
        ).markdown
        self.assertIn("ENT-002.lead_id per ENT-001.lead_id: unknown to many", markdown)
        self.assertNotIn('ENT_002 : "REL-001', markdown)

    def test_unresolved_constraints_do_not_render_as_known(self) -> None:
        output = self._related_model()
        output.entities[1].fields[0].required = None
        relation = output.relationships[0]
        relation.cardinality = "unknown"
        relation.from_minimum = 1
        relation.to_minimum = 0
        with self.assertRaisesRegex(ProviderUnavailableError, "could not be validated"):
            DataDesignRenderer.model(output, {"ENT-001", "ENT-002"}, _LEAD_ID_MAPPING)

        relation.status = "proposed"
        relation.rationale = "Confirm how many leads can be linked to each record."
        markdown = DataDesignRenderer.model(
            output, {"ENT-001", "ENT-002"}, _LEAD_ID_MAPPING
        ).markdown
        self.assertIn("| lead_id | string | Unknown |", markdown)
        self.assertIn("ENT-001.lead_id per ENT-002.lead_id: 1 to unknown", markdown)
        self.assertIn("ENT-002.lead_id per ENT-001.lead_id: 0 to unknown", markdown)
        self.assertNotIn('ENT_002 : "REL-001', markdown)

    def test_model_rejects_unknown_mapping_references(self) -> None:
        """Do not publish entity fields linked to nonexistent approved mappings."""
        output = model_result().output.model_copy(deep=True)
        output.entities[0].fields[0].mapping_ids.append("MAP-999")

        with self.assertRaises(ProviderUnavailableError) as failure:
            DataDesignRenderer.model(output, {"ENT-001"}, _CONSENT_MAPPING)
        self.assertIn("unknown mapping MAP-999", failure.exception.detail)

    def test_model_rejects_mapping_ids_on_the_wrong_target(self) -> None:
        for target in ("ENT-001.other_id", "ENT-002.lead_id"):
            with self.subTest(target=target):
                output = self._related_model()
                correct = output.entities[0].fields[0]
                correct.mapping_ids = []
                correct.source_references = ["REQ-001"]
                if target.startswith("ENT-001"):
                    output.entities[0].fields.append(
                        correct.model_copy(
                            update={"name": "other_id", "mapping_ids": ["MAP-001"]}
                        )
                    )
                else:
                    output.entities[1].fields[0].mapping_ids = ["MAP-001"]
                with self.assertRaises(ProviderUnavailableError) as failure:
                    DataDesignRenderer.model(
                        output, {"ENT-001", "ENT-002"}, _LEAD_ID_MAPPING
                    )
                self.assertIn(
                    f"MAP-001 belongs on ENT-001.lead_id, not {target}",
                    failure.exception.detail,
                )

    def test_model_reports_the_approved_target_for_an_omitted_mapping(self) -> None:
        output = model_result().output.model_copy(deep=True)
        output.entities[0].fields[0].mapping_ids.clear()
        with self.assertRaises(ProviderUnavailableError) as failure:
            DataDesignRenderer.model(output, {"ENT-001"}, _CONSENT_MAPPING)
        self.assertIn("MAP-001 on ENT-001.consent_status", failure.exception.detail)

    def test_model_rejects_duplicate_relationship_ids(self) -> None:
        """Do not publish relationships with ambiguous stable identities."""
        output = self._related_model()
        output.relationships.append(output.relationships[0].model_copy())

        with self.assertRaises(ProviderUnavailableError):
            DataDesignRenderer.model(output, {"ENT-001", "ENT-002"}, _LEAD_ID_MAPPING)

    def test_model_rejects_incompatible_relationship_types(self) -> None:
        """Do not join identifiers whose logical data types differ."""
        output = self._related_model()
        output.entities[1].fields[0].data_type = "integer"

        with self.assertRaises(ProviderUnavailableError):
            DataDesignRenderer.model(output, {"ENT-001", "ENT-002"}, _LEAD_ID_MAPPING)

    def test_one_column_of_composite_checkpoint_key_is_not_unique_by_itself(self):
        output = self._related_model()
        identity = output.entities[0].fields[0]
        identity.unique = False
        output.entities[0].fields.append(
            identity.model_copy(
                update={
                    "name": "checkpoint_id",
                    "mapping_ids": [],
                    "source_references": ["approved logical checkpoint identity"],
                }
            )
        )
        with self.assertRaises(ProviderUnavailableError):
            DataDesignRenderer.model(output, {"ENT-001", "ENT-002"}, _LEAD_ID_MAPPING)
        identity.unique = True
        DataDesignRenderer.model(output, {"ENT-001", "ENT-002"}, _LEAD_ID_MAPPING)

    def test_one_to_many_requires_unique_parent_field(self) -> None:
        """Do not treat a non-unique value as the parent side of a relationship."""
        output = self._related_model()
        output.entities[0].fields[0].primary_key = False
        output.entities[0].fields[0].unique = False

        output.relationships.append(
            output.relationships[0].model_copy(update={"relationship_id": "REL-002"})
        )
        with self.assertRaises(ProviderUnavailableError) as caught:
            DataDesignRenderer.model(output, {"ENT-001", "ENT-002"}, _LEAD_ID_MAPPING)
        for name in ("REL-001", "REL-002", "ENT-001.lead_id", "ENT-002.lead_id"):
            self.assertIn(name, caught.exception.detail)

    def test_one_to_many_child_key_cannot_prevent_multiple_records(self):
        output = self._related_model()
        output.entities[1].fields[0].unique = True
        with self.assertRaises(ProviderUnavailableError) as caught:
            DataDesignRenderer.model(output, {"ENT-001", "ENT-002"}, _LEAD_ID_MAPPING)
        self.assertIn("REL-001", caught.exception.detail)
        self.assertIn("child field cannot be unique", caught.exception.detail)

    @staticmethod
    def _related_model():
        output = model_result().output.model_copy(deep=True)
        output.entities[0].fields[0].name = "lead_id"
        output.entities[0].fields[0].primary_key = True
        output.entities[0].fields[0].unique = True
        output.entities.append(
            Entity(
                entity_id="ENT-002",
                name="Status History",
                purpose="Store repeated status changes.",
                fields=[
                    EntityField(
                        name="lead_id",
                        data_type="string",
                        required=True,
                        primary_key=False,
                        unique=False,
                        mapping_ids=[],
                        data_classification="confidential",
                        evidence_status="proposed",
                        rationale="The logical relationship requires this field.",
                    )
                ],
            )
        )
        output.relationships = [
            Relationship(
                relationship_id="REL-001",
                from_entity_id="ENT-001",
                from_field="lead_id",
                to_entity_id="ENT-002",
                to_field="lead_id",
                cardinality="one_to_many",
                required=False,
            )
        ]
        return output


if __name__ == "__main__":
    unittest.main()
