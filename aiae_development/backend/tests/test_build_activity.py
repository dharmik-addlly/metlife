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
    def test_partial_generation_keeps_latest_count_per_task_and_tool_milestones(self):
        run = SimpleNamespace(id=uuid4(), status="running")
        rows = {key: {"status": "pending", "logs": []} for key in ("one", "two")}
        events = [
            SimpleNamespace(
                run_id=run.id,
                event_type="workflow_progress",
                sequence=i,
                created_at=datetime.now(UTC),
                payload={"step": step, "task_id": task, "message": str(i)},
            )
            for i, (task, step) in enumerate(
                [
                    ("one", "coding_output"),
                    ("two", "coding_output"),
                    ("one", "coding_output"),
                    ("one", "coding_tools"),
                    ("one", "coding_output"),
                ],
                1,
            )
        ]
        project_task_events(rows, [run], events)
        self.assertEqual([e["sequence"] for e in rows["one"]["logs"]], [3, 4, 5])
        self.assertEqual([e["sequence"] for e in rows["two"]["logs"]], [2])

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
        requirements=None,
    ):
        source = next(
            row.source
            for row in build_evidence(requirements=requirements).additional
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

    async def test_cancelled_build_returns_only_project_tasks_and_logs(self):
        result = await self.failure_activity(
            "Build cancelled", event_type="agent_run_cancelled", status="cancelled"
        )
        self.assertEqual(set(result), {"tasks", "logs"})
        self.assertEqual(result["tasks"][0]["status"], "stopped")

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
        self.assertEqual(public, "Build is paused for technical review.")
        self.assertNotIn("TC-031", public)
        self.assertNotIn("Correction:", public)
        self.assertEqual(result["tasks"][0]["status"], "needs_attention")

    async def test_reviewer_retry_instruction_is_not_a_business_task(self):
        message = (
            "The AI quality review could not be validated. "
            "Retry the review; no passing result was recorded."
        )
        result = await self.failure_activity(message, "provider_invalid_response")
        self.assertEqual(
            result["tasks"][0]["logs"][-1]["message"],
            "Build is paused for technical review.",
        )

    async def test_raw_validation_error_is_still_hidden(self):
        result = await self.failure_activity(
            "PRIVATE_PROVIDER_RESPONSE", "provider_invalid_response"
        )
        self.assertFalse(result["tasks"][0]["logs"][-1]["earlier_attempt"])
        self.assertEqual(
            result["tasks"][0]["logs"][-1]["message"],
            "Build is paused for technical review.",
        )

    async def test_old_saved_checks_route_becomes_scoped_evidence_after_retry(self):
        artifact = uuid4()
        raw = (
            "TASK-001 did not pass its checks or review. "
            f"Inspect /build-tasks/{artifact}"
        )
        for newer_status in (None, "queued"):
            result = await self.failure_activity(
                raw, "build_checks_failed", newer_status=newer_status
            )
            task = result["tasks"][0]
            log = task["logs"][-1]
            self.assertEqual(log["artifact_id"], str(artifact))
            self.assertNotIn("/build-tasks/", log["message"])
            self.assertEqual(log["earlier_attempt"], newer_status is not None)
            self.assertEqual(
                task["status"], "pending" if newer_status else "needs_attention"
            )
            self.assertIn(
                "in this attempt" if newer_status else "paused for technical review",
                log["message"],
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

    def test_task_requests_show_review_and_repair_without_changing_task_status(self):
        run = SimpleNamespace(id=uuid4(), status="running")
        tasks = {
            key: {"status": "not_started", "logs": []}
            for key in ("TASK-001", "TASK-002")
        }
        events = []

        def add(kind, step, **payload):
            events.append(
                SimpleNamespace(
                    run_id=run.id,
                    sequence=len(events) + 1,
                    created_at=datetime.now(UTC),
                    event_type=kind,
                    payload={"step": step, "message": "private", **payload},
                )
            )

        add("workflow_progress", "task_implementation", task_id="TASK-001")
        add("agent_run_recovered", "build_resumed")
        add("workflow_progress", "task_implementation", task_id="TASK-001")
        for step, status, recovery in (
            ("VerificationContract", "running", False),
            ("ArtifactQualityReview", "running", False),
            ("ArtifactQualityReview", "completed", False),
            ("VerificationContract", "running", True),
            ("VerificationSuite", "running", False),
            ("VerificationSuite", "running", False),
        ):
            add(
                "workflow_observation",
                step,
                status=status,
                observation={"build_task": "TASK-001", "recovery": recovery},
            )
        add("workflow_progress", "task_completed", task_id="TASK-001")
        add("workflow_observation", "CodingTurn", status="failed", observation={})
        add(
            "workflow_observation",
            "CodingTurn",
            status="running",
            observation={"build_task": "TASK-002"},
        )
        self.assertEqual(project_task_events(tasks, [run], events), [])
        first = tasks["TASK-001"]
        self.assertTrue(first["logs"][0]["earlier_attempt"])
        self.assertEqual(
            [log["message"] for log in first["logs"][1:-1]],
            [
                "Build resumed after a worker interruption",
                "private",
                "Preparing the acceptance test plan",
                "Reviewing acceptance tests",
                "Acceptance test review finished",
                "Revising the acceptance test plan",
                "Writing acceptance tests",
            ],
        )
        self.assertEqual(first["status"], "completed")
        self.assertEqual(tasks["TASK-002"]["status"], "not_started")
        self.assertEqual(
            tasks["TASK-002"]["logs"][0]["message"], "Preparing the next code change"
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

    def test_narrower_revision_retires_earlier_task_activity_on_the_same_command(self):
        tasks = {
            f"TASK-{i:03}": {
                "status": "not_started",
                "implementation_completed": True,
                "logs": [],
            }
            for i in range(2, 14)
        }
        selected = ["TASK-002", "TASK-004", "TASK-005", "TASK-007", "TASK-013"]
        run = SimpleNamespace(id=uuid4(), status="running")
        payloads = [
            {"step": "task_revision_scope", "revision_task_ids": list(tasks)},
            {"step": "task_completed", "task_id": "TASK-004"},
            {"step": "task_implementation", "task_id": "TASK-003"},
            {"step": "task_revision_scope", "revision_task_ids": selected},
            {"step": "task_implementation", "task_id": "TASK-002"},
            {"step": "task_delivery", "task_id": "TASK-003"},
            {"step": "checking"},
        ]
        events = [
            SimpleNamespace(
                run_id=run.id,
                sequence=i,
                created_at=datetime.now(UTC),
                event_type="workflow_progress",
                payload={**payload, "message": "Activity"},
            )
            for i, payload in enumerate(payloads, 1)
        ]
        project_task_events(tasks, [run], events)
        self.assertEqual(
            sum(task["implementation_completed"] for task in tasks.values()), 12
        )
        self.assertEqual(
            [k for k, v in tasks.items() if v["revision_selected"]], selected
        )
        self.assertTrue(
            all(
                v["status"] == "completed"
                for v in tasks.values()
                if not v["revision_selected"]
            )
        )
        self.assertEqual(tasks["TASK-002"]["status"], "in_progress")
        self.assertEqual(tasks["TASK-004"]["status"], "pending")
        self.assertTrue(all(v["earlier_attempt"] for v in tasks["TASK-003"]["logs"]))
        self.assertEqual(tasks["TASK-002"]["logs"][-1]["sequence"], 7)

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

    async def test_latest_snapshot_uses_completion_order_across_plan_tasks(self):
        earlier, latest = uuid4(), uuid4()
        result = await self.failure_activity(
            "Revising the first task",
            event_type="workflow_progress",
            status="running",
            requirements={"REQ-001": "Save a task.", "REQ-002": "List tasks."},
            executions=[("TASK-002", earlier, True), ("TASK-001", latest, False)],
        )
        self.assertEqual(result["tasks"][-1]["artifact_id"], earlier)
        self.assertEqual(result["latest_snapshot_id"], latest)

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
