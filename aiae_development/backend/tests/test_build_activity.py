"""Delivery-only retries retain task ownership through terminal failure."""

import unittest
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.services.build.activity import read_build_task_activity
from core.v1.services.planning.schemas import PlanningBundle
from tests.build_fixture import build_evidence


class BuildActivityTests(unittest.IsolatedAsyncioTestCase):
    async def failure_activity(self, message, error_code=None, *, event_type="workflow_failed", status="failed", step=None):
        source = next(
            row.source
            for row in build_evidence().additional
            if row.source.category == "implementation_plan"
        )
        plan = PlanningBundle.model_validate_json(source.content)
        task_id = plan.plan.tasks[0].task_id
        now = datetime.now(UTC)
        run = SimpleNamespace(id=uuid4(), status=status)
        events = [
            SimpleNamespace(
                run_id=run.id,
                event_type=kind,
                sequence=index,
                created_at=now,
                payload=payload,
            )
            for index, (kind, payload) in enumerate(
                [
                    (
                        "workflow_progress",
                        {
                            "step": "task_delivery",
                            "task_id": task_id,
                            "message": (
                                "Checking delivery to the development repository"
                            ),
                        },
                    ),
                    (event_type, {"message": message, "error_code": error_code, "step": step}),
                ],
                1,
            )
        ]
        session = SimpleNamespace(scalars=AsyncMock(side_effect=[[run], events, []]))
        with (
            patch(
                "core.v1.services.build.activity.ConversationScopeService.load_visible",
                new=AsyncMock(
                    return_value=SimpleNamespace(version=SimpleNamespace(id=uuid4()))
                ),
            ),
            patch(
                "core.v1.services.build.activity.approved_input",
                new=AsyncMock(
                    return_value=(SimpleNamespace(uploaded_at=now), object())
                ),
            ),
            patch(
                "core.v1.services.build.activity.ArtifactEvidenceService.read_verified",
                new=AsyncMock(return_value=source.content.encode()),
            ),
        ):
            result = await read_build_task_activity(
                session, object(), uuid4(), object()
            )
        return result

    async def test_saved_task_repair_is_visible_during_an_active_run(self):
        result = await self.failure_activity(
            "Checks need repair. Source and results saved.",
            event_type="workflow_progress",
            status="running",
            step="task_needs_repair",
        )
        self.assertEqual(result["tasks"][0]["status"], "awaiting_repair")
        self.assertEqual(result["logs"], [])

    async def test_delivery_retry_failure_belongs_to_the_task(self):
        result = await self.failure_activity("GitHub request timed out")
        task = result["tasks"][0]
        self.assertEqual(task["status"], "needs_attention")
        self.assertEqual(task["logs"][-1]["message"], "GitHub request timed out")
        self.assertEqual(result["logs"], [])

    async def test_historical_review_findings_stay_out_of_user_activity(self):
        message = (
            "Generated output failed quality review: TC-031. "
            "Loading feedback is not asserted. Correction: Check the loading indicator."
        )
        result = await self.failure_activity(message, "provider_invalid_response")
        public = result["tasks"][0]["logs"][-1]["message"]
        self.assertIn("Retry this step", public)
        self.assertNotIn("TC-031", public)
        self.assertNotIn("Correction:", public)
        self.assertEqual(result["tasks"][0]["status"], "needs_attention")

    async def test_invalid_reviewer_response_keeps_its_explanation(self):
        message = (
            "The AI quality review could not be validated. "
            "Retry the review; no passing result was recorded."
        )
        result = await self.failure_activity(message, "provider_invalid_response")
        self.assertEqual(result["tasks"][0]["logs"][-1]["message"], message)

    async def test_raw_validation_error_is_still_hidden(self):
        result = await self.failure_activity(
            "PRIVATE_PROVIDER_RESPONSE", "provider_invalid_response"
        )
        self.assertEqual(
            result["tasks"][0]["logs"][-1]["message"],
            "Build stopped because the AI output could not be validated.",
        )

    async def test_decision_pause_retains_task_and_reason(self):
        result = await self.failure_activity(
            "Choose the approval owner.", event_type="build_decision_required", status="waiting_human"
        )
        self.assertEqual(result["tasks"][0]["status"], "waiting_for_answer")
        self.assertEqual(result["tasks"][0]["logs"][-1]["message"], "Choose the approval owner.")
