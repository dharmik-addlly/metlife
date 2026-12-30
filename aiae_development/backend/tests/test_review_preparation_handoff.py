"""Exercise committed Test Case generation, private drafting and actual approval."""

from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID

from sqlalchemy import select

from config.v1.agent_run_config import agent_run_config
from core.v1.services.prototype.schemas import PrototypeApplication, PrototypePlan
from core.v1.services.telemetry.observations import (
    ObservedProvider,
    WorkflowObservations,
)
from model.database.v1 import Approval, Artifact
from tests.agent_stream_results import (
    LifecycleProvider,
    _agent_result,
    test_cases_result,
)
from tests.prototype_fixture import (
    PrototypeLifecycleCase,
    application_output,
    prototype_plan,
)
from tests.requirements_lifecycle_fixture import RequirementsLifecycleCase
from utils.v1.enum import LifecycleStage, RoleKey


class ReviewPreparationHandoffTests(RequirementsLifecycleCase):
    add_input = PrototypeLifecycleCase.add_input

    async def test_pending_case_artifact_supplies_the_approved_prototype_writer(self):
        await self.approve_context()
        requirements = self._event_data(
            self.requirements_started_response, "requirements_completed"
        )
        self.grant_roles(RoleKey.BUSINESS_OWNER, RoleKey.QA_LEAD)
        await self.session.commit()
        approved = await self.decide(
            requirements["conversation_id"],
            "decide_requirements",
            requirements["requirement_baseline_artifact_id"],
        )
        self.assertIn("waiting_for_data_sources", approved.text)

        for kind in (
            "data_mapping_feasibility",
            "data_flow_design",
            "entity_relationship_design",
            "architecture_design",
        ):
            await self.add_input(kind)
        self.system.current_stage = LifecycleStage.TEST_CASES
        await self.session.commit()

        async def start(action):
            return await self.client.post(
                f"/systems/{self.system.id}/agent-stream", json={"action": action}
            )

        self.provider = LifecycleProvider([test_cases_result()])
        with patch(
            "core.v1.services.lifecycle.review_preparation.offer_review_draft"
        ) as offer:
            cases = await start("start_test_cases")
        self.assertIn("waiting_for_test_case_approval", cases.text, cases.text)
        result = self._event_data(cases, "test_cases_completed")
        case_id = UUID(result["test_case_baseline_artifact_id"])
        offer.assert_called_once()
        stage, candidate_key, compose = offer.call_args.args
        self.assertEqual((stage, candidate_key), ("prototype", str(case_id)))
        self.assertEqual(
            set(
                await self.session.scalars(
                    select(Approval.status).where(Approval.subject_id == case_id)
                )
            ),
            {"pending"},
        )

        background = LifecycleProvider([_agent_result(prototype_plan(), "private")])
        journal = WorkflowObservations()
        # All test sessions use this fixture's rollback-isolated connection.
        await compose(
            ObservedProvider(background, journal),
            SimpleNamespace(session=lambda: nullcontext(self.session)),
        )
        self.assertEqual(
            [call.response_schema for call in background.requests], [PrototypePlan]
        )
        self.assertIsNone(
            await self.session.scalar(
                select(Artifact.id).where(
                    Artifact.system_id == self.system.id,
                    Artifact.kind == "html_prototype",
                )
            )
        )

        approved = await self.decide(
            result["conversation_id"], "decide_test_cases", case_id
        )
        self.assertIn("workflow_completed", approved.text, approved.text)
        self.provider = LifecycleProvider([_agent_result(application_output(), "app")])
        with patch.multiple(
            agent_run_config,
            AIAE_PREPARE_SYNTHETIC_DATA=False,
            AIAE_PREPARE_PLANNING_OUTCOMES=False,
        ):
            proto = await start("start_prototype")
        self.assertIn("waiting_for_prototype_approval", proto.text, proto.text)
        self.assertIn("Reused the prepared draft", proto.text)
        self.assertEqual(
            [call.response_schema for call in self.provider.requests],
            [PrototypeApplication],
        )
