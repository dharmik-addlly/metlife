"""Generic verification requires executed behavioral test evidence."""

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch
from uuid import uuid4

from core.v1.services.code_change.check_execution import execute_check
from core.v1.services.code_change.verification import freeze_profiles, offered_profiles
from model.api.v1.code_change import CodePlan, CodeRunCreate
from model.api.v1.code_verification import CodeCheckProfile
from utils.v1.errors import BadRequestError, ConflictError


class CodeVerificationTests(IsolatedAsyncioTestCase):
    def profile(self, xml):
        script = (
            "from pathlib import Path; import sys; Path(sys.argv[1]).write_text("
            + repr(xml)
            + ")"
        )
        return CodeCheckProfile(
            argv=["python3", "-c", script, "${REPORT}"],
            purpose="Run controlled repository behavior checks",
            kind="test",
            report_format="junit",
        )

    async def test_missing_sandbox_image_fails_closed(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.dict(os.environ, {"AIAE_CODE_CHECK_IMAGE": ""}),
            self.assertRaisesRegex(ConflictError, "AIAE_CODE_CHECK_IMAGE"),
        ):
            await execute_check(
                self.profile("<testsuite/>"),
                Path(folder),
                Path(folder) / "report.xml",
            )

    async def test_root_worker_cannot_run_code_checks(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.dict(os.environ, {"AIAE_CODE_CHECK_IMAGE": "approved-image"}),
            patch(
                "core.v1.services.code_change.check_execution._inspect",
                return_value="sha256:approved",
            ),
            patch(
                "core.v1.services.code_change.check_execution.os.getuid", return_value=0
            ),
            self.assertRaisesRegex(ConflictError, "unprivileged worker"),
        ):
            await execute_check(
                self.profile("<testsuite/>"),
                Path(folder),
                Path(folder) / "report.xml",
            )

    @unittest.skipUnless(
        os.environ.get("AIAE_RUN_CONTAINER_TESTS") == "1" and shutil.which("docker"),
        "Enable Docker-backed code verification checks",
    )
    async def test_zero_missing_failed_or_skipped_reports_cannot_pass(self):
        reports = [
            "<testsuite/>",
            "<testsuite><testcase><failure/></testcase></testsuite>",
            "<testsuite><testcase><skipped/></testcase></testsuite>",
            "not XML",
        ]
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for index, xml in enumerate(reports):
                with patch.dict(
                    os.environ, {"AIAE_CODE_CHECK_IMAGE": "python:3.14-slim"}
                ):
                    result = await execute_check(
                        self.profile(xml), root, root / f"{index}.xml"
                    )
                self.assertEqual(result["status"], "failed")
                self.assertEqual(result["exit_code"], 0)
                self.assertIn("report_error", result)
            profile = CodeCheckProfile(
                argv=["python3", "-c", "pass", "${REPORT}"],
                purpose="Execute a missing report check",
                kind="test",
                report_format="junit",
            )
            with patch.dict(os.environ, {"AIAE_CODE_CHECK_IMAGE": "python:3.14-slim"}):
                self.assertEqual(
                    (await execute_check(profile, root, root / "missing.xml"))[
                        "status"
                    ],
                    "failed",
                )

    @unittest.skipUnless(
        os.environ.get("AIAE_RUN_CONTAINER_TESTS") == "1" and shutil.which("docker"),
        "Enable Docker-backed code verification checks",
    )
    async def test_nonzero_executed_cases_are_recorded(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with patch.dict(os.environ, {"AIAE_CODE_CHECK_IMAGE": "python:3.14-slim"}):
                result = await execute_check(
                    self.profile('<testsuite><testcase name="behavior"/></testsuite>'),
                    root,
                    root / "results.xml",
                )
            self.assertEqual(result["status"], "passed")
            self.assertEqual(result["test_report"]["tests"], 1)
            self.assertTrue(result["sandbox_image_id"].startswith("sha256:"))

    @unittest.skipUnless(
        os.environ.get("AIAE_RUN_CONTAINER_TESTS") == "1" and shutil.which("docker"),
        "Enable Docker-backed code verification checks",
    )
    async def test_check_cannot_read_host_marker_or_mutate_worktree(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "app.py"
            source.write_text("original\n")
            marker = root / "host-marker"
            marker.write_text("host only\n")
            script = (
                "from pathlib import Path; import socket; "
                f"assert not Path({str(marker)!r}).exists(); "
                "s=socket.socket(); s.settimeout(.2); "
                "try_network=False; "
                "\ntry:\n s.connect(('1.1.1.1', 53)); try_network=True\n"
                "except OSError: pass\n"
                "assert not try_network; "
                "Path('app.py').write_text('sandbox only\\n')"
            )
            profile = CodeCheckProfile(
                argv=["python3", "-c", script],
                purpose="Verify file and network isolation for code checks",
                kind="quality",
            )
            with patch.dict(os.environ, {"AIAE_CODE_CHECK_IMAGE": "python:3.14-slim"}):
                result = await execute_check(profile, root, root / "report.xml")
            self.assertEqual(result["status"], "passed", result)
            self.assertEqual(source.read_text(), "original\n")

    async def test_any_stack_can_use_an_explicitly_provisioned_profile(self):
        profile = CodeCheckProfile(
            argv=["cargo", "nextest", "run", "--profile", "ci", "${REPORT}"],
            purpose="Run provisioned Rust behavior tests",
            kind="test",
            report_format="junit",
        )
        with patch.dict(
            os.environ,
            {
                "AIAE_CODE_CHECK_PROFILES": json.dumps(
                    {"rust-tests": profile.model_dump()}
                )
            },
        ):
            request = CodeRunCreate(
                system_version_id=uuid4(),
                context_package_id=uuid4(),
                repository="repo",
                intent="Implement approved Rust behavior",
                allowed_paths=["src/lib.rs"],
                check_commands=[profile.argv],
            )
            plan = CodePlan(
                summary="Implement the approved behavior",
                steps=["Change behavior"],
                files=["src/lib.rs"],
                verification_profile_ids=["rust-tests"],
            )
            selected = freeze_profiles(
                plan, offered_profiles(request.check_commands), request.check_commands
            )
            self.assertEqual(selected["rust-tests"]["argv"], profile.argv)
            plan.verification_profile_ids = ["invented-command"]
            with self.assertRaises(BadRequestError):
                freeze_profiles(plan, {"rust-tests": profile}, [])

    async def test_quality_only_provisioning_does_not_offer_false_behavioral_coverage(
        self,
    ):
        profile = CodeCheckProfile(
            argv=["git", "diff", "--check"],
            purpose="Check patch whitespace only",
            kind="quality",
        )
        with (
            patch.dict(
                os.environ,
                {
                    "AIAE_CODE_CHECK_PROFILES": json.dumps(
                        {"whitespace": profile.model_dump()}
                    )
                },
            ),
            self.assertRaisesRegex(ConflictError, "test commands"),
        ):
            offered_profiles([])
