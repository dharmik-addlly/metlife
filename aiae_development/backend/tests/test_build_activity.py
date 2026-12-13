"""Delivery-only retries retain task ownership through terminal failure."""

import unittest
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.services.build.activity import (
    project_task_events,
    read_build_task_activity,
)
from core.v1.services.planning.schemas import PlanningBundle
from tests.build_fixture import build_evidence


class BuildActivityTests(unittest.IsolatedAsyncioTestCase):
    async def failure_activity(
        self,
        message,
        error_code=None,
        *,
        event_type="workflow_failed",
        status="failed",
        step=None,
        newer_status=None,
        retry=False,
        executions=(),
    ):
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
                    (
                        event_type,
                        {"message": message, "error_code": error_code, "step": step},
                    ),
                ],
                1,
            )
        ]
        runs = [run]
        if newer_status:
            runs.insert(0, SimpleNamespace(id=uuid4(), status=newer_status))
        if retry:
            events.append(
                SimpleNamespace(
                    run_id=run.id,
                    event_type="build_retry_scheduled",
                    sequence=3,
                    created_at=now,
                    payload={
                        "message": "AIAE is continuing the build.",
                        "error_code": "provider_invalid_response",
                        "step": "build_retry_scheduled",
                    },
                )
            )
        session = SimpleNamespace(
            scalars=AsyncMock(side_effect=[runs, events]),
            execute=AsyncMock(return_value=executions),
        )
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
        self.assertFalse(result["tasks"][0]["logs"][-1]["earlier_attempt"])
        self.assertEqual(
            result["tasks"][0]["logs"][-1]["message"],
            "Build stopped because the AI output could not be validated.",
        )

    async def test_older_failure_is_history_while_new_build_is_running(self):
        result = await self.failure_activity(
            "PRIVATE_PROVIDER_RESPONSE",
            "provider_invalid_response",
            newer_status="running",
        )
        task = result["tasks"][0]
        self.assertEqual(task["status"], "pending")
        log = task["logs"][-1]
        self.assertTrue(log["earlier_attempt"])
        self.assertIn("validation", log["message"])
        self.assertNotIn("Build stopped", log["message"])
        self.assertNotIn("PRIVATE", log["message"])

    async def test_actual_scheduled_retry_replaces_same_run_failure_state(self):
        result = await self.failure_activity(
            "PRIVATE_PROVIDER_RESPONSE",
            "provider_invalid_response",
            status="queued",
            retry=True,
        )
        task = result["tasks"][0]
        self.assertEqual(task["status"], "pending")
        self.assertTrue(task["logs"][-1]["earlier_attempt"])
        self.assertTrue(
            any(
                "continuing the build" in row["message"] and not row["earlier_attempt"]
                for row in result["logs"]
            )
        )

    def test_unattributed_parallel_failure_is_preserved_at_build_level(self):
        run = SimpleNamespace(id=uuid4(), status="failed")
        tasks = {
            key: {"status": "not_started", "logs": []}
            for key in ("TASK-001", "TASK-002", "TASK-003")
        }
        now = datetime.now(UTC)
        activity = [
            SimpleNamespace(
                run_id=run.id,
                sequence=sequence,
                created_at=now,
                event_type=kind,
                payload={"message": "Build activity", "step": step, "task_id": task},
            )
            for sequence, (kind, step, task) in enumerate(
                [
                    ("workflow_progress", "task_implementation", "TASK-001"),
                    ("workflow_progress", "task_completed", "TASK-001"),
                    ("workflow_progress", "task_implementation", "TASK-002"),
                    ("workflow_progress", "task_implementation", "TASK-003"),
                    ("workflow_failed", None, None),
                ],
                1,
            )
        ]
        logs = project_task_events(tasks, [run], activity)
        self.assertEqual(tasks["TASK-001"]["status"], "completed")
        self.assertEqual([log["sequence"] for log in logs], [5])
        self.assertFalse(logs[0]["earlier_attempt"])
        for task_id in ("TASK-002", "TASK-003"):
            self.assertEqual(len(tasks[task_id]["logs"]), 1)
            self.assertEqual(tasks[task_id]["status"], "stopped")

    def test_revision_scope_marks_selected_tasks_and_preserves_other_deliveries(self):
        tasks = {
            task_id: {"status": "completed", "logs": []}
            for task_id in ("TASK-001", "TASK-002", "TASK-003")
        }
        run = SimpleNamespace(id=uuid4(), status="running")
        outputs = [
            {
                "step": "task_revision_scope",
                "message": "Selected tasks for revision",
                "revision_task_ids": ["TASK-001", "TASK-002"],
            },
            {
                "step": "task_implementation",
                "message": "Revising the first task",
                "task_id": "TASK-001",
            },
        ]
        events = [
            SimpleNamespace(
                run_id=run.id,
                sequence=index,
                created_at=datetime.now(UTC),
                event_type="workflow_progress",
                payload=payload,
            )
            for index, payload in enumerate(outputs, 1)
        ]
        logs = project_task_events(tasks, [run], events)
        self.assertEqual(
            [t["status"] for t in tasks.values()],
            ["in_progress", "pending", "completed"],
        )
        self.assertEqual([row["sequence"] for row in logs], [1])

    async def test_later_saved_revision_keeps_original_merge_receipt(self):
        previous, current = uuid4(), uuid4()
        result = await self.failure_activity(
            "Running new checks",
            event_type="workflow_progress",
            status="running",
            executions=[("TASK-001", previous, True), ("TASK-001", current, False)],
        )
        task = result["tasks"][0]
        self.assertEqual(task["status"], "in_progress")
        self.assertEqual(task["artifact_id"], current)
        self.assertEqual(task["last_merged_artifact_id"], previous)

    async def test_decision_pause_retains_task_and_reason(self):
        result = await self.failure_activity(
            "Choose the approval owner.",
            event_type="build_decision_required",
            status="waiting_human",
        )
        self.assertEqual(result["tasks"][0]["status"], "waiting_for_answer")
        self.assertEqual(
            result["tasks"][0]["logs"][-1]["message"], "Choose the approval owner."
        )
