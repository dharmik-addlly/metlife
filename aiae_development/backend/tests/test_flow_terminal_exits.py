"""A final outcome repeated in a generated route need not trigger a model call."""

from unittest import TestCase

from core.v1.services.data_design.flow_draft import _distinct_exits
from core.v1.services.data_design.schemas import ScenarioPath


class FlowExitTests(TestCase):
    def test_normalizes_each_run_without_changing_the_saved_part(self):
        path = ScenarioPath(
            scenario_id="REQ-001-SC-01",
            trigger_step_id="STEP-001",
            required_step_ids=["STEP-002", "STEP-003"],
            result_step_ids=["STEP-003"],
            additional_runs=[
                dict(
                    trigger_step_id="STEP-004",
                    required_step_ids=["STEP-005"],
                    result_step_ids=["STEP-005"],
                )
            ],
        )
        before = path.model_dump_json()
        terminal = {"STEP-003", "STEP-005"}
        result = _distinct_exits(path, terminal)
        self.assertEqual(result.required_step_ids, ["STEP-002"])
        self.assertEqual(result.additional_runs[0].required_step_ids, [])
        self.assertEqual(result.result_step_ids, ["STEP-003"])
        self.assertEqual(result.additional_runs[0].result_step_ids, ["STEP-005"])
        self.assertEqual(path.model_dump_json(), before)
        self.assertEqual(_distinct_exits(result, terminal), result)

    def test_ambiguous_exits_are_left_to_the_route_validator(self):
        for exits, required in [
            (["STEP-002"], ["STEP-002"]),
            (["STEP-003", "STEP-004"], ["STEP-003"]),
            (["STEP-003"], ["STEP-003", "STEP-002"]),
            (["STEP-001"], ["STEP-001"]),
        ]:
            with self.subTest(exits=exits, required=required):
                path = ScenarioPath(
                    scenario_id="REQ-001-SC-01",
                    trigger_step_id="STEP-001",
                    required_step_ids=required,
                    result_step_ids=exits,
                )
                self.assertEqual(_distinct_exits(path, {"STEP-001", "STEP-003"}), path)
