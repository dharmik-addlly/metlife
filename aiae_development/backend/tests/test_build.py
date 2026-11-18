"""Validate Build provenance, paths, real failure handling and source export."""

import unittest
from dataclasses import replace
from uuid import uuid4

from pydantic import ValidationError

from core.v1.services.build.schemas import (
    BuildCheck,
    BuildProject,
    ProjectFile,
    VerificationSuite,
)
from core.v1.services.build.validation import (
    source_contract,
    validate_files,
    validate_project,
    validate_suite,
)
from tests.build_fixture import build_evidence
from utils.v1.errors import ConflictError


def project(status=200):
    return BuildProject(
        title="Example",
        runtime_id="python-stdlib",
        files=[
            dict(
                path="app.py",
                content=(
                    '"""Serve a minimal test endpoint."""\n'
                    f"def application(env: dict, start: object) -> list[bytes]:\n"
                    ' """Return the requested fixture status."""\n'
                    f" start('{status} OK', [])\n"
                    " return [b'ok']\n"
                ),
            ),
            dict(
                path="tests/test_smoke.py",
                content=(
                    "import unittest\nimport app\nclass Smoke(unittest.TestCase):\n"
                    " def test_endpoint(self):\n  status=[]\n"
                    "  list(app.application({},lambda s,h:status.append(s)))\n"
                    "  self.assertEqual(status[0],'200 OK')\n"
                ),
            ),
            dict(
                path="README.md",
                content=(
                    "Python 3.14\npython -m venv .venv\n"
                    ".venv/bin/python -m pip install --no-index -r requirements.txt\n"
                    ".venv/bin/python -m unittest discover -s tests -v\n"
                    ".venv/bin/python app.py\nAIAE_DATA_DIR: writable data directory\n"
                ),
            ),
            dict(path="requirements.txt", content="# Python standard library only\n"),
        ],
        tasks=[
            dict(
                task_id="TASK-001",
                requirement_ids=["REQ-001"],
                paths=["app.py"],
                explanation="Public route",
            )
        ],
        limitations=[],
    )


def verification(content=None):
    return VerificationSuite(
        contract="GET / succeeds",
        files=[
            dict(
                path="test_http.py",
                content=content
                or (
                    "import unittest\nimport app\nclass "
                    "Acceptance(unittest.TestCase):\n def test_home(self):\n  "
                    "status=[]\n  list(app.application({},lambda "
                    "s,h:status.append(s)))\n  "
                    "self.assertEqual(status[0],'200 OK')\n"
                ),
            )
        ],
        cases=[
            dict(test_id="TC-001", requirement_ids=["REQ-001"], test_name="test_home")
        ],
    )


class BuildContractTests(unittest.TestCase):
    def test_paths_reject_traversal_secrets_and_collisions(self):
        for path in [
            "../x.py",
            "/tmp/x.py",
            ".env",
            "a/../b.py",
            "a//b.py",
            r"a\b.py",
            "verification/x.py",
        ]:
            with self.subTest(path=path), self.assertRaises(ValidationError):
                ProjectFile(path=path, content="x")
        for names in [("app.py", "APP.py"), ("app.py", "app.py/other.py")]:
            with self.assertRaises(ValueError):
                validate_files([ProjectFile(path=p, content="x") for p in names])

    def test_changed_manifest_and_blocked_tasks_are_rejected(self):
        evidence = build_evidence()
        plan, _ = source_contract(evidence)
        validate_project(project(), plan)
        changed = list(evidence.additional)
        changed[0] = replace(changed[0], object_id=uuid4())
        with self.assertRaises(ConflictError):
            source_contract(replace(evidence, additional=tuple(changed)))
        plan.plan.tasks[0].readiness = "blocked"
        row = next(
            r for r in evidence.additional if r.source.category == "implementation_plan"
        )
        changed = tuple(
            replace(r, source=replace(row.source, content=plan.model_dump_json()))
            if r is row
            else r
            for r in evidence.additional
        )
        with self.assertRaisesRegex(ConflictError, "blockers"):
            source_contract(replace(evidence, additional=changed))

    def test_missing_task_and_assertion_free_verification_fail(self):
        plan, _ = source_contract(build_evidence())
        wrong = project()
        wrong.tasks[0].task_id = "TASK-999"
        with self.assertRaises(ValueError):
            validate_project(wrong, plan)
        no_assert = verification(
            "import unittest\nclass T(unittest.TestCase):\n def "
            "test_home(self):\n  pass\n"
        )
        with self.assertRaises(ValueError):
            validate_suite(no_assert, {"TC-001"}, {"REQ-001"})

    def test_zero_tests_skips_and_timeout_cannot_pass(self):
        data = dict(
            runtime_id="python-stdlib",
            attempt=0,
            project_sha256="a" * 64,
            verification_sha256="b" * 64,
            image_id="sha256:x",
            exit_code=0,
            timed_out=False,
            tests_run=1,
            failures=0,
            errors=0,
            skipped=0,
            log="",
            latency_ms=1,
        )
        self.assertTrue(BuildCheck(**data).passed)
        for values in [
            dict(tests_run=0),
            dict(skipped=1),
            dict(timed_out=True),
            dict(exit_code=1),
        ]:
            self.assertFalse(BuildCheck(**(data | values)).passed)


class BuildAuthorizationTests(unittest.IsolatedAsyncioTestCase):
    async def test_read_access_alone_cannot_start_build_execution(self):
        from types import SimpleNamespace
        from unittest.mock import AsyncMock

        from core.v1.services.build import BuildGenerationService
        from utils.v1.errors import AuthorizationError

        session = SimpleNamespace(scalar=AsyncMock(return_value=None))
        principal = SimpleNamespace(is_workspace_admin=False, user_id=uuid4())
        with self.assertRaises(AuthorizationError):
            await BuildGenerationService.require_builder(session, principal, uuid4())
        principal.is_workspace_admin = True
        await BuildGenerationService.require_builder(session, principal, uuid4())
        self.assertEqual(session.scalar.await_count, 1)
