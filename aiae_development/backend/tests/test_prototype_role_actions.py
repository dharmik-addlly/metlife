"""Approved role actions stay scoped to the actor, requirement and control."""

import json
import unittest
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.prototype.role_actions import check_role_actions, role_actions
from tests.prototype_fixture import prototype_plan
from utils.v1.errors import ProviderUnavailableError


class PrototypeRoleActionTests(unittest.TestCase):
    def test_role_action_requires_an_owned_control_and_runnable_evidence(self):
        step = dict(
            step_id="STEP-070",
            kind="action",
            name="Assign review",
            actor="Manager",
            requirement_ids=["REQ-001"],
            evidence=[{"locator": "Permission · Manager · assign open reviews"}],
        )
        revoke = dict(
            step,
            step_id="STEP-073",
            name="Revoke assignment",
            actor="Administrator",
            evidence=[],
        )
        uat = json.dumps(
            dict(
                scenario="Revoked",
                expected_result="Access denied",
                steps=["Have an Administrator revoke the assignment with a reason."],
            )
        )
        case = """## TC-001 · Revoked assignment

- **Requirements:** REQ-001
- **Scenarios:** REQ-001-SC-03
- **Category:** permission
- **Mandatory:** Yes
- **Audience:** business
- **Business workflow:** Review
- **Business UAT:** UAT_STEPS
- **Preconditions:**
- Signed in
- **Steps:**
1. Revoke the assignment.
- **Expected result:** Access denied.
""".replace("UAT_STEPS", uat)
        flow = AISource(
            uuid4(),
            "flow",
            "data_flow_design",
            "application/json",
            json.dumps({"steps": [step, revoke, dict(step, kind="router")]}),
        )

        def extract(markdown):
            return role_actions(
                (
                    flow,
                    AISource(
                        uuid4(),
                        "cases",
                        "test_case_baseline",
                        "text/markdown",
                        markdown,
                    ),
                )
            )

        actions = extract(case)
        self.assertEqual([a.step for a in actions], ["STEP-070", "STEP-073"])
        for deferred in (
            case.replace("Mandatory:** Yes", "Mandatory:** No"),
            case.replace("Signed in", "Blocked until: service is ready"),
        ):
            self.assertEqual([a.step for a in extract(deferred)], ["STEP-070"])

        plan = prototype_plan()
        first, second = plan.screens
        first.roles = ["Administrator"]
        second.roles = ["Manager"]
        plan.journeys[0].actor = "Administrator"
        control = first.interactions[0]
        control.flow_step_ids = ["STEP-073", "STEP-070"]
        with self.assertRaises(ProviderUnavailableError) as error:
            check_role_actions(plan, actions)
        self.assertIn("STEP-070", error.exception.detail)
        self.assertNotIn("STEP-073", error.exception.detail)
        second.interactions = [
            control.model_copy(update={"flow_step_ids": ["STEP-070"]})
        ]
        with self.assertRaises(ProviderUnavailableError):
            check_role_actions(plan, actions)
        plan.journeys.append(
            plan.journeys[0].model_copy(
                update={"actor": "Manager", "screen_ids": [second.screen_id]}
            )
        )
        check_role_actions(plan, actions)
        second.interactions[0].shared_navigation = True
        with self.assertRaises(ProviderUnavailableError):
            check_role_actions(plan, actions)
