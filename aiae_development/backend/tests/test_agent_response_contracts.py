"""Audit the actual Pydantic contracts used by the registered agent prompts.

The matrix names generation and review contracts. Empty entries are shared prose
composed into another role. The transport check walks every nested field and
verifies that only the two documented wire-only bounds may be removed.
"""

import re
import unittest

from core.v1.integrations.gemini.schema_compatibility import compact_schema
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.agents.runtime.schemas import (
    ClarificationBatchOutput,
    ContextPackageOutput,
    GroundedChatOutput,
    RequirementOutput,
    RequirementsBaselineOutput,
    TestCaseBaselineOutput,
    TestCaseRevisionOutput,
)
from core.v1.services.build.business_uat import UATScope
from core.v1.services.build.coding_contracts import CodingTurn
from core.v1.services.build.correction_review import (
    CorrectionCriteria,
    CorrectiveReview,
)
from core.v1.services.build.diagnosis import DiagnosedRepair
from core.v1.services.build.editing import ProjectRepair
from core.v1.services.build.schemas import (
    BuildDiagnosis,
    BuildProject,
    ReadinessAssessment,
    TaskImplementation,
    VerificationControlReview,
    VerificationFileRepair,
    VerificationSuite,
)
from core.v1.services.build.task_revision import TaskRevisionSelection
from core.v1.services.build.verification_generation import VerificationContract
from core.v1.services.build.verification_strength import VerificationChallenges
from core.v1.services.context.package_revision import PackageRevision
from core.v1.services.data_design.schemas import (
    DataFlowDesign,
    DataSourceCatalog,
    DataSourceInventoryDraft,
    EntityRelationshipDesign,
    MappingFeasibilityDesign,
)
from core.v1.services.delivery_stages.fixture_repair import SyntheticDatasetRevision
from core.v1.services.delivery_stages.schemas import (
    ArchitectureDesign,
    SyntheticDataset,
)
from core.v1.services.planning.schemas import (
    PlanningObligations,
    TaskPlan,
    TestPrerequisites,
)
from core.v1.services.prototype.application_revision import (
    PrototypeApplicationRevision,
    PrototypePlanRevision,
)
from core.v1.services.prototype.schemas import PrototypeApplication, PrototypePlan
from core.v1.services.requirements.story_generation import StoryPlan, StoryPlanPatch
from model.api.v1.build_runtime import BuildRuntimeSelection
from model.api.v1.code_change import CodeBuildAssessment, CodePlan, CodeReviewAssessment
from model.api.v1.code_context import RepositorySelection
from model.api.v1.code_edit import CodeEditProposal

