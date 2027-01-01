"""Check the provider encoding independently of section graph validation."""

import json
import unittest
from copy import deepcopy
from types import SimpleNamespace
from uuid import UUID

from pydantic import ValidationError

from core.v1.integrations.gemini.provider import GeminiAIProvider
from core.v1.integrations.gemini.schema_compatibility import compact_schema
from core.v1.services.data_design.flow_part import CompactFlowPart
from core.v1.services.data_design.rendering import DataDesignValidationError


class CompactFlowPartTests(unittest.TestCase):
    def setUp(self):
        self.sources = UUID(int=1), UUID(int=2)
        self.wire = {
            "steps": [
                {
                    "id": 0,
                    "actor": None,
                    "description": "Record a withdrawal.",
                    "inputs": ["ENT-124", "STEP-055"],
                    "outputs": ["ENT-124"],
                    "writes": [
                        {"entity": "ENT-124", "op": "update", "fields": ["FLD-004"]}
                    ],
                    "rules": ["Retain earlier decisions."],
                    "failures": ["Pause delivery."],
                    "evidence": [
                        {"source": 2, "at": "Table 2 § 3"},
                        {"source": 1, "at": "p.1/row-9"},
                        {"source": 2, "at": "p.2/row-8"},
                    ],
                }
            ],
            "paths": [
                {
                    "case": "0001.007",
                    "start": 0,
                    "via": [3],
                    "ends": [4],
                    "runs": [{"start": 12, "via": [124], "ends": [999, 222]}],
                }
            ],
            "links": [{"case": "0001.007", "step": 124}],
            "questions": ["Who owns the follow-up?"],
        }

    def test_transport_preserves_sources_multiple_runs_writes_and_case_attribution(
        self,
    ):
        for response in (
            SimpleNamespace(text=json.dumps(self.wire)),
            SimpleNamespace(parsed=self.wire),
        ):
            parsed = GeminiAIProvider._validate_output(response, CompactFlowPart)
            section = parsed.expand(self.sources)
            (step,) = section.steps
            self.assertEqual(step.step_id, "STEP-000")
            self.assertEqual(step.input_ids, ["ENT-124", "STEP-055"])
            self.assertEqual(step.output_ids, ["ENT-124"])
            self.assertEqual(
                [(c.artifact_id, c.locator) for c in step.evidence],
                [
                    (self.sources[1], "Table 2 § 3"),
                    (self.sources[0], "p.1/row-9"),
                    (self.sources[1], "p.2/row-8"),
                ],
            )
            self.assertEqual(
                step.record_writes[0].model_dump(),
                {"entity_id": "ENT-124", "operation": "update", "fields": ["FLD-004"]},
            )
            self.assertEqual(
                section.scenario_paths[0].model_dump(),
                {
                    "scenario_id": "REQ-0001-SC-007",
                    "trigger_step_id": "STEP-000",
                    "required_step_ids": ["STEP-003"],
                    "result_step_ids": ["STEP-004"],
                    "additional_runs": [
                        {
                            "trigger_step_id": "STEP-012",
                            "required_step_ids": ["STEP-124"],
                            "result_step_ids": ["STEP-999", "STEP-222"],
                        }
                    ],
                },
            )
            self.assertEqual(
                section.scenario_links[0].model_dump(),
                {"scenario_id": "REQ-0001-SC-007", "step_id": "STEP-124"},
            )
            self.assertEqual(section.unresolved_questions, self.wire["questions"])

    def test_invalid_indices_or_ids_cannot_be_coerced_into_valid_references(self):
        for key, bad in (
            ("source", -1),
            ("source", 0),
            ("source", True),
            ("source", "1"),
            ("at", ""),
        ):
            with self.subTest(key=key, bad=bad), self.assertRaises(ValidationError):
                raw = deepcopy(self.wire)
                raw["steps"][0]["evidence"][0][key] = bad
                CompactFlowPart.model_validate(raw)
        for key, bad in (
            ("case", "1.07"),
            ("start", True),
            ("start", 1000),
            ("ends", []),
        ):
            with self.subTest(key=key, bad=bad), self.assertRaises(ValidationError):
                raw = deepcopy(self.wire)
                raw["paths"][0][key] = bad
                CompactFlowPart.model_validate(raw)
        with self.assertRaises(DataDesignValidationError):
            CompactFlowPart.model_validate(self.wire).expand(self.sources[:1])

    def test_transport_constrains_indices_to_the_current_distinct_sources(self):
        def source_field(ids):
            schema = compact_schema(CompactFlowPart, flow_source_ids=ids)
            return schema["$defs"]["IndexedCitation"]["properties"]["source"]

        a, b = map(str, self.sources)
        self.assertEqual(source_field((b, a, b))["maximum"], 2)
        self.assertEqual(source_field((a, a))["maximum"], 1)
        self.assertNotIn("maximum", source_field(()))

    def test_step_constraints_match_data_flow_step(self):
        from core.v1.services.data_design.flow_part import StepDetails, _Step
        from core.v1.services.data_design.schemas import DataFlowStep

        expected = DataFlowStep.model_json_schema()["properties"]
        for model in (StepDetails, _Step):
            props = model.model_json_schema()["properties"]
            with self.subTest(model=model.__name__):
                self.assertEqual(props["actor"], expected["actor"])
                self.assertEqual(props["description"], expected["description"])
                self.assertEqual(props["evidence"]["minItems"], 1)
        self.assertEqual(
            StepDetails.model_json_schema()["properties"]["step_id"]["pattern"],
            expected["step_id"]["pattern"],
        )
