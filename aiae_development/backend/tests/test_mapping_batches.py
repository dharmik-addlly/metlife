"""Validate large catalog mapping, scoped repairs and the final review gate."""

import asyncio
import json
import unittest
from collections import Counter
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIRequest, AISource
from core.v1.services.data_design.evidence import DataDesignEvidence, EvidenceItem
from core.v1.services.data_design.generation import DataDesignGenerationService
from core.v1.services.data_design.mapping_batches import generate_mapping
from core.v1.services.data_design.mapping_repair import MappingRepair, TargetFieldsPatch
from core.v1.services.data_design.rendering import (
    DataDesignRenderer,
    DataDesignValidationError,
)
from core.v1.services.data_design.schemas import (
    MappingFeasibilityDesign,
    UnmappedSourceField,
)
from core.v1.services.data_design.specs import MAPPING_SPEC
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from tests.test_data_design_lifecycle import data_sources_result, mapping_result
from utils.v1.enum import ArtifactClassification
from utils.v1.errors import ProviderUnavailableError


class MappingBatchTests(unittest.IsolatedAsyncioTestCase):
    async def test_truncated_group_resumes_only_its_unfinished_part(self):
        catalog = data_sources_result().output
        source = catalog.sources[0]
        source.fields = [
            source.fields[0].model_copy(update={"name": f"field_{i}"})
            for i in range(139)
        ]
        sample = mapping_result().output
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
        request = AIRequest(
            "Map data", (), (supplied,), MappingFeasibilityDesign, "fake", "test", "low"
        )
        storage = MemoryArtifactStorage()
        counts = Counter()
        scopes = []
        other_half_started = asyncio.Event()

        async def generate(req):
            schema = req.response_schema
            counts[schema.__name__] += 1
            if schema.__name__ == "MappingPlan":
                output = schema(
                    target_entities=[entity], design_rationale="Retain each input."
                )
            elif schema.__name__ == "MappingBatch":
                shared_plan, current_slice = req.sources[-2:]
                self.assertTrue(shared_plan.cacheable)
                self.assertFalse(current_slice.cacheable)
                self.assertEqual(shared_plan.category, "mapping_target_plan")
                self.assertEqual(
                    json.loads(shared_plan.content)["target_entities"],
                    [entity.model_dump()],
                )
                self.assertNotIn(shared_plan.content, req.messages[-1].text)
                fields = json.loads(req.sources[-1].content)["sources"][0]["fields"]
                first = fields[0]["name"]
                scope = (first, len(fields))
                scopes.append(scope)
                if scope == ("field_128", 11):
                    raise ProviderUnavailableError("provider_output_truncated")
                if scope == ("field_128", 6):
                    await asyncio.wait_for(other_half_started.wait(), 2)
                if scope == ("field_134", 5) and scopes.count(scope) == 1:
                    other_half_started.set()
                    await asyncio.sleep(0)
                    raise ProviderUnavailableError("provider_unavailable")
                output = schema(
                    mappings=[
                        sample.mappings[0].model_copy(
                            update={
                                "source_field": field["name"],
                                "target_field": field["name"],
                                "mapping_id": f"MAP-{i:03}",
                            }
                        )
                        for i, field in enumerate(fields, 1)
                    ],
                    unmapped_fields=[],
                )
            else:
                self.assertEqual(schema.__name__, "MappingAssessment")
                output = schema(
                    feature_feasibility=sample.feature_feasibility,
                    unresolved_questions=[],
                )
            return _agent_result(output, "x")

        async def run(current=request):
            return await generate_mapping(
                SimpleNamespace(generate=generate),
                current,
                {"REQ-001"},
                None,
                lambda output: DataDesignRenderer.mapping(
                    output,
                    {source.source_id: {f.name for f in source.fields}},
                    {"REQ-001"},
                ),
                (supplied,),
                storage=storage,
                checkpoint_scope="same-run",
            )

        with self.assertRaises(ProviderUnavailableError) as interrupted:
            await run()
        self.assertEqual(interrupted.exception.error_code, "provider_unavailable")
        result = await run()
        resumed = await run()
        self.assertEqual(resumed.output, result.output)
        self.assertEqual(resumed.input_token_count, 0)

        self.assertEqual(counts["MappingPlan"], 1)
        self.assertEqual(counts["MappingAssessment"], 1)
        self.assertEqual(
            Counter(scopes),
            {
                ("field_0", 64): 1,
                ("field_64", 64): 1,
                ("field_128", 11): 1,
                ("field_128", 6): 1,
                ("field_134", 5): 2,
            },
        )
        self.assertEqual(
            [row.mapping_id for row in result.output.mappings],
            [f"MAP-{i:03}" for i in range(1, 140)],
        )
        await run(replace(request, prompt_version="updated"))
        self.assertEqual(counts["MappingPlan"], 2)
        self.assertEqual(scopes.count(("field_0", 64)), 2)

    async def test_resume_after_target_patch_reuses_validated_edit(self):
        draft = mapping_result().output
        entity = draft.target_entities[0]
        field = entity.fields[0]
        catalog = data_sources_result().output
        source = AISource(
            uuid4(),
            "catalog.json",
            "data_source_catalog",
            "application/json",
            catalog.model_dump_json(),
        )
        request = AIRequest(
            "Map", (), (source,), MappingFeasibilityDesign, "fake", "test", "low"
        )
        storage = MemoryArtifactStorage()
        repair = MappingRepair(
            draft, frozenset(), frozenset({(entity.entity_id, field.name)})
        )
        calls = Counter()

        async def generate(req):
            schema = req.response_schema
            calls[schema.__name__] += 1
            if schema is TargetFieldsPatch:
                output = schema(
                    edits=[
                        dict(
                            entity_id=entity.entity_id,
                            field=field.model_copy(
                                update={"business_meaning": "Corrected definition"}
                            ),
                        )
                    ],
                    source_fields=[],
                )
            elif schema.__name__ == "MappingBatch":
                if calls["MappingBatch"] == 1:
                    raise ProviderUnavailableError("provider_unavailable")
                output = schema(mappings=draft.mappings, unmapped_fields=[])
            else:
                output = schema(
                    feature_feasibility=draft.feature_feasibility,
                    unresolved_questions=[],
                )
            return _agent_result(output, "x")

        async def run():
            return await generate_mapping(
                SimpleNamespace(generate=generate),
                request,
                {"REQ-001"},
                None,
                lambda output: DataDesignRenderer.mapping(
                    output, {"SRC-001": {"consent_status"}}, {"REQ-001"}
                ),
                (source,),
                repair=repair,
                storage=storage,
                checkpoint_scope="same-run",
            )

        with self.assertRaises(ProviderUnavailableError):
            await run()
        result = await run()
        self.assertEqual(
            result.output.target_entities[0].fields[0].business_meaning,
            "Corrected definition",
        )
        self.assertEqual(
            calls, {"TargetFieldsPatch": 1, "MappingBatch": 2, "MappingAssessment": 1}
        )

    def test_exclusion_cannot_describe_an_active_mapping(self):
        output = mapping_result().output
        output.unmapped_fields = [
            UnmappedSourceField(
                source_id="SRC-001",
                source_field="leads.first_name",
                reason="Lead customer given name managed by ENT-001.",
            )
        ]
        with self.assertRaises(DataDesignValidationError) as caught:
            DataDesignRenderer.mapping(
                output, {"SRC-001": {"consent_status", "leads.first_name"}}, {"REQ-001"}
            )
        self.assertIn("leads.first_name", caught.exception.detail)

    def test_login_secret_cannot_populate_an_email_address(self):
        output = mapping_result().output
        output.target_entities[0].fields[0].name = "email"
        output.mappings[0].source_field = "loginrequest.password"
        output.mappings[0].target_field = "email"
        with self.assertRaises(DataDesignValidationError):
            DataDesignRenderer.mapping(
                output, {"SRC-001": {"loginrequest.password"}}, {"REQ-001"}
            )

    def test_direct_copies_cannot_overwrite_other_fields_from_same_record(self):
        output = mapping_result().output
        output.target_entities[0].fields[0].name = "memo"
        output.mappings = [
            output.mappings[0].model_copy(
                update={
                    "source_field": field,
                    "target_field": "memo",
                    "mapping_id": f"MAP-{i:03}",
                    "transformation": "Copy as is.",
                }
            )
            for i, field in enumerate(["request.memo", "request.phone"], 1)
        ]
        with self.assertRaises(DataDesignValidationError) as caught:
            DataDesignRenderer.mapping(
                output, {"SRC-001": {"request.memo", "request.phone"}}, {"REQ-001"}
            )
        self.assertIn("request.phone", caught.exception.detail)
        output.mappings[1].source_field = "other.memo"
        DataDesignRenderer.mapping(
            output, {"SRC-001": {"request.memo", "other.memo"}}, {"REQ-001"}
        )

    async def test_only_bad_group_is_retried_and_complete_design_is_reviewed(self):
        catalog = data_sources_result().output
        source = catalog.sources[0]
        source.fields = [
            source.fields[0].model_copy(update={"name": f"field_{i}"})
            for i in range(353)
        ]
        sample = mapping_result().output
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
            (EvidenceItem(supplied.artifact_id, uuid4(), "checksum", supplied),),
            None,
            (),
            None,
        )
        request = AIRequest(
            "Map data", (), (supplied,), MappingFeasibilityDesign, "fake", "test", "low"
        )
        counts = Counter()

        async def generate(req):
            schema = req.response_schema
            counts[schema.__name__] += 1
            if schema.__name__ == "MappingPlan":
                output = schema(
                    target_entities=[entity],
                    design_rationale="Retain each input independently.",
                )
            elif schema.__name__ == "MappingBatch":
                scope = next(
                    s for s in req.sources if s.category == "data_source_catalog"
                )
                fields = json.loads(scope.content)["sources"][0]["fields"]
                self.assertFalse(scope.cacheable)
                self.assertLessEqual(len(fields), 64)
                start = fields[0]["name"]
                counts[start] += 1
                if start == "field_0" and counts[start] == 1:
                    fields = fields[:-1]
                elif start == "field_0":
                    self.assertIn("field_63", req.messages[-1].text)
                output = schema(
                    mappings=[
                        sample.mappings[0].model_copy(
                            update={
                                "source_field": f["name"],
                                "target_field": f["name"],
                                "mapping_id": f"MAP-{n:03}",
                            }
                        )
                        for n, f in enumerate(reversed(fields), 1)
                    ],
                    unmapped_fields=[],
                )
            elif schema.__name__ == "MappingAssessment":
                item = sample.feature_feasibility[0]
                item.mapping_ids = (
                    ["MAP-999"] if counts[schema.__name__] == 1 else ["MAP-353"]
                )
                output = schema(feature_feasibility=[item], unresolved_questions=[])
            else:
                self.fail("Full-catalog generation requested")
            return _agent_result(output, "x")

        provider = SimpleNamespace(generate=generate)
        with patch(
            "core.v1.services.data_design.generation.review_artifact",
            new_callable=AsyncMock,
            return_value=_agent_result(sample, "y"),
        ) as review:
            result, rendered = await DataDesignGenerationService._draft(
                provider, request, evidence, MAPPING_SPEC, {"REQ-001"}, (), None, None
            )
        review.assert_awaited_once()
        self.assertEqual(review.await_args.args[2], result.output)
        (packed,) = review.await_args.args[1].sources
        self.assertLess(len(packed.content), len(supplied.content))
        fields = json.loads(packed.content)["evidence"]["sources"][0]["fields"]
        self.assertEqual(
            [dict(zip(fields["columns"], row, strict=True)) for row in fields["rows"]],
            [field.model_dump(mode="json") for field in source.fields],
        )
        self.assertEqual(counts["MappingPlan"], 1)
        self.assertEqual(counts["MappingBatch"], 7)
        self.assertEqual(counts["MappingAssessment"], 2)
        self.assertEqual(result.input_token_count, 11 * 12)
        self.assertEqual(
            [m.mapping_id for m in result.output.mappings],
            [f"MAP-{i:03}" for i in range(1, 354)],
        )
        self.assertEqual(
            [m.source_field for m in result.output.mappings],
            [f.name for f in source.fields],
        )
        self.assertEqual(
            json.loads(rendered.structured_json), result.output.model_dump(mode="json")
        )