CONTRACTS = {
    AgentPromptName.SHARED_EVIDENCE_CONTRACT: (),
    AgentPromptName.CONTEXT_PACKAGE_REVIEW: (ArtifactQualityReview,),
    AgentPromptName.ARTIFACT_QUALITY_REVIEW: (ArtifactQualityReview,),
    AgentPromptName.DATA_FLOW_REVIEWER: (ArtifactQualityReview,),
    AgentPromptName.ARCHITECTURE_REVIEWER: (ArtifactQualityReview,),
    AgentPromptName.SYNTHETIC_DATA_REVIEWER: (ArtifactQualityReview,),
    AgentPromptName.PLANNING_OBLIGATIONS_REVIEW: (ArtifactQualityReview,),
    AgentPromptName.IMPLEMENTATION_PLAN_REVIEW: (ArtifactQualityReview,),
    AgentPromptName.BUILD_VERIFICATION_REVIEW: (ArtifactQualityReview,),
    AgentPromptName.CLARIFICATION: (ClarificationBatchOutput,),
    AgentPromptName.CONTEXT_PACKAGE: (ContextPackageOutput,),
    AgentPromptName.CONTEXT_PACKAGE_REPAIR: (PackageRevision,),
    AgentPromptName.CONTEXT_CHAT: (GroundedChatOutput,),
    AgentPromptName.REQUIREMENTS: (
        StoryPlan,
        StoryPlanPatch,
        RequirementOutput,
        RequirementsBaselineOutput,
    ),
    AgentPromptName.TEST_CASES: (
        TestCaseBaselineOutput,
        TestCaseRevisionOutput,
    ),
    AgentPromptName.DATA_SOURCES: (
        DataSourceInventoryDraft,
        DataSourceCatalog,
    ),
    AgentPromptName.DATA_MAPPING: (MappingFeasibilityDesign,),
    AgentPromptName.DATA_FLOW: (DataFlowDesign,),
    AgentPromptName.DATA_MODEL: (EntityRelationshipDesign,),
    AgentPromptName.IMPLEMENTATION_PLAN: (TaskPlan,),
    AgentPromptName.PLANNING_OBLIGATIONS: (PlanningObligations,),
    AgentPromptName.PLANNING_TEST_DEPENDENCIES: (TestPrerequisites,),
    AgentPromptName.ARCHITECTURE: (ArchitectureDesign,),
    AgentPromptName.SYNTHETIC_DATA: (
        SyntheticDataset,
        SyntheticDatasetRevision,
    ),
    AgentPromptName.PROTOTYPE: (PrototypePlan, PrototypePlanRevision),
    AgentPromptName.PROTOTYPE_APPLICATION: (
        PrototypeApplication,
        PrototypeApplicationRevision,
    ),
    AgentPromptName.BUILD_TASK_REVISION: (TaskRevisionSelection,),
    AgentPromptName.BUILD_REVIEW: (CodeReviewAssessment,),
    AgentPromptName.BUILD_CORRECTION_CRITERIA: (CorrectionCriteria,),
    AgentPromptName.BUILD_CORRECTION_REVIEW: (CorrectiveReview,),
    AgentPromptName.BUILD_DIAGNOSIS_REPAIR: (DiagnosedRepair,),
    AgentPromptName.BUILD: (
        BuildProject,
        TaskImplementation,
        CodingTurn,
    ),
    AgentPromptName.BUILD_CODING_TOOLS: (CodingTurn,),
    AgentPromptName.BUILD_STANDARDS: (),
    AgentPromptName.PRODUCT_DESIGN: (),
    AgentPromptName.BUILD_PYTHON_STDLIB: (),
    AgentPromptName.BUILD_REPAIR: (ProjectRepair,),
    AgentPromptName.BUILD_RUNTIME: (BuildRuntimeSelection,),
    AgentPromptName.BUILD_VERIFICATION_CONTRACT: (
        VerificationContract,
        VerificationSuite,
    ),
    AgentPromptName.BUILD_VERIFICATION: (
        VerificationSuite,
        VerificationContract,
    ),
    AgentPromptName.BUILD_VERIFICATION_REPAIR: (VerificationFileRepair,),
    AgentPromptName.BUILD_DIAGNOSIS: (BuildDiagnosis,),
    AgentPromptName.BUILD_SENSITIVITY: (VerificationChallenges,),
    AgentPromptName.BUILD_SENSITIVITY_REVIEW: (VerificationControlReview,),
    AgentPromptName.BUILD_READINESS: (ReadinessAssessment,),
    AgentPromptName.BUSINESS_UAT_SCOPE: (UATScope,),
    AgentPromptName.CODE_CONTEXT: (RepositorySelection,),
    AgentPromptName.CODE_PLAN: (CodePlan,),
    AgentPromptName.CODE_CODING: (CodeEditProposal,),
    AgentPromptName.CODE_REPAIR: (CodeEditProposal,),
    AgentPromptName.CODE_BUILD: (CodeBuildAssessment,),
    AgentPromptName.CODE_REVIEW: (CodeReviewAssessment,),
}


