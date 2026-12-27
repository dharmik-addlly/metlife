"""Build workflow gates and bounded repair behavior."""

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from pydantic import ValidationError

from config.v1.code_change_config import CodeChangeConfig
from core.v1.services.code_change import build_assessment, build_decision, build_runner
from core.v1.services.code_change.build_workflow import CodeBuildWorkflow
from core.v1.services.code_change.service import CodeChangeService
from model.api.v1.code_change import CodeReviewDecision
from utils.v1.errors import ConflictError


def _state(value: str) -> SimpleNamespace:
    return SimpleNamespace(state=value)


class CodeBuildWorkflowTests(unittest.IsolatedAsyncioTestCase):
    def test_diagnose_concrete_failure_in_repair_turn(self):
        failed = SimpleNamespace(
            sequence=7,
            status="failed",
            exit_code=1,
            details={"stdout": "FAILED test_min - AssertionError"},
        )
        summary = build_assessment._recorded_status("repair_ready", [failed])
        self.assertIn("7", summary)
        self.assertIsNone(build_assessment._recorded_status("review_ready", [failed]))
        for detail in ({}, {"stderr": "error", "output_truncated": True}):
            failed.details = detail
            self.assertIsNone(
                build_assessment._recorded_status("repair_ready", [failed])
            )
        failed.status = "timeout"
        failed.details = {"stderr": "timed out"}
        self.assertIsNone(build_assessment._recorded_status("repair_ready", [failed]))

    def test_patch_attempt_budget_is_operator_bounded(self) -> None:
        self.assertEqual(
            CodeChangeConfig(_env_file=None).AIAE_CODE_MAX_PATCH_ATTEMPTS, 8
        )
        self.assertEqual(
            CodeChangeConfig(
                _env_file=None, AIAE_CODE_MAX_PATCH_ATTEMPTS=20
            ).AIAE_CODE_MAX_PATCH_ATTEMPTS,
            20,
        )
        with self.assertRaises(ValidationError):
            CodeChangeConfig(_env_file=None, AIAE_CODE_MAX_PATCH_ATTEMPTS=21)

    async def test_plan_approval_is_required_before_the_build_sequence(self) -> None:
        with (
            patch.object(
                build_runner,
                "CodeChangeConfig",
                return_value=SimpleNamespace(
                    AIAE_CODE_CHECKS_ENABLED=True, AIAE_CODE_MAX_PATCH_ATTEMPTS=3
                ),
            ),
            patch.object(
                CodeChangeService,
                "read",
                new_callable=AsyncMock,
                return_value=_state("awaiting_plan_approval"),
            ),
            patch.object(CodeChangeService, "edit", new_callable=AsyncMock) as editor,
        ):
            with self.assertRaises(ConflictError):
                await CodeBuildWorkflow.run(
                    object(), object(), uuid4(), uuid4(), object(), uuid4()
                )
            editor.assert_not_awaited()

    async def test_failed_build_repairs_then_hands_candidate_to_review(self) -> None:
        session = SimpleNamespace(
            scalars=AsyncMock(return_value=SimpleNamespace(all=lambda: [object()])),
        )
        with (
            patch.object(
                build_runner,
                "CodeChangeConfig",
                return_value=SimpleNamespace(
                    AIAE_CODE_CHECKS_ENABLED=True, AIAE_CODE_MAX_PATCH_ATTEMPTS=3
                ),
            ),
            patch.object(
                CodeChangeService,
                "read",
                new_callable=AsyncMock,
                return_value=_state("workspace_ready"),
            ),
            patch.object(
                CodeChangeService,
                "edit",
                new_callable=AsyncMock,
                side_effect=[_state("edits_ready"), _state("edits_ready")],
            ) as editor,
            patch.object(
                CodeChangeService,
                "check",
                new_callable=AsyncMock,
                side_effect=[_state("repair_ready"), _state("review_ready")],
            ) as checks,
            patch.object(
                CodeBuildWorkflow, "assess_build", new_callable=AsyncMock
            ) as builder,
            patch.object(
                CodeBuildWorkflow,
                "assess_review",
                new_callable=AsyncMock,
                return_value=_state("awaiting_review_approval"),
            ) as reviewer,
        ):
            result = await CodeBuildWorkflow.run(
                session, object(), uuid4(), uuid4(), object(), uuid4()
            )
        self.assertEqual(result.state, "awaiting_review_approval")
        self.assertEqual(editor.await_count, 2)
        self.assertEqual(checks.await_count, 2)
        self.assertEqual(builder.await_count, 2)
        reviewer.assert_awaited_once()

    async def test_three_failed_patch_attempts_stop_without_a_fourth_edit(self) -> None:
        run = SimpleNamespace(state="repair_ready", event_sequence=0)
        session = SimpleNamespace(
            scalars=AsyncMock(
                return_value=SimpleNamespace(all=lambda: [object(), object(), object()])
            ),
            commit=AsyncMock(),
            refresh=AsyncMock(),
        )
        with (
            patch.object(
                build_runner,
                "CodeChangeConfig",
                return_value=SimpleNamespace(
                    AIAE_CODE_CHECKS_ENABLED=True, AIAE_CODE_MAX_PATCH_ATTEMPTS=3
                ),
            ),
            patch.object(
                CodeChangeService,
                "read",
                new_callable=AsyncMock,
                return_value=_state("workspace_ready"),
            ),
            patch.object(
                CodeChangeService,
                "edit",
                new_callable=AsyncMock,
                return_value=_state("edits_ready"),
            ) as editor,
            patch.object(
                CodeChangeService,
                "check",
                new_callable=AsyncMock,
                return_value=_state("repair_ready"),
            ),
            patch.object(CodeBuildWorkflow, "assess_build", new_callable=AsyncMock),
            patch.object(
                CodeChangeService, "_load", new_callable=AsyncMock, return_value=run
            ),
            patch.object(CodeChangeService, "_event") as event,
            patch.object(
                build_runner, "_response", side_effect=lambda item: _state(item.state)
            ),
        ):
            result = await CodeBuildWorkflow.run(
                session,
                SimpleNamespace(user_id=uuid4()),
                uuid4(),
                uuid4(),
                object(),
                uuid4(),
            )
        self.assertEqual(result.state, "stuck")
        editor.assert_awaited_once()
        self.assertEqual(event.call_args.args[2], "RunStuck")

    async def test_configured_budget_allows_a_fourth_repair_attempt(self) -> None:
        session = SimpleNamespace(
            scalars=AsyncMock(
                side_effect=[
                    SimpleNamespace(all=lambda count=count: [object()] * count)
                    for count in (1, 2, 3)
                ]
            ),
        )
        with (
            patch.object(
                build_runner,
                "CodeChangeConfig",
                return_value=SimpleNamespace(
                    AIAE_CODE_CHECKS_ENABLED=True, AIAE_CODE_MAX_PATCH_ATTEMPTS=4
                ),
            ),
            patch.object(
                CodeChangeService,
                "read",
                new_callable=AsyncMock,
                return_value=_state("workspace_ready"),
            ),
            patch.object(
                CodeChangeService,
                "edit",
                new_callable=AsyncMock,
                return_value=_state("edits_ready"),
            ) as editor,
            patch.object(
                CodeChangeService,
                "check",
                new_callable=AsyncMock,
                side_effect=[
                    _state("repair_ready"),
                    _state("repair_ready"),
                    _state("repair_ready"),
                    _state("review_ready"),
                ],
            ),
            patch.object(CodeBuildWorkflow, "assess_build", new_callable=AsyncMock),
            patch.object(
                CodeBuildWorkflow,
                "assess_review",
                new_callable=AsyncMock,
                return_value=_state("awaiting_review_approval"),
            ),
        ):
            result = await CodeBuildWorkflow.run(
                session, object(), uuid4(), uuid4(), object(), uuid4()
            )
        self.assertEqual(result.state, "awaiting_review_approval")
        self.assertEqual(editor.await_count, 4)

    async def test_review_decision_rejects_a_stale_diff_hash(self) -> None:
        run = SimpleNamespace(state="awaiting_review_approval", id=uuid4())
        reviewed = SimpleNamespace(payload={"diff_sha256": "1" * 64})
        with (
            patch.object(
                CodeChangeService, "_load", new_callable=AsyncMock, return_value=run
            ),
            patch.object(
                build_decision,
                "_latest_event",
                new_callable=AsyncMock,
                return_value=reviewed,
            ),
            self.assertRaises(ConflictError),
        ):
            await CodeBuildWorkflow.decide_review(
                object(),
                SimpleNamespace(is_workspace_admin=True),
                uuid4(),
                run.id,
                CodeReviewDecision(decision="approve", diff_sha256="2" * 64),
                uuid4(),
            )
