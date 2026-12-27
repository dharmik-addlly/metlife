"""Ensure no fake review proceeds without real section permissions and current IDs."""

import base64
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

from sqlalchemy import event
from sqlalchemy.orm import with_loader_criteria

from core.v1.services.agents.jobs import AgentRunService
from core.v1.services.conversation.scope_service import ConversationScopeService
from model.api.v1.context import StartContextAction
from model.database.v1 import AgentRun, System
from scripts.benchmark_fresh_upload import prepare_fixture_reviewers
from scripts.lifecycle_probe import advance, restore_failed_fixture, retry_failed_stage
from tests.requirements_lifecycle_fixture import RequirementsLifecycleCase
from utils.v1.enum import ReviewGate
from utils.v1.errors import AuthorizationError
from utils.v1.review_gates import REVIEW_GATE_ROLES
from utils.v1.section_access import require_section_editor


class BenchmarkFixtureTests(RequirementsLifecycleCase):
    async def test_model_question_draft_requires_answers_before_approval(self):
        artifact = uuid4()
        session = SimpleNamespace(scalar=AsyncMock(side_effect=[uuid4(), None]))
        run = SimpleNamespace(
            status="waiting_human", system_id=self.system.id, conversation_id=uuid4()
        )
        rows = [
            SimpleNamespace(
                event_type="waiting_for_data_model_approval",
                payload={"data_design_artifact_id": str(artifact)},
            )
        ]
        report = {"events": []}
        self.assertIsNone(await advance(None, run, rows, session, None, report))
        self.assertIn("pending_review", report)
        decision = await advance(None, run, rows, session, None, {"events": []})
        self.assertEqual(decision.artifact_id, artifact)
        self.assertEqual(decision.decision, "approve")

    async def test_synthetic_roles_cover_test_and_final_approval_gates(self):
        scope = await ConversationScopeService.load_visible(
            self.session, self.principal, self.system.id
        )
        with self.assertRaises(AuthorizationError):
            require_section_editor(scope, self.principal, ReviewGate.TEST_CASES)
        for _ in range(2):
            await prepare_fixture_reviewers(self)
            scope = await ConversationScopeService.load_visible(
                self.session, self.principal, self.system.id
            )
            for gate in REVIEW_GATE_ROLES:
                require_section_editor(scope, self.principal, gate)

    async def test_checkpoint_revalidates_document_job_and_actor(self):
        # The benchmark runs in a single-project database. Limit this rollback
        # fixture to its own project when the development database is shared.
        system_id = self.system.id

        @event.listens_for(self.session.sync_session, "do_orm_execute")
        def isolate_fixture(execution):
            if execution.is_select:
                execution.statement = execution.statement.options(
                    with_loader_criteria(System, System.id == system_id),
                    with_loader_criteria(AgentRun, AgentRun.system_id == system_id),
                )

        job = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            StartContextAction(action="start_context"),
            uuid4(),
        )
        row = await self.session.get(AgentRun, job.id)
        row.current_stage = "context"
        row.status = "failed"
        row.error_code = "provider_invalid_response"
        row.conversation_id = self.conversation.id
        await self.session.commit()
        state = dict(
            system=str(self.system.id),
            user=str(self.principal.user_id),
            run=str(job.id),
            build=None,
            objects={"sample": base64.b64encode(b"example").decode()},
        )
        with TemporaryDirectory() as folder:
            path = Path(folder) / "snapshot.json"
            for field in ("user", "system", "run"):
                path.write_text(json.dumps(state | {field: str(uuid4())}))
                with self.assertRaises(ValueError):
                    await restore_failed_fixture(self, path, b"example", set())
            path.write_text(json.dumps(state))
            with self.assertRaises(ValueError):
                await restore_failed_fixture(self, path, b"different", set())
            action, build = await restore_failed_fixture(self, path, b"example", set())
            self.assertEqual(action.conversation_id, self.conversation.id)
            self.assertIsNone(build)
            row.status = "queued"
            row.error_code = None
            row.current_step = "stage_retry_scheduled"
            await self.session.flush()
            queued, _ = await restore_failed_fixture(self, path, b"example", set())
            self.assertEqual(queued.action, "start_context")
            row.current_step = "unrelated"
            await self.session.flush()
            with self.assertRaises(ValueError):
                await restore_failed_fixture(self, path, b"example", set())

    def test_single_scoped_recovery_only_on_failed_provider_calls(self):
        run = SimpleNamespace(
            status="failed",
            error_code="provider_invalid_response",
            current_stage="prototype",
            conversation_id=uuid4(),
        )
        attempted = set()
        self.assertEqual(
            retry_failed_stage(run, attempted).conversation_id, run.conversation_id
        )
        self.assertIsNone(retry_failed_stage(run, attempted))
        for status, code in [
            ("failed", "section_read_only"),
            ("waiting_human", "provider_invalid_response"),
            ("cancelled", "provider_invalid_response"),
        ]:
            run.status = status
            run.error_code = code
            self.assertIsNone(retry_failed_stage(run, set()))

    async def test_test_approval_targets_only_the_generated_baseline(self):
        run = SimpleNamespace(
            status="waiting_human", system_id=self.system.id, conversation_id=uuid4()
        )
        ready = SimpleNamespace(event_type="waiting_for_test_case_approval", payload={})
        result = SimpleNamespace(event_type="test_cases_completed", payload={})
        expected = uuid4()
        pending = {"events": [ready.event_type]}
        held = SimpleNamespace(
            event_type="test_cases_completed",
            payload={"test_case_baseline_artifact_id": str(expected)},
        )
        self.assertIsNone(
            await advance(
                SimpleNamespace(action="start_test_cases"),
                run,
                [held, ready],
                SimpleNamespace(scalar=AsyncMock(return_value="Pending decisions")),
                self.storage,
                pending,
            )
        )
        self.assertEqual(pending["pending_review"], "Pending decisions")
        for available in (False, True):
            if available:
                result.payload["test_case_baseline_artifact_id"] = str(expected)
            action = await advance(
                SimpleNamespace(action="start_test_cases"),
                run,
                [result, ready],
                self.session,
                self.storage,
                {"events": [ready.event_type]},
            )
            if available:
                self.assertEqual(action.action, "decide_test_cases")
                self.assertEqual(action.artifact_id, expected)
            else:
                self.assertIsNone(action)
