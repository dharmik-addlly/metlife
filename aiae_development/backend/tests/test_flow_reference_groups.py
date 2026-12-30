"""Exercise the compact Data Flow citation format through the normal review gate."""

import json
import unittest
from types import SimpleNamespace

from core.v1.services.agents.runtime.contracts import AIRequest
from core.v1.services.agents.runtime.quality_review import (
    InvalidReviewResponseError,
    review_artifact,
)
from core.v1.services.agents.runtime.quality_review_models import ReviewCoveragePatch
from core.v1.services.data_design.flow_review import flow_fields
from core.v1.services.data_design.schemas import DataFlowDesign
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from tests.test_data_design_lifecycle import flow_result


class FlowReferenceGroupsTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.graph = flow_result().output
        step = self.graph.steps[0]
        step.rules = [f"Verify consent for channel {n}" for n in range(20)]
        step.transitions.append(
            step.transitions[0].model_copy(update={"condition": "Unselected"})
        )
        self.index = flow_fields(self.graph)
        self.case = self.graph.scenario_paths[0].scenario_id
        self.valid = next(
            key for key in self.index.references if key.startswith("STEP-001/rules/1@")
        )
        self.group = self.valid.replace("/rules/1", "")
        self.calls = []

    async def review(self, location, field, *, storage=None, repair=False):
        async def generate(request):
            self.calls.append(request)
            row = dict(
                evidence=self.case,
                candidate_location=location,
                candidate_reference=field,
                status="covered",
                explanation="Verified",
            )
            if request.response_schema is ReviewCoveragePatch:
                self.assertTrue(repair)
                row.update(
                    coverage_index=0,
                    candidate_location="ref",
                    candidate_reference=self.valid,
                )
                return _agent_result(dict(corrections=[row], missing_coverage=[]), "r")
            return _agent_result(
                dict(coverage=[row], decision_checks=[], findings=[]), "r"
            )

        return await review_artifact(
            SimpleNamespace(generate=generate),
            AIRequest("Flow", (), (), DataFlowDesign, "fake", "v1", "low"),
            self.graph,
            field_index=self.index,
            required_coverage_ids={self.case},
            require_candidate_quotes=True,
            enforce_source_inventory=False,
            repair_review_citations=repair,
            retry_invalid_response=repair,
            storage=storage,
        )

    async def test_index_preserves_exact_eligible_keys_and_restores_cached_citations(
        self,
    ):
        storage = MemoryArtifactStorage()
        first = await self.review(self.group, "rules/1", storage=storage)
        cached = await self.review(self.group, "rules/1", storage=storage)
        self.assertEqual(len(self.calls), 1)
        grouped = next(
            json.loads(m.text.partition("Keys and eligible fields: ")[2])
            for m in self.calls[0].messages
            if "Keys and eligible fields: " in m.text
        )
        expanded = {
            f"{key.split('@')[0]}/{name}@{key.split('@')[1]}"
            for key, fields in grouped.items()
            for name in fields
        }
        self.assertEqual(
            expanded,
            {
                key
                for key, path in self.index.references.items()
                if path in self.index.eligible[self.case]
            },
        )
        self.assertNotIn("transitions/1/condition", grouped[self.group])
        legacy = await self.review("ref", self.valid)
        self.assertEqual(first.output, legacy.output)
        self.assertEqual(first.output, cached.output)
        row = first.output.coverage[0]
        self.assertEqual(row.candidate_reference, self.valid)
        self.assertEqual(row.candidate_location, "/steps/0/rules/1")
        self.assertEqual(row.candidate_quote, self.graph.steps[0].rules[1])

    async def test_group_requires_exact_digest_and_on_route_field(self):
        for location, field in (
            ("STEP-001@0000000000", "rules/1"),
            (self.group.replace("@", "/rules@"), "1"),
            (self.group, "transitions/1/condition"),
            (self.group, "rules/123"),
        ):
            with (
                self.subTest(location=location, field=field),
                self.assertRaises(InvalidReviewResponseError),
            ):
                await self.review(location, field)

    async def test_grouped_citation_failure_supports_existing_scoped_correction(self):
        result = await self.review(self.group, "rules/123", repair=True)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(result.output.coverage[0].candidate_reference, self.valid)