class AgentResponseContractTests(unittest.TestCase):
    def test_named_prompt_fields_and_values_exist_in_the_output_or_its_inputs(self):
        # Named host inputs and reviewed candidate fields used by these roles.
        input_terms = {
            AgentPromptName.SHARED_EVIDENCE_CONTRACT: {"open_item"},
            AgentPromptName.ARTIFACT_QUALITY_REVIEW: {"decision_required"},
            AgentPromptName.ARCHITECTURE_REVIEWER: {"not_applicable"},
            AgentPromptName.SYNTHETIC_DATA_REVIEWER: {"scenario_coverage"},
            AgentPromptName.DATA_SOURCES: {"tabular_profile"},
            AgentPromptName.DATA_MAPPING: {"application_created"},
            AgentPromptName.DATA_FLOW_REVIEWER: {"non_flow_scenarios"}
            & DataFlowDesign.model_fields.keys(),
            AgentPromptName.PROTOTYPE_APPLICATION: {"browser_checks"}
            & PrototypePlan.model_fields.keys(),
            AgentPromptName.BUILD_CODING_TOOLS: {
                "assert_developer_result",
                "inspection_only_turns_remaining",
                "lint_sites",
                "next_offset",
                "preflight_issues",
                "project_memory",
                "required_finish_commands",
                "same_read_as_sequence",
                "source_sha256",
                "successful_developer_commands",
            },
        }
        from core.v1.services.agents.prompts.loader import _PROMPT_DIRECTORY

        def declared(node):
            if isinstance(node, list):
                return set().union(*(declared(child) for child in node))
            if not isinstance(node, dict):
                return set()
            values = {v for v in node.get("enum", []) if isinstance(v, str)}
            if isinstance(node.get("const"), str):
                values.add(node["const"])
            return values.union(
                node.get("properties", {}),
                *(declared(child) for child in node.values()),
            )

        for role, models in CONTRACTS.items():
            with self.subTest(role=role):
                role_text = (
                    _PROMPT_DIRECTORY / role.stage / f"{role.value}.md"
                ).read_text()
                terms = set(re.findall(r"`([a-z][a-z0-9]*(?:_[a-z0-9]+)+)`", role_text))
                available = set().union(
                    *(declared(model.model_json_schema()) for model in models)
                )
                self.assertEqual(terms - available, input_terms.get(role, set()))

    def test_each_registered_prompt_has_an_audited_role(self):
        self.assertEqual(set(AgentPromptName), set(CONTRACTS))
        for role in CONTRACTS:
            with self.subTest(role=role):
                self.assertTrue(load_agent_prompt(role).strip())

    def test_nested_wire_contracts_match_the_local_schema(self):
        def compare(local, wire, path=()):
            if isinstance(local, dict):
                # Upper bounds may move into the provider's prose, but the
                # original description and every numeric limit must survive.
                for key, unit in (("maxItems", "item"), ("maxLength", "character")):
                    if type(limit := local.get(key)) is int:
                        hint = f"At most {limit} {unit}{'' if limit == 1 else 's'}."
                        description = local.get("description", "")
                        local = {
                            **local,
                            "description": f"{description} {hint}".strip(),
                        }
                removed = set(local) - set(wire)
                self.assertTrue(removed <= {"maxItems", "maxLength"}, (path, removed))
                self.assertFalse(set(wire) - set(local), path)
                for name in wire:
                    if name in {
                        "properties",
                        "$defs",
                        "patternProperties",
                        "dependentSchemas",
                    }:
                        self.assertEqual(local[name].keys(), wire[name].keys(), path)
                    if name in {"const", "enum", "default", "examples"}:
                        self.assertEqual(local[name], wire[name], path)
                    else:
                        compare(local[name], wire[name], (*path, name))
            elif isinstance(local, list):
                self.assertEqual(len(local), len(wire), path)
                for i, (first, second) in enumerate(zip(local, wire, strict=True)):
                    compare(first, second, (*path, i))
            else:
                self.assertEqual(local, wire, path)

        for model in {model for models in CONTRACTS.values() for model in models}:
            with self.subTest(model=model.__name__):
                original = model.model_json_schema()
                compare(original, compact_schema(model) or original)

    def test_live_data_design_bindings_agree_with_the_audited_matrix(self):
        from core.v1.services.data_design.specs import SPECS

        for spec in SPECS.values():
            self.assertIn(spec.schema, CONTRACTS[spec.prompt])
