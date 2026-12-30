"""Test review prompt size, content identity and strict citation enforcement."""

import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from core.v1.integrations.gemini.schema_compatibility import compact_schema
from core.v1.services.agents.runtime.contracts import AIRequest, _schema_contract
from core.v1.services.agents.runtime.quality_review import (
    _candidate_contract,
    review_artifact,
)
from core.v1.services.data_design.flow_review import flow_fields
from core.v1.services.data_design.schemas import (
    DataFlowDesign,
    MappingFeasibilityDesign,
)
from tests.agent_stream_results import _agent_result
from tests.test_data_design_lifecycle import flow_result


class ReviewRequestEfficiencyTests(unittest.IsolatedAsyncioTestCase):
    def test_review_schema_omits_only_redundant_labels(self):
        original = MappingFeasibilityDesign.model_json_schema()
        candidate = json.loads(_candidate_contract(MappingFeasibilityDesign))["schema"]
        self.assertLess(len(json.dumps(candidate)), len(json.dumps(original)))
        for name, schema in [
            ("MappingFeasibilityDesign", candidate),
            *candidate["$defs"].items(),
        ]:
            expected = (
                original
                if name == "MappingFeasibilityDesign"
                else original["$defs"][name]
            )
            for prop, field in schema.get("properties", {}).items():
                if "title" not in field and "title" in expected["properties"][prop]:
                    field["title"] = prop.replace("_", " ").title()
        self.assertEqual(candidate, original)
        self.assertEqual(_schema_contract(MappingFeasibilityDesign), original)

    def test_dynamic_provider_schema_cannot_leak_to_another_request(self):
        with patch.object(
            DataFlowDesign, "model_json_schema", wraps=DataFlowDesign.model_json_schema
        ) as build:
            a = compact_schema(DataFlowDesign, flow_source_ids=("a",))
            a["$defs"]["DataFlowCitation"]["properties"]["artifact_id"]["enum"].append(
                "bad"
            )
            b = compact_schema(DataFlowDesign, flow_source_ids=("b",))
            again = compact_schema(DataFlowDesign, flow_source_ids=("a",))
            self.assertEqual(
                b["$defs"]["DataFlowCitation"]["properties"]["artifact_id"]["enum"],
                ["b"],
            )
            self.assertEqual(
                again["$defs"]["DataFlowCitation"]["properties"]["artifact_id"]["enum"],
                ["a"],
            )
            self.assertLessEqual(build.call_count, 1)

    async def test_large_flow_review_retains_complete_versioned_route_references(self):
        graph = flow_result().output
        step = graph.steps[0]
        step.rules.extend(f"Preserve condition {i}" for i in range(25))
        step.transitions.append(
            step.transitions[0].model_copy(update={"condition": "Other"})
        )
        index = flow_fields(graph)
        case = graph.scenario_paths[0].scenario_id
        ref = next(
            key for key in index.references if key.startswith("STEP-001/description@")
        )
        self.assertEqual(
            json.loads(_candidate_contract(DataFlowDesign))["schema"],
            DataFlowDesign.model_json_schema(),
        )

        key = ref.replace("/description@", "@")

        async def generate(req):
            prompt = "\n".join(m.text for m in req.messages)
            grouped = next(
                json.loads(message.text.partition("Keys and eligible fields: ")[2])
                for message in req.messages
                if "Keys and eligible fields: " in message.text
            )
            self.assertIn("description", grouped[key])
            self.assertNotIn("transitions/1/condition", prompt)
            return _agent_result(
                dict(
                    coverage=[
                        dict(
                            evidence=case,
                            candidate_location=location,
                            candidate_reference=field,
                            status="covered",
                            explanation="Covered",
                        )
                    ],
                    findings=[],
                    decision_checks=[],
                ),
                "r",
            )

        for location, field in (("ref", ref), (key, "description")):
            with self.subTest(location=location, field=field):
                verdict = await review_artifact(
                    SimpleNamespace(generate=generate),
                    AIRequest("Generate", (), (), DataFlowDesign, "test", "v1", "low"),
                    graph,
                    field_index=index,
                    required_coverage_ids={case},
                    require_candidate_quotes=True,
                    retry_invalid_response=False,
                    enforce_source_inventory=False,
                )
                row = verdict.output.coverage[0]
                self.assertEqual(
                    (
                        row.candidate_location,
                        row.candidate_reference,
                        row.candidate_quote,
                    ),
                    ("/steps/0/description", ref, step.description),
                )
