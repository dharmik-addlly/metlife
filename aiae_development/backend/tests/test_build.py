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
from core.v1.services.build.task_scope import complex_implementation
from core.v1.services.build.validation import (
    deferred_acceptance_cases,
    open_build_decisions,
    source_contract,
    validate_files,
    validate_project,
    validate_suite,
)
from core.v1.services.planning.schemas import TestPrerequisite
from core.v1.services.planning.test_dependencies import repair_test_placement
from model.api.v1.code_change import BuildOutcomeCheck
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


def reviewed_outcome():
    """Provide source-bound evidence for the fixture's single approved outcome."""
    return BuildOutcomeCheck(
        outcome_id="TASK-001-OUT-001",
        status="supported",
        path="app.py",
        quote=next(
            line for line in project().files[0].content.splitlines() if "start(" in line
        ),
        rationale="The public entrypoint sends the success response.",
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
    def test_complexity_is_based_on_the_active_implementation_scope(self):
        plan, _ = source_contract(build_evidence())
        task = plan.plan.tasks[0]
        self.assertFalse(complex_implementation([task]))
        self.assertFalse(
            complex_implementation(
                [task.model_copy(update={"depends_on": ["TASK-000"]})]
            )
        )
        for changes in (
            {"requirement_ids": ["REQ-001", "REQ-002"]},
            {"depends_on": ["TASK-001", "TASK-002"]},
            {"shared_writes": ["api/contract.py"]},
            {"data_references": ["ENT-001"]},
        ):
            with self.subTest(changes=changes):
                self.assertTrue(
                    complex_implementation([task.model_copy(update=changes)])
                )
        self.assertTrue(
            complex_implementation(
                [task, task.model_copy(update={"task_id": "TASK-002"})]
            )
        )

    def test_missing_requirement_link_is_reported_before_generation(self):
        evidence = build_evidence(cases={"TC-001": "Check the home page."})
        with self.assertRaisesRegex(ConflictError, "TC-001"):
            source_contract(evidence)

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

    def test_duplicate_file_feedback_identifies_conflicting_path(self):
        with self.assertRaisesRegex(
            ValueError, "Duplicate file paths.*readme.md"
        ) as raised:
            validate_files(
                [
                    ProjectFile(path="README.md", content="First version"),
                    ProjectFile(path="readme.md", content="Conflicting version"),
                ]
            )
        self.assertIn("exactly one complete file per path", str(raised.exception))
        self.assertNotIn("First version", str(raised.exception))

    def test_changed_manifest_and_blocked_tasks_are_rejected(self):
        evidence = build_evidence()
        plan, _ = source_contract(evidence)
        validate_project(project(), plan)
        changed = list(evidence.additional)
        changed[0] = replace(changed[0], object_id=uuid4())
        with self.assertRaises(ConflictError):
            source_contract(replace(evidence, additional=tuple(changed)))
        task = plan.plan.tasks[0]
        task.test_ids = []
        repair_test_placement(plan.plan, [])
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
            source_contract(
                replace(evidence, additional=changed), set(task.open_decisions)
            )

    def test_task_runner_defers_only_the_plan_blockers_owned_by_the_selected_task(self):
        evidence = build_evidence(
            requirements={"REQ-001": "Approve a lead", "REQ-002": "Export the report"},
            cases={
                "TC-001": "REQ-001: Approval succeeds",
                "TC-002": "REQ-002: Export succeeds",
            },
        )
        plan, _ = source_contract(evidence)
        first, blocked = plan.plan.tasks
        blocked.readiness = "blocked"
        blocked.blockers = ["Owner must resolve the export policy"]
        row = evidence.additional[-1]
        revised = replace(
            evidence,
            additional=(
                *evidence.additional[:-1],
                replace(
                    row, source=replace(row.source, content=plan.model_dump_json())
                ),
            ),
        )
        for selected in (set(), {first.task_id}):
            _, tests = source_contract(revised, active_task_ids=selected)
            self.assertEqual(tests, {"TC-001", "TC-002"})
        for selected in (None, {blocked.task_id}):
            with self.assertRaisesRegex(ConflictError, "blockers"):
                source_contract(revised, active_task_ids=selected)

    def test_session_clock_repair_must_preserve_jwt_validation(self):
        plan, _ = source_contract(build_evidence())
        candidate = project()
        auth = ProjectFile(path="auth.py", content="import jwt")
        candidate.files.append(auth)
        for imports, decoder in (
            ("import jwt", "jwt.decode"),
            ("import jwt as tokens", "tokens.decode"),
            ("from jwt import decode as read", "read"),
        ):
            for key in ("verify_iat", "verify_exp", "verify_nbf", "verify_signature"):
                auth.content = (
                    f'{imports}\n{decoder}(token, options={{"{key}": False}})'
                )
                with self.assertRaisesRegex(ValueError, f"auth.py:2: Keep JWT {key}"):
                    validate_project(candidate, plan)
                auth.content = auth.content.replace("False", "True")
                validate_project(candidate, plan)
        auth.content = 'other.decode(data, options={"verify_iat": False})'
        validate_project(candidate, plan)

    def test_source_signing_defaults_are_rejected_without_echoing_values(self):
        plan, _ = source_contract(build_evidence())
        candidate = project()
        settings = ProjectFile(path="settings.py", content="import os\n")
        candidate.files.append(settings)
        for expression in (
            'os.environ.get("OPERATOR_JWT_SECRET") or os.getenv("JWT_SECRET") '
            'or "fixture-value"',
            'os.getenv("JWT_SECRET", "fixture-value")',
            'os.environ.get("SESSION_SECRET", default="fixture-value")',
        ):
            with self.subTest(expression=expression):
                settings.content = f"import os\nsigning_key = {expression}\n"
                with self.assertRaisesRegex(
                    ValueError, "settings.py:2.*fallback"
                ) as exc:
                    validate_project(candidate, plan)
                self.assertNotIn("fixture-value", str(exc.exception))

        settings.content = (
            'import os\nsigning_key = os.environ["JWT_SECRET"]\n'
            'host = os.getenv("APP_HOST", "localhost")\n'
        )
        candidate.files.append(
            ProjectFile(
                path="tests/fixtures.py",
                content='import os\nsigning_key = os.getenv("JWT_SECRET", "test")\n',
            )
        )
        validate_project(candidate, plan)

    def test_provider_model_configuration_requires_an_explicit_deployment_value(self):
        plan, _ = source_contract(build_evidence())
        candidate = project()
        adapter = ProjectFile(path="vertex_ai_adapter.py", content="import os")
        candidate.files.append(adapter)
        for expression in (
            'os.environ.get("VERTEX_MODEL", "gemini-1.5-flash")',
            'os.getenv("GEMINI_MODEL") or "gemini-1.5-flash"',
        ):
            with self.subTest(expression=expression):
                adapter.content = f"import os\nmodel = {expression}"
                with self.assertRaisesRegex(
                    ValueError, "vertex_ai_adapter.py:2.*model"
                ):
                    validate_project(candidate, plan)
        adapter.content = (
            'import os\nmodel = os.environ["VERTEX_MODEL"]\n'
            'car = os.getenv("CAR_MODEL", "sedan")'
        )
        validate_project(candidate, plan)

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

    def test_missing_task_feedback_names_only_the_mapping_to_add(self):
        plan, _ = source_contract(build_evidence())
        new_task = plan.plan.tasks[0].model_copy(
            update={"task_id": "TASK-002", "requirement_ids": ["REQ-002"]}
        )
        plan.plan.tasks.append(new_task)
        with self.assertRaises(ValueError) as error:
            validate_project(project(), plan)
        self.assertIn("TASK-002", str(error.exception))
        self.assertIn("REQ-002", str(error.exception))
        self.assertNotIn("TASK-001", str(error.exception))

    def test_answering_unmapped_test_note_cannot_unlock_build(self):
        evidence = build_evidence(
            cases={
                "TC-001": "REQ-001: GET / succeeds with status 200.",
                "TC-002": "REQ-001: Send an unapproved notification.",
            }
        )
        plan, _ = source_contract(evidence)
        plan.test_dependencies = [
            TestPrerequisite(
                test_id="TC-001",
                test_quote="GET / succeeds with status 200.",
                required_task_ids=["TASK-001"],
                reason="The app serves the endpoint.",
            ),
            TestPrerequisite(
                test_id="TC-002",
                test_quote="Send an unapproved notification.",
                required_task_ids=[],
                status="unmapped",
                reason="Notifications are outside approved scope.",
            ),
        ]
        repair_test_placement(plan.plan, plan.test_dependencies)
        self.assertEqual(plan.plan.tasks[0].test_ids, ["TC-001"])
        self.assertEqual(plan.plan.tasks[0].readiness, "ready")
        revised = replace(
            evidence,
            additional=tuple(
                replace(row, source=replace(row.source, content=plan.model_dump_json()))
                if row.source.category == "implementation_plan"
                else row
                for row in evidence.additional
            ),
        )
        with self.assertRaisesRegex(ConflictError, "unmapped.*TC-002"):
            source_contract(revised, set(plan.plan.open_decisions))

    def test_optional_case_waiting_for_policy_does_not_block_approved_work(self):
        for mandatory, precondition, should_defer in (
            ("No", "Blocked until: Governance approves the policy.", True),
            ("Yes", "Blocked until: Governance approves the policy.", False),
            ("No", "The policy is approved.", False),
        ):
            with self.subTest(mandatory=mandatory, precondition=precondition):
                evidence = build_evidence(
                    cases={
                        "TC-001": "REQ-001: GET / succeeds with status 200.",
                        "TC-002": "REQ-001: Verify the governance-controlled action.\n"
                        f"- **Mandatory:** {mandatory}\n- **Preconditions:**\n"
                        f"- {precondition}\n- **Steps:**\n1. Perform the action.",
                    }
                )
                plan, _ = source_contract(evidence)
                plan.test_dependencies = [
                    TestPrerequisite(
                        test_id="TC-001",
                        test_quote="GET / succeeds with status 200.",
                        required_task_ids=["TASK-001"],
                        reason="Endpoint is in scope.",
                    ),
                    TestPrerequisite(
                        test_id="TC-002",
                        test_quote="Verify the governance-controlled action.",
                        required_task_ids=[],
                        status="unmapped",
                        reason="Policy remains open.",
                    ),
                ]
                ordinary_note = "Confirm target storage."
                plan.plan.open_decisions = [ordinary_note]
                repair_test_placement(plan.plan, plan.test_dependencies)
                revised = replace(
                    evidence,
                    additional=tuple(
                        replace(
                            row,
                            source=replace(row.source, content=plan.model_dump_json()),
                        )
                        if row.source.category == "implementation_plan"
                        else row
                        for row in evidence.additional
                    ),
                )
                if not should_defer:
                    with self.assertRaisesRegex(ConflictError, "unmapped.*TC-002"):
                        source_contract(revised, set(plan.plan.open_decisions))
                    continue
                notes = open_build_decisions(revised)
                self.assertEqual(notes, {ordinary_note})
                effective, executable = source_contract(revised, notes)
                self.assertEqual(executable, {"TC-001"})
                self.assertEqual(
                    [case.test_id for case in effective.test_dependencies], ["TC-001"]
                )
                self.assertEqual(effective.plan.tasks[0].test_ids, ["TC-001"])
                self.assertEqual(len(plan.test_dependencies), 2)

    def test_monthly_service_observation_is_deferred_but_fixture_case_still_runs(self):
        precondition = (
            "System operational logs and downtime monitoring telemetry are recorded "
            "for a complete monthly evaluation window. "
            "Documented planned maintenance periods are recorded."
        )

        def monthly_case(prerequisite: str) -> str:
            return (
                "REQ-001: Monthly availability review\n"
                "- **Mandatory:** Yes\n"
                "- **Preconditions:**\n"
                f"- {prerequisite}\n"
                "- **Steps:**\n1. Calculate availability from the supplied records.\n"
                "- **Expected result:** Monthly availability is at least 99.5%."
            )

        evidence = build_evidence(
            cases={
                "TC-001": "REQ-001: GET / succeeds with status 200.",
                "TC-002": monthly_case(precondition),
                "TC-003": monthly_case("Use a synthetic fixture. " + precondition),
            }
        )
        plan, active = source_contract(evidence)
        self.assertEqual(active, {"TC-001", "TC-003"})
        self.assertEqual(plan.plan.tasks[0].test_ids, ["TC-001", "TC-003"])
        baseline = next(
            row.source.content
            for row in evidence.additional
            if row.source.category == "test_case_baseline"
        )
        deferred = deferred_acceptance_cases(baseline, {"TC-002", "TC-003"})
        self.assertEqual([case.test_id for case in deferred], ["TC-002"])
        self.assertIn("Post-deployment", deferred[0].reason)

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
