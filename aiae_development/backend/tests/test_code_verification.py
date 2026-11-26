"""Generic verification requires executed behavioral test evidence."""

import json
import os
import sys
import tempfile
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
            argv=[sys.executable, "-c", script, "${REPORT}"],
            purpose="Run controlled repository behavior checks",
            kind="test",
            report_format="junit",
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
                result = await execute_check(
                    self.profile(xml), root, root / f"{index}.xml"
                )
                self.assertEqual(result["status"], "failed")
                self.assertEqual(result["exit_code"], 0)
                self.assertIn("report_error", result)
            profile = CodeCheckProfile(
                argv=[sys.executable, "-c", "pass", "${REPORT}"],
                purpose="Execute a missing report check",
                kind="test",
                report_format="junit",
            )
            self.assertEqual(
                (await execute_check(profile, root, root / "missing.xml"))["status"],
                "failed",
            )

    async def test_nonzero_executed_cases_are_recorded(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            result = await execute_check(
                self.profile('<testsuite><testcase name="behavior"/></testsuite>'),
                root,
                root / "results.xml",
            )
            self.assertEqual(result["status"], "passed")
            self.assertEqual(result["test_report"]["tests"], 1)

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
