"""Small mapping drafts should survive local validation and review failures."""

import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AIRequest, AISource
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.data_design.evidence import DataDesignEvidence, EvidenceItem
from core.v1.services.data_design.generation import DataDesignGenerationService
from core.v1.services.data_design.mapping_batches import MappingAssessment, MappingBatch
from core.v1.services.data_design.schemas import MappingFeasibilityDesign
from core.v1.services.data_design.specs import MAPPING_SPEC
from tests.agent_stream_results import _agent_result
from tests.test_data_design_lifecycle import data_sources_result, mapping_result
from utils.v1.enum import ArtifactClassification


class MappingValidationRepairTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.catalog = data_sources_result().output
        self.draft = mapping_result().output
        self.correct = self.draft.model_copy(deep=True)
        source = self.catalog.sources[0]
        source.fields.append(source.fields[0].model_copy(update={"name": "region"}))
        entity = self.draft.target_entities[0]
        entity.fields.append(entity.fields[0].model_copy(update={"name": "region"}))
        self.draft.mappings.append(
            self.draft.mappings[0].model_copy(
                update={
                    "mapping_id": "MAP-002",
                    "source_field": "region",
                    "target_field": "region",
                    "requirement_ids": ["REQ-002"],
                }
            )
        )
        self.draft.feature_feasibility.append(
            self.draft.feature_feasibility[0].model_copy(
                update={
                    "requirement_id": "REQ-002",
                    "mapping_ids": ["MAP-002"],
                }
            )
        )
        self.calls = []

    async def generate(self, req):
        schema = req.response_schema
        self.calls.append(schema)
        if schema is MappingFeasibilityDesign:
            self.assertEqual(len(self.calls), 1, "Unexpected full regeneration")
            return _agent_result(self.draft, "d")
        if schema is ArtifactQualityReview:
            return _agent_result(self.correct, "r")
        self.assertTrue(req.recovery)
        self.assertEqual(req.thinking_level, gemini_config.GEMINI_DESIGN_THINKING_LEVEL)
        if schema is MappingBatch:
            fields = json.loads(req.sources[-1].content)["sources"][0]["fields"]
            self.assertEqual([f["name"] for f in fields], ["consent_status"])
            return _agent_result(
                MappingBatch(mappings=self.correct.mappings, unmapped_fields=[]), "b"
            )
        self.assertIs(schema, MappingAssessment)
        self.assertNotIn("REQ-002", req.sources[0].content)
        self.assertIn('Approved requirement IDs\n["REQ-001"]', req.messages[-1].text)
        return _agent_result(
            MappingAssessment(
                feature_feasibility=self.correct.feature_feasibility,
                unresolved_questions=[],
            ),
            "a",
        )

    async def run_draft(self):
        catalog = AISource(
            uuid4(),
            "catalog",
            "data_source_catalog",
            "application/json",
            self.catalog.model_dump_json(),
        )
        baseline = AISource(
            uuid4(),
            "baseline",
            "requirement_baseline",
            "text/markdown",
            "## REQ-001 Consent\n## REQ-002 Region",
        )
        evidence = DataDesignEvidence(
            uuid4(),
            ArtifactClassification.INTERNAL,
            "test",
            (EvidenceItem(catalog.artifact_id, uuid4(), "hash", catalog),),
            None,
            (),
            None,
        )
        request = AIRequest(
            "Map",
            (),
            (baseline, catalog),
            MappingFeasibilityDesign,
            "fake",
            "test",
            "medium",
        )

        async def review(provider, request, candidate, **options):
            self.assertEqual(
                options["thinking_level"], gemini_config.GEMINI_REVIEW_THINKING_LEVEL
            )
            self.assertEqual(options["required_coverage_ids"], {"REQ-001", "REQ-002"})
            self.assertNotIn("review_rows", options)
            self.assertEqual(candidate.mappings[0], self.correct.mappings[0])
            self.assertEqual(candidate.mappings[1], self.draft.mappings[-1])
            self.assertIn(
                self.draft.feature_feasibility[-1], candidate.feature_feasibility
            )
            return await provider.generate(
                AIRequest(
                    "Review", (), (), ArtifactQualityReview, "fake", "test", "high"
                )
            )

        with (
            patch.object(gemini_config, "AIAE_MAPPING_SCOPED_REPAIR_ENABLED", True),
            patch(
                "core.v1.services.data_design.generation.review_artifact",
                side_effect=review,
            ),
        ):
            result, rendered = await DataDesignGenerationService._draft(
                SimpleNamespace(generate=self.generate),
                request,
                evidence,
                MAPPING_SPEC,
                {"REQ-001", "REQ-002"},
                (),
                None,
                None,
            )
        self.assertEqual(result.input_token_count, 12 * len(self.calls))
        self.assertEqual(result.output_token_count, 8 * len(self.calls))
        self.assertEqual(
            json.loads(rendered.structured_json), result.output.model_dump(mode="json")
        )
        return result.output

    async def test_assessment_failure_reuses_every_field_and_reviews_full_design(self):
        self.draft.feature_feasibility[0].mapping_ids = ["MAP-999"]
        result = await self.run_draft()
        self.assertEqual(
            self.calls,
            [MappingFeasibilityDesign, MappingAssessment, ArtifactQualityReview],
        )
        self.assertEqual(result.mappings, self.draft.mappings)
        self.assertEqual(result.feature_feasibility[0].mapping_ids, ["MAP-001"])

    async def test_missing_assessment_only_requests_missing_requirement(self):
        self.draft.feature_feasibility.pop(0)
        result = await self.run_draft()
        self.assertEqual(
            self.calls,
            [MappingFeasibilityDesign, MappingAssessment, ArtifactQualityReview],
        )
        self.assertEqual(len(result.feature_feasibility), 2)

    async def test_field_and_citation_failures_patch_one_binding(self):
        for change in (
            {"target_field": "absent"},
            {"source_references": [str(uuid4())]},
        ):
            with self.subTest(change=change):
                self.calls.clear()
                self.draft.mappings[0] = self.correct.mappings[0].model_copy(
                    update=change
                )
                await self.run_draft()
                self.assertEqual(
                    self.calls,
                    [
                        MappingFeasibilityDesign,
                        MappingBatch,
                        MappingAssessment,
                        ArtifactQualityReview,
                    ],
                )

    async def test_duplicate_questions_keep_one_answerable_catalog_wording(self):
        self.draft.unresolved_questions = [
            "Which team grants source access?",
            "which TEAM grants source access",
            "Which team grants write access?",
        ]
        result = await self.run_draft()
        self.assertEqual(
            result.unresolved_questions,
            [*self.catalog.unresolved_questions, "Which team grants write access?"],
        )
        self.assertEqual(self.calls, [MappingFeasibilityDesign, ArtifactQualityReview])
