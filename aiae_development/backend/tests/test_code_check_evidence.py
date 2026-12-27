"""Command evidence stays authoritative while events carry small references."""

import asyncio
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from core.v1.services.code_change import service_check
from core.v1.services.code_change.check_evidence import check_payload
from core.v1.services.code_change.service import CodeChangeService
from model.api.v1.code_verification import CodeCheckProfile
from model.database.v1 import CodeCheckResult, CodeRunEvent


class CodeCheckEvidenceTests(unittest.IsolatedAsyncioTestCase):
    def test_payload_uses_result_status_and_preserves_argument_boundaries(self) -> None:
        result = CodeCheckResult(
            command_text="python 'a file.py'",
            status="failed",
            exit_code=1,
            details={
                "argv": ["python", "a file.py"],
                "stdout": "bounded output",
                "status": "passed",
                "exit_code": 0,
            },
        )
        payload = check_payload(result)
        self.assertEqual(payload["argv"], ["python", "a file.py"])
        self.assertEqual(payload["stdout"], "bounded output")
        self.assertEqual(payload["status"], "failed")
        self.assertEqual(payload["exit_code"], 1)

    async def exercise_checks(self, *, overlap=False, changed=False):
        result = {
            "status": "passed",
            "exit_code": 0,
            "argv": ["test-runner", "report.xml"],
            "stdout": "x" * 6000,
            "stderr": "",
            "output_truncated": True,
            "kind": "test",
            "test_report": {
                "tests": 1,
                "failures": 0,
                "errors": 0,
                "skipped": 0,
            },
        }
        ready = asyncio.Event()
        calls = []

        async def execute(profile, worktree, report):
            calls.append(report)
            if overlap:
                if len(calls) == 2:
                    ready.set()
                await asyncio.wait_for(ready.wait(), 2)
            return dict(result)

        run = SimpleNamespace(
            id=uuid4(),
            state="edits_ready",
            state_version=0,
            event_sequence=4,
            repo_path="repo",
            worktree_path="worktree",
            allowed_paths=["app.py"],
            check_commands=[["python", "-m", "unittest"]],
            system_version_id=uuid4(),
            context_package_id=uuid4(),
        )
        session = SimpleNamespace(add=Mock(), commit=AsyncMock(), refresh=AsyncMock())
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        profile = CodeCheckProfile(
            argv=["test-runner", "${REPORT}"],
            purpose="Run the project's behavioral tests",
            kind="test",
            report_format="junit",
        )
        with (
            patch.object(service_check.agent_run_config, "AIAE_BUILD_CHECK_SLOTS", 2),
            patch.object(
                service_check,
                "CodeChangeConfig",
                return_value=SimpleNamespace(AIAE_CODE_CHECKS_ENABLED=True),
            ),
            patch.object(CodeChangeService, "_load", AsyncMock(return_value=run)),
            patch.object(CodeChangeService, "_require_operator", AsyncMock()),
            patch.object(CodeChangeService, "_approved_package", AsyncMock()),
            patch.object(
                CodeChangeService,
                "_repository",
                AsyncMock(
                    return_value=SimpleNamespace(
                        worktree=lambda *_: Path(folder.name),
                        workspace_root=Path(folder.name),
                    )
                ),
            ),
            patch.object(
                service_check.LocalRepository,
                "diff",
                AsyncMock(
                    side_effect=[
                        (["app.py"], "diff"),
                        (["app.py"], "changed" if changed else "diff"),
                    ]
                ),
            ),
            patch.object(
                service_check,
                "approved_profiles",
                AsyncMock(return_value=[profile, profile] if overlap else [profile]),
            ),
            patch.object(service_check, "require_edit_authority", AsyncMock()),
            patch.object(service_check, "execute_check", side_effect=execute),
            patch.object(service_check, "_response", side_effect=lambda value: value),
        ):
            await CodeChangeService.check(
                session, SimpleNamespace(user_id=uuid4()), uuid4(), run.id, uuid4()
            )
        records = [call.args[0] for call in session.add.call_args_list]
        check = next(row for row in records if isinstance(row, CodeCheckResult))
        event = next(
            row
            for row in records
            if isinstance(row, CodeRunEvent) and row.event_type == "CheckFinished"
        )
        self.assertEqual(check.sequence, event.sequence)
        self.assertEqual(check_payload(check)["argv"], ["test-runner", "report.xml"])
        self.assertEqual(len(check.details["stdout"]), 6000)
        self.assertTrue(check.details["output_truncated"])
        self.assertEqual(
            event.payload, {"check_result_id": str(check.id), "status": "passed"}
        )
        self.assertEqual(run.state, "blocked" if changed else "review_ready")
        if overlap:
            self.assertEqual(len(set(calls)), 2)
            self.assertEqual(
                [r.sequence for r in records if isinstance(r, CodeCheckResult)], [5, 6]
            )

    async def test_check_saves_output_once_and_emits_a_result_reference(self):
        await self.exercise_checks()

    async def test_parallel_checks_keep_order_and_unique_reports(self):
        await self.exercise_checks(overlap=True)

    async def test_changed_candidate_invalidates_check_result(self):
        await self.exercise_checks(changed=True)


if __name__ == "__main__":
    unittest.main()
