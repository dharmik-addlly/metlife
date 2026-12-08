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
    async def test_delivery_retry_failure_belongs_to_the_task(self):
        source = next(
            row.source
            for row in build_evidence().additional
            if row.source.category == "implementation_plan"
        )
        plan = PlanningBundle.model_validate_json(source.content)
        task_id = plan.plan.tasks[0].task_id
        now = datetime.now(UTC)
        run = SimpleNamespace(id=uuid4(), status="failed")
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
                    ("workflow_failed", {"message": "GitHub request timed out"}),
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
        task = result["tasks"][0]
        self.assertEqual(task["status"], "needs_attention")
        self.assertEqual(task["logs"][-1]["message"], "GitHub request timed out")
        self.assertEqual(result["logs"], [])
