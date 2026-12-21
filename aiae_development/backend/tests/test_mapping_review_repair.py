"""Exercise a final reviewer rejection after every local mapping check succeeds."""

import json
import unittest
from collections import Counter
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AIRequest, AISource
from core.v1.services.agents.runtime.quality_review import QualityReviewError
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.data_design.evidence import DataDesignEvidence, EvidenceItem
from core.v1.services.data_design.generation import DataDesignGenerationService
from core.v1.services.data_design.mapping_repair import MappingRepair, TargetFieldsPatch
from core.v1.services.data_design.rendering import DataDesignValidationError
from core.v1.services.data_design.schemas import (
    MappingFeasibilityDesign,
    UnmappedSourceField,
)
from core.v1.services.data_design.specs import MAPPING_SPEC
from tests.agent_stream_results import _agent_result
from tests.test_data_design_lifecycle import data_sources_result, mapping_result
from utils.v1.enum import ArtifactClassification


def rejection(location):
    return QualityReviewError(
        ArtifactQualityReview.model_validate(
            {
                "coverage": [
                    {
                        "evidence": "Import references",
                        "status": "covered",
                        "candidate_location": "mappings",
                        "explanation": "Source rows present.",
                    }
                ],
                "decision_checks": [],
                "findings": [
                    {
                        "item_key": "REQ-001",
                        "location": location,
                        "issue": "The conversion loses the original reference.",
                        "evidence": "REQ-001 retains the original reference.",
                        "correction": "Keep the original reference.",
                        "severity": "material",
                        "confidence": "high",
                    }
                ],
            }
        )
    )


class ReviewRepairTests(unittest.IsolatedAsyncioTestCase):
    def test_locations_include_exclusions_and_multi_target_inputs_once(self):
        draft = mapping_result().output
        draft.mappings.append(
            draft.mappings[0].model_copy(
                update={"mapping_id": "MAP-002", "target_field": "permission_history"}
            )
        )
        draft.unmapped_fields = [
            UnmappedSourceField(
                source_id="SRC-002",
                source_field="bounce_flag",
                reason="No current use.",
            )
        ]
        findings = [
            rejection("mappings -> MAP-001 and MAP-002").review.findings[0],
            rejection("$.unmapped_fields[0].reason").review.findings[0],
        ]
        repair = MappingRepair.from_findings(draft, findings)
        self.assertEqual(
            repair.fields, {("SRC-001", "consent_status"), ("SRC-002", "bounce_flag")}
        )
        findings.append(rejection("target_entities[0]").review.findings[0])
        self.assertIsNone(MappingRepair.from_findings(draft, findings))

    async def run_repair(
        self,
        locations,
        enabled=True,
        patch_field=None,
        extra=False,
        questions=(),
        expect_full=False,
    ):
        catalog = data_sources_result().output
        source = catalog.sources[0]
        source.fields = [
            source.fields[0].model_copy(update={"name": f"ref_{i}"}) for i in range(75)
        ]
        sample = mapping_result().output
        assessments = []
        if extra:
            sample.feature_feasibility.append(
                sample.feature_feasibility[0].model_copy(
                    update={
                        "requirement_id": "REQ-002",
                        "mapping_ids": [],
                        "data_dependency": "none",
                        "data_dependency_rationale": "No data input.",
                        "status": "fully_feasible",
                        "additional_data_needed": [],
                    }
                )
            )
        entity = sample.target_entities[0]
        entity.fields = [
            entity.fields[0].model_copy(update={"name": field.name})
            for field in source.fields
        ]
        supplied = AISource(
            uuid4(),
            "catalog.json",
            "data_source_catalog",
            "application/json",
            catalog.model_dump_json(),
        )
        evidence = DataDesignEvidence(
            uuid4(),
            ArtifactClassification.INTERNAL,
            "test",
            (EvidenceItem(supplied.artifact_id, uuid4(), "hash", supplied),),
            None,
            (),
            None,
        )
        request = AIRequest(
            "Map", (), (supplied,), MappingFeasibilityDesign, "fake", "test", "low"
        )
        counts = Counter()
        scopes = []
        reviewed = []

        async def generate(req):
            schema = req.response_schema
            counts[schema.__name__] += 1
            if schema.__name__ == "MappingPlan":
                output = schema(
                    target_entities=[entity], design_rationale="Preserve references."
                )
            elif schema.__name__ == "TargetFieldsPatch":
                output = schema.model_validate(
                    {
                        "edits": [
                            {
                                "entity_id": entity.entity_id,
                                "field": {
                                    **entity.fields[0].model_dump(),
                                    "name": patch_field or "advisor_brief_priority",
                                    "business_meaning": "Revised field definition",
                                },
                            }
                        ],
                        "source_fields": [],
                    }
                )
            elif schema.__name__ == "MappingBatch":
                fields = json.loads(req.sources[-1].content)["sources"][0]["fields"]
                scopes.append([f["name"] for f in fields])
                output = schema(
                    mappings=[
                        sample.mappings[0].model_copy(
                            update={
                                "mapping_id": f"MAP-{i:03}",
                                "source_field": field["name"],
                                "target_field": field["name"],
                                "transformation": f"Conversion {len(reviewed)}",
                            }
                        )
                        for i, field in enumerate(fields, 1)
                    ],
                    unmapped_fields=[],
                )
            else:
                self.assertEqual(schema.__name__, "MappingAssessment")
                text = req.messages[-1].text.split("Approved requirement IDs\n", 1)[1]
                ids = json.loads(text.splitlines()[0])
                assessments.append(set(ids))
                output = schema(
                    feature_feasibility=[
                        row
                        for row in sample.feature_feasibility
                        if row.requirement_id in ids
                    ],
                    unresolved_questions=list(questions) if not reviewed else ["New?"],
                )
            return _agent_result(output, "x")

        async def review(provider, req, candidate, **kwargs):
            self.assertEqual(req, request)
            self.assertEqual(len(candidate.mappings), 75)
            reviewed.append(candidate)
            if len(reviewed) <= len(locations):
                raise rejection(locations[len(reviewed) - 1])
            return _agent_result(sample, "y")

        with (
            patch.object(gemini_config, "AIAE_MAPPING_SCOPED_REPAIR_ENABLED", enabled),
            patch(
                "core.v1.services.data_design.generation.review_artifact",
                side_effect=review,
            ),
        ):
            result, _ = await DataDesignGenerationService._draft(
                SimpleNamespace(generate=generate),
                request,
                evidence,
                MAPPING_SPEC,
                {"REQ-001", "REQ-002"} if extra else {"REQ-001"},
                (),
                None,
                None,
            )
        if extra:
            all_ids = {"REQ-001", "REQ-002"}
            self.assertEqual(
                assessments, [all_ids, all_ids if expect_full else {"REQ-001"}]
            )
            self.assertEqual(
                reviewed[0].feature_feasibility[1], reviewed[1].feature_feasibility[1]
            )
        self.assertEqual(len(reviewed), len(locations) + 1)
        self.assertEqual(result.output, reviewed[-1])
        return counts, scopes, reviewed

    async def test_changed_field_reassesses_only_its_feasibility_owner(self):
        await self.run_repair(["mappings[67] (MAP-068)"], extra=True)

    async def test_unrelated_questions_survive_scoped_reassessment(self):
        _, _, reviewed = await self.run_repair(
            ["/target_entities/0/fields/67/business_meaning"],
            patch_field="ref_67",
            extra=True,
            questions=["Previous?", "New?"],
        )
        self.assertEqual(reviewed[-1].unresolved_questions, ["Previous?", "New?"])

    async def test_review_of_question_allows_replacing_it(self):
        _, _, reviewed = await self.run_repair(
            ["/unresolved_questions/0"],
            extra=True,
            questions=["Obsolete?"],
            expect_full=True,
        )
        self.assertEqual(reviewed[-1].unresolved_questions, ["New?"])

    async def test_new_unbound_field_cannot_borrow_neighboring_dependencies(self):
        await self.run_repair(
            ["/target_entities/0/fields"], extra=True, expect_full=True
        )

    def test_include_review_owner_even_if_missing_from_binding(self):
        draft = mapping_result().output
        draft.feature_feasibility.append(
            draft.feature_feasibility[0].model_copy(
                update={"requirement_id": "REQ-002"}
            )
        )
        finding = rejection("MAP-001").review.findings[0]
        finding.item_key = "REQ-002"
        self.assertEqual(
            MappingRepair.from_findings(draft, [finding]).feasibility_ids, {"REQ-002"}
        )
        finding.item_key = None
        self.assertTrue(MappingRepair.from_findings(draft, [finding]).whole_assessment)

    async def test_repair_changes_only_the_cited_input_then_reassesses_and_reviews_all(
        self,
    ):
        counts, scopes, reviewed = await self.run_repair(["mappings[67] (MAP-068)"])
        self.assertEqual(counts["MappingPlan"], 1)
        self.assertEqual(counts["MappingAssessment"], 2)
        self.assertEqual(len(scopes), 3)
        self.assertEqual(scopes[-1], ["ref_67"])
        changed = [
            a.mapping_id
            for a, b in zip(reviewed[0].mappings, reviewed[1].mappings, strict=True)
            if a != b
        ]
        self.assertEqual(changed, ["MAP-068"])

    async def test_assessment_finding_reuses_all_field_bindings(self):
        counts, scopes, _ = await self.run_repair(["feature_feasibility[0]"])
        self.assertEqual(
            (counts["MappingPlan"], len(scopes), counts["MappingAssessment"]), (1, 2, 2)
        )

    async def test_missing_target_field_is_patched_without_rebuilding_mapping_groups(
        self,
    ):
        counts, scopes, reviewed = await self.run_repair(["/target_entities/0/fields"])
        self.assertEqual(counts["MappingPlan"], 1)
        self.assertEqual(counts["TargetFieldsPatch"], 1)
        self.assertEqual(counts["MappingAssessment"], 2)
        self.assertEqual(len(scopes), 2)
        before, after = reviewed
        self.assertEqual(before.mappings, after.mappings)
        self.assertEqual(
            before.target_entities[0],
            after.target_entities[0].model_copy(
                update={"fields": after.target_entities[0].fields[:-1]}
            ),
        )
        self.assertEqual(
            after.target_entities[0].fields[-1].name, "advisor_brief_priority"
        )

    async def test_target_field_edit_rechecks_only_its_dependent_binding(self):
        counts, scopes, reviewed = await self.run_repair(
            ["/target_entities/0/fields/67/business_meaning"], patch_field="ref_67"
        )
        self.assertEqual(counts["MappingPlan"], 1)
        self.assertEqual(counts["TargetFieldsPatch"], 1)
        self.assertEqual(scopes[-1], ["ref_67"])
        before, after = reviewed
        self.assertEqual(before.mappings[:67], after.mappings[:67])
        self.assertEqual(before.mappings[68:], after.mappings[68:])
        self.assertEqual(before.mappings[67].mapping_id, after.mappings[67].mapping_id)

    def test_target_field_patch_rejects_unrelated_fields_and_unknown_inputs(self):
        draft = mapping_result().output
        field = draft.target_entities[0].fields[0]
        entity_id = draft.target_entities[0].entity_id
        repair = MappingRepair.from_findings(
            draft, rejection("/target_entities/0/fields").review.findings
        )
        self.assertIsNotNone(repair)
        catalog = data_sources_result().output
        for edit, inputs in (
            (field.model_copy(update={"business_meaning": "Uncited update"}), []),
            (
                field.model_copy(update={"name": "priority"}),
                [{"source_id": "SRC-999", "source_field": "missing"}],
            ),
        ):
            patch = TargetFieldsPatch.model_validate(
                {
                    "edits": [{"entity_id": entity_id, "field": edit.model_dump()}],
                    "source_fields": inputs,
                }
            )
            with self.assertRaises(DataDesignValidationError):
                repair.apply_target_patch(patch, catalog)
        self.assertEqual(draft.target_entities[0].fields, [field])

    async def test_repeated_rejection_falls_back_to_full_plan(self):
        counts, scopes, _ = await self.run_repair(["mappings[0]", "mappings[0]"])
        self.assertEqual((counts["MappingPlan"], len(scopes)), (2, 5))

    async def test_flag_off_and_unresolvable_findings_use_full_plan(self):
        for location, enabled in [
            ("mappings[0]", False),
            ("mappings[0] (MAP-002)", True),
            ("target_entities[0] and mappings[0]", True),
            ("unmapped_fields[9]", True),
        ]:
            with self.subTest(location=location):
                counts, scopes, _ = await self.run_repair([location], enabled)
                self.assertEqual((counts["MappingPlan"], len(scopes)), (2, 4))
